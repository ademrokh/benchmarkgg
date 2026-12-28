import logging
from datetime import datetime, timezone
from typing import Annotated

import jwt
from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import (
    ACCESS_COOKIE,
    ACCESS_TOKEN_MINUTES,
    API_PUBLIC_URL,
    COOKIE_SAMESITE,
    COOKIE_SECURE,
    ENVIRONMENT,
    JWT_SECRET_KEY,
    REFRESH_COOKIE,
    REFRESH_TOKEN_DAYS,
)
from app.core.database import get_db
from app.core.deps import get_current_user, get_user_for_account_deletion
from app.core.security import (
    create_access_token,
    create_email_verification_token,
    create_refresh_session,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.models import (
    DeletedNeonIdentity,
    GameAccount,
    Match,
    MatchParticipant,
    MetricSnapshot,
    Rating,
    RefreshSession,
    User,
)
from app.schemas import (
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    UserProfileResponse,
    UserProfileUpdate,
    UserResponse,
)
from app.services.avatar_storage import (
    MAX_AVATAR_BYTES,
    AvatarStorageError,
    InvalidAvatarError,
    delete_avatar,
    encode_avatar,
    get_avatar_url,
    put_avatar,
)
from app.services.neon_management import (
    NeonManagementConfigurationError,
    NeonManagementError,
    delete_neon_auth_user,
    get_neon_management_config,
    verify_neon_management_target,
)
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

    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role.value,
        display_name=payload.display_name,
    )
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


def profile_response(user: User) -> UserProfileResponse:
    response = UserProfileResponse.model_validate(user)
    if user.avatar_key is None:
        return response
    try:
        avatar_url = get_avatar_url(user.id, user.avatar_key)
    except AvatarStorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return response.model_copy(update={"avatar_url": avatar_url})


@router.get("/me", response_model=UserProfileResponse)
def me(user: Annotated[User, Depends(get_current_user)]) -> UserProfileResponse:
    return profile_response(user)


@router.patch("/me/profile", response_model=UserProfileResponse)
def update_me(
    payload: UserProfileUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserProfileResponse:
    updates = payload.model_dump(exclude_unset=True, mode="json")
    requested_role = updates.pop("role", None)
    if requested_role is not None:
        if user.role not in {"casual", "pro"}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only Player and Pro account roles can be changed by the account owner.",
            )
        user.role = requested_role

    for field, value in updates.items():
        setattr(user, field, value)

    try:
        db.commit()
        db.refresh(user)
    except SQLAlchemyError:
        db.rollback()
        raise
    return profile_response(user)


@router.post("/me/avatar", response_model=UserProfileResponse)
async def upload_my_avatar(
    file: Annotated[UploadFile, File()],
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserProfileResponse:
    try:
        raw_image = await file.read(MAX_AVATAR_BYTES + 1)
    finally:
        await file.close()

    if len(raw_image) > MAX_AVATAR_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="Avatar images must be 5 MiB or smaller.",
        )
    try:
        image = encode_avatar(raw_image, file.content_type or "")
    except InvalidAvatarError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)) from exc

    try:
        user.avatar_key = put_avatar(user.id, image)
    except AvatarStorageError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    try:
        db.commit()
        db.refresh(user)
    except SQLAlchemyError:
        db.rollback()
        raise
    return profile_response(user)


@router.delete("/me/avatar", response_model=UserProfileResponse)
def delete_my_avatar(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> UserProfileResponse:
    if user.avatar_key is not None:
        try:
            delete_avatar(user.id, user.avatar_key)
        except AvatarStorageError as exc:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
        user.avatar_key = None
        try:
            db.commit()
            db.refresh(user)
        except SQLAlchemyError:
            db.rollback()
            raise
    return profile_response(user)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_me(
    request: Request,
    user: Annotated[User | None, Depends(get_user_for_account_deletion)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    neon_user_id = getattr(getattr(request, "state", None), "neon_user_id", None)
    management_config = None
    if neon_user_id is not None:
        try:
            management_config = get_neon_management_config()
            verify_neon_management_target(management_config)
        except NeonManagementConfigurationError as exc:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
        except NeonManagementError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Neon account deletion was not started: {exc}",
            ) from exc

    if user is not None and user.avatar_key is not None:
        try:
            delete_avatar(user.id, user.avatar_key)
        except AvatarStorageError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Could not delete the account avatar; account deletion was not completed. {exc}",
            ) from exc
    if user is not None:
        try:
            account_ids = list(db.scalars(select(GameAccount.id).where(GameAccount.user_id == user.id)).all())
            if account_ids:
                participant_rows = list(
                    db.execute(
                        select(MatchParticipant.id, MatchParticipant.match_id).where(
                            MatchParticipant.game_account_id.in_(account_ids)
                        )
                    )
                )
                participant_ids = [participant_id for participant_id, _ in participant_rows]
                match_ids = {match_id for _, match_id in participant_rows}
                screenshot_match_ids = set(
                    db.scalars(
                        select(Match.id).where(
                            Match.id.in_(match_ids),
                            Match.source == "screenshot",
                        )
                    ).all()
                )

                if screenshot_match_ids:
                    screenshot_participant_ids = select(MatchParticipant.id).where(
                        MatchParticipant.match_id.in_(screenshot_match_ids)
                    )
                    db.execute(
                        delete(MetricSnapshot).where(
                            MetricSnapshot.participant_id.in_(screenshot_participant_ids)
                        )
                    )
                    db.execute(
                        delete(MatchParticipant).where(
                            MatchParticipant.match_id.in_(screenshot_match_ids)
                        )
                    )
                    db.execute(delete(Match).where(Match.id.in_(screenshot_match_ids)))

                if participant_ids:
                    db.execute(
                        delete(MetricSnapshot).where(
                            MetricSnapshot.participant_id.in_(participant_ids)
                        )
                    )
                    db.execute(delete(MatchParticipant).where(MatchParticipant.id.in_(participant_ids)))

                provider_match_ids = match_ids - screenshot_match_ids
                if provider_match_ids:
                    remaining_participant = select(MatchParticipant.id).where(
                        MatchParticipant.match_id == Match.id
                    ).exists()
                    orphan_match_ids = db.scalars(
                        select(Match.id).where(
                            Match.id.in_(provider_match_ids),
                            ~remaining_participant,
                        )
                    ).all()
                    if orphan_match_ids:
                        db.execute(delete(Match).where(Match.id.in_(orphan_match_ids)))

                db.execute(delete(Rating).where(Rating.game_account_id.in_(account_ids)))
                db.execute(delete(GameAccount).where(GameAccount.id.in_(account_ids)))

            db.execute(delete(RefreshSession).where(RefreshSession.user_id == user.id))
            subject_hash = getattr(getattr(request, "state", None), "neon_subject_hash", None)
            if subject_hash is not None and db.get(DeletedNeonIdentity, subject_hash) is None:
                db.add(DeletedNeonIdentity(subject_hash=subject_hash))
            db.delete(user)
            db.commit()
        except SQLAlchemyError:
            db.rollback()
            raise

    if management_config is not None and neon_user_id is not None:
        try:
            delete_neon_auth_user(management_config, neon_user_id)
        except NeonManagementError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=(
                    "Benchmark.gg data was deleted, but Neon Auth account deletion could not be confirmed. "
                    f"Retry the deletion. {exc}"
                ),
            ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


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
