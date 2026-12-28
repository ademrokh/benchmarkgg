from hashlib import sha256
from io import BytesIO

import boto3
from botocore.client import BaseClient
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import (
    NEON_STORAGE_ACCESS_KEY_ID,
    NEON_STORAGE_BUCKET,
    NEON_STORAGE_ENDPOINT,
    NEON_STORAGE_REGION,
    NEON_STORAGE_SECRET_ACCESS_KEY,
)

MAX_AVATAR_BYTES = 5 * 1024 * 1024
MAX_AVATAR_PIXELS = 16_000_000
AVATAR_CONTENT_TYPES = {
    "image/jpeg": "JPEG",
    "image/png": "PNG",
    "image/webp": "WEBP",
}


class AvatarStorageError(RuntimeError):
    pass


class InvalidAvatarError(ValueError):
    pass


def encode_avatar(data: bytes, content_type: str) -> bytes:
    expected_format = AVATAR_CONTENT_TYPES.get(content_type)
    if expected_format is None:
        raise InvalidAvatarError("Choose a JPEG, PNG, or WebP image.")

    try:
        image = Image.open(BytesIO(data))
        if image.format != expected_format:
            raise InvalidAvatarError("The selected file does not match its image type.")
        if image.width * image.height > MAX_AVATAR_PIXELS:
            raise InvalidAvatarError("The image dimensions are too large.")
        image.load()
        image = ImageOps.exif_transpose(image)
        image.thumbnail((512, 512), Image.Resampling.LANCZOS)
        image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
        output = BytesIO()
        image.save(output, format="WEBP", quality=85, method=6)
    except (Image.DecompressionBombError, OSError, UnidentifiedImageError) as exc:
        raise InvalidAvatarError("The selected file is not a valid image.") from exc
    return output.getvalue()


def avatar_key_for_user(user_id: str) -> str:
    owner_key = sha256(user_id.encode("utf-8")).hexdigest()
    return f"avatars/{owner_key}.webp"


def _storage_client() -> BaseClient:
    missing = [
        name
        for name, value in (
            ("NEON_STORAGE_ENDPOINT", NEON_STORAGE_ENDPOINT),
            ("NEON_STORAGE_ACCESS_KEY_ID", NEON_STORAGE_ACCESS_KEY_ID),
            ("NEON_STORAGE_SECRET_ACCESS_KEY", NEON_STORAGE_SECRET_ACCESS_KEY),
            ("NEON_STORAGE_REGION", NEON_STORAGE_REGION),
            ("NEON_STORAGE_BUCKET", NEON_STORAGE_BUCKET),
        )
        if not value
    ]
    if missing:
        raise AvatarStorageError(f"Neon Object Storage is not configured; set {', '.join(missing)}.")
    return boto3.client(
        "s3",
        region_name=NEON_STORAGE_REGION,
        endpoint_url=NEON_STORAGE_ENDPOINT,
        aws_access_key_id=NEON_STORAGE_ACCESS_KEY_ID,
        aws_secret_access_key=NEON_STORAGE_SECRET_ACCESS_KEY,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
    )


def put_avatar(user_id: str, image: bytes) -> str:
    key = avatar_key_for_user(user_id)
    try:
        _storage_client().put_object(
            Bucket=NEON_STORAGE_BUCKET,
            Key=key,
            Body=image,
            ContentType="image/webp",
            CacheControl="private, max-age=0",
        )
    except (BotoCoreError, ClientError) as exc:
        raise AvatarStorageError("Could not upload the avatar to Neon Object Storage.") from exc
    return key


def get_avatar_url(user_id: str, key: str) -> str:
    if key != avatar_key_for_user(user_id):
        raise AvatarStorageError("The stored avatar key does not belong to this user.")
    try:
        return _storage_client().generate_presigned_url(
            "get_object",
            Params={"Bucket": NEON_STORAGE_BUCKET, "Key": key},
            ExpiresIn=3600,
        )
    except (BotoCoreError, ClientError) as exc:
        raise AvatarStorageError("Could not create a private avatar URL.") from exc


def delete_avatar(user_id: str, key: str) -> None:
    if key != avatar_key_for_user(user_id):
        raise AvatarStorageError("The stored avatar key does not belong to this user.")
    try:
        _storage_client().delete_object(Bucket=NEON_STORAGE_BUCKET, Key=key)
    except (BotoCoreError, ClientError) as exc:
        raise AvatarStorageError("Could not delete the avatar from Neon Object Storage.") from exc
