import logging
from datetime import datetime, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import (
    API_PUBLIC_URL,
    ACCESS_COOKIE,
    ACCESS_TOKEN_MINUTES,
    COOKIE_SECURE,
    COOKIE_SAMESITE,
    ENVIRONMENT,
    JWT_SECRET_KEY,
    REFRESH_COOKIE,
    REFRESH_TOKEN_DAYS,
)
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.security import (
    create_access_token,
    create_email_verification_token,
    create_refresh_session,
    hash_refresh_token,
    hash_password,
    verify_password,
)
from app.models import RefreshSession, User
from app.schemas import LoginRequest, MessageResponse, RegisterRequest, UserResponse
from app.services.rate_limit import limiter

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["authentication"])


def set_auth_cookies(response: Response, user: User, refresh_token: str) -> None:
    response.set_cookie(
        key=ACCESS_COOKIE,
        value=create_access_token(user),
        max_age=ACCESS_TOKEN_MINUTES * 60,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        path="/",
    )
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=refresh_token,
        max_age=REFRESH_TOKEN_DAYS * 24 * 60 * 60,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        path="/auth",
    )


def issue_auth_session(response: Response, user: User, db: Session) -> None:
    refresh_token, session = create_refresh_session(user)
    db.add(session)
    db.commit()
    set_auth_cookies(response, user, refresh_token)


def is_expired(expiry: datetime) -> bool:
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    return expiry <= datetime.now(timezone.utc)


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> User:
    email = str(payload.email).lower()
    existing_user = db.scalar(select(User).where(User.email == email))
    if existing_user is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    user = User(email=email, password_hash=hash_password(payload.password), role="casual")
    db.add(user)
    db.flush()
    issue_auth_session(response, user, db)

    verification_token = create_email_verification_token(user)
    verification_url = f"{API_PUBLIC_URL}/auth/verify-email?token={verification_token}"
    if ENVIRONMENT == "development":
        logger.info("Email verification link for %s: %s", user.email, verification_url)
    else:
        logger.info("Email verification requested for %s; email delivery is not configured.", user.email)
    return user


@router.post("/login", response_model=UserResponse)
@limiter.limit("5/minute")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> User:
    email = str(payload.email).lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    issue_auth_session(response, user, db)
    return user


@router.post("/refresh", response_model=UserResponse)
def refresh(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> User:
    token = request.cookies.get(REFRESH_COOKIE)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")

    session = db.scalar(
        select(RefreshSession).where(RefreshSession.token_hash == hash_refresh_token(token))
    )
    if session is None or session.revoked_at is not None or is_expired(session.expires_at):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")

    user = db.scalar(select(User).where(User.id == session.user_id))
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")

    session.revoked_at = datetime.now(timezone.utc)
    new_token, new_session = create_refresh_session(user)
    db.add(new_session)
    db.commit()
    set_auth_cookies(response, user, new_token)
    return user


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Response:
    token = request.cookies.get(REFRESH_COOKIE)
    if token:
        session = db.scalar(
            select(RefreshSession).where(RefreshSession.token_hash == hash_refresh_token(token))
        )
        if session is not None and session.revoked_at is None:
            session.revoked_at = datetime.now(timezone.utc)
            db.commit()

    response.delete_cookie(
        key=ACCESS_COOKIE,
        path="/",
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
    )
    response.delete_cookie(
        key=REFRESH_COOKIE,
        path="/auth",
        httponly=True,
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.get("/verify-email", response_model=MessageResponse)
def verify_email(token: str, db: Session = Depends(get_db)) -> MessageResponse:
    try:
        claims = jwt.decode(
            token,
            JWT_SECRET_KEY,
            algorithms=["HS256"],
            options={"require": ["sub", "exp", "iat", "purpose"]},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired verification link.") from None

    if claims["purpose"] != "email_verification":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired verification link.")

    user = db.scalar(select(User).where(User.id == claims["sub"]))
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired verification link.")

    user.email_verified = True
    db.commit()
    return MessageResponse(message="Email verified.")
