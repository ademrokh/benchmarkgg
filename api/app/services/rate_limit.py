import jwt
from fastapi import HTTPException, Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import ACCESS_COOKIE, AUTH_PROVIDER, JWT_SECRET_KEY


def get_authenticated_user_key(request: Request) -> str:
    if AUTH_PROVIDER == "legacy":
        access_token = request.cookies.get(ACCESS_COOKIE)
        if access_token:
            try:
                claims = jwt.decode(
                    access_token,
                    JWT_SECRET_KEY,
                    algorithms=["HS256"],
                    options={"require": ["sub"], "verify_exp": True},
                )
                subject = str(claims["sub"])
                if subject:
                    return f"user:{subject}"
            except jwt.InvalidTokenError:
                pass

    if AUTH_PROVIDER == "neon":
        authorization = request.headers.get("Authorization", "")
        if authorization.startswith("Bearer "):
            bearer_token = authorization.removeprefix("Bearer ").strip()
            if bearer_token:
                try:
                    from app.core.deps import get_neon_jwks

                    unverified_header = jwt.get_unverified_header(bearer_token)
                    jwks = jwt.PyJWKSet.from_dict(get_neon_jwks())
                    signing_key = jwks[unverified_header.get("kid")]
                    claims = jwt.decode(
                        bearer_token,
                        signing_key.key,
                        algorithms=["EdDSA"],
                        options={"require": ["sub", "exp", "iat"], "verify_aud": False},
                        leeway=5,
                    )
                    subject = str(claims["sub"])
                    if subject:
                        return f"user:{subject}"
                except (HTTPException, jwt.PyJWTError, KeyError, TypeError, ValueError):
                    pass

    return f"ip:{get_remote_address(request)}"


limiter = Limiter(key_func=get_authenticated_user_key)
