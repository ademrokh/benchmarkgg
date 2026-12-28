from collections.abc import Callable
from functools import lru_cache
from hashlib import sha256
from typing import Annotated

import httpx
import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import (
    ACCESS_COOKIE,
    AUTH_PROVIDER,
    JWT_SECRET_KEY,
    NEON_AUTH_JWKS_URL,
)
from app.core.database import get_db
from app.models import DeletedNeonIdentity, User
from app.schemas import Role


@lru_cache(maxsize=1)
def get_neon_jwks() -> dict:
    if not NEON_AUTH_JWKS_URL:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Neon auth is not configured.")

    try:
        response = httpx.get(NEON_AUTH_JWKS_URL, timeout=5.0)
        response.raise_for_status()
        jwks = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Neon auth is unavailable.") from exc

    if not isinstance(jwks, dict) or not isinstance(jwks.get("keys"), list):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Neon auth JWKS is invalid.")
    return jwks


def get_neon_current_user(
    request: Request,
    db: Session,
    *,
    allow_deleted: bool = False,
) -> User | None:
    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")

    token = authorization.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")

    try:
        unverified_header = jwt.get_unverified_header(token)
        jwks = jwt.PyJWKSet.from_dict(get_neon_jwks())
        signing_key = jwks[unverified_header.get("kid")]
        claims = jwt.decode(
            token,
            signing_key.key,
            algorithms=["EdDSA"],
            options={"require": ["sub", "exp", "iat"], "verify_aud": False},
            leeway=5,
        )
    except (jwt.InvalidTokenError, jwt.PyJWTError, KeyError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.") from exc

    neon_user_id = str(claims["sub"])
    if not neon_user_id.strip():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")
    subject_hash = sha256(neon_user_id.encode("utf-8")).hexdigest()
    request_state = getattr(request, "state", None)
    if request_state is not None:
        request_state.neon_subject_hash = subject_hash
        request_state.neon_user_id = neon_user_id
    if db.get(DeletedNeonIdentity, subject_hash) is not None:
        if allow_deleted:
            return None
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="This account has been deleted.")

    email = str(claims.get("email", "")).lower()
    claim_role = str(claims.get("role", "casual")).lower()
    role = claim_role if claim_role in {Role.PRO.value, Role.COACH.value, Role.ORG.value} else Role.CASUAL.value

    user = db.scalar(select(User).where(User.id == neon_user_id))
    if user is None and email:
        # Reconcile accounts created before Neon Auth (or with a rotated provider subject)
        # by matching the verified email instead of violating the unique email constraint.
        user = db.scalar(select(User).where(User.email == email))
    if user is None:
        if not email:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Neon auth did not provide an email.")
        display_name = str(claims.get("name") or "").strip() or None
        user = User(
            id=neon_user_id,
            email=email,
            password_hash="",
            role=role,
            display_name=display_name,
            email_verified=bool(claims.get("emailVerified", claims.get("email_verified", False))),
        )
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            user = db.scalar(select(User).where(User.email == email))
            if user is None:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Could not resolve the Neon Auth user.",
                ) from None
        else:
            db.refresh(user)
    return user


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    if AUTH_PROVIDER == "neon":
        user = get_neon_current_user(request, db)
        if user is None:
            raise HTTPException(status_code=status.HTTP_410_GONE, detail="This account has been deleted.")
        return user

    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")

    try:
        claims = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "iat", "role"]},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated.",
        ) from None

    user = db.scalar(select(User).where(User.id == claims["sub"]))
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")
    return user


def get_user_for_account_deletion(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> User | None:
    if AUTH_PROVIDER == "neon":
        return get_neon_current_user(request, db, allow_deleted=True)
    return get_current_user(request, db)


def require_role(*allowed_roles: Role) -> Callable:
    if not allowed_roles:
        raise ValueError("At least one role must be specified.")

    def role_dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in {role.value for role in allowed_roles}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this resource.",
            )
        return user

    return role_dependency
