from ipaddress import ip_address
from urllib.parse import urlsplit, urlunsplit

MAX_VOD_URL_LENGTH = 2048

ALLOWED_VOD_HOSTS = frozenset(
    {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "youtu.be",
        "twitch.tv",
        "www.twitch.tv",
        "m.twitch.tv",
        "clips.twitch.tv",
        "player.twitch.tv",
    }
)


def validate_vod_url(value: str) -> str:
    """Validate and normalize an external VOD link without network access."""
    if not isinstance(value, str):
        raise ValueError("Video URL must be a string.")
    raw = value.strip()
    if not raw:
        raise ValueError("Video URL is required.")
    if len(raw) > MAX_VOD_URL_LENGTH:
        raise ValueError("Video URL is too long.")
    if any(ord(char) < 0x20 or char.isspace() for char in raw):
        raise ValueError("Video URL must not contain whitespace or control characters.")
    if "\\" in raw:
        raise ValueError("Video URL contains unsupported characters.")

    try:
        parsed = urlsplit(raw)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Video URL is invalid.") from exc

    scheme = parsed.scheme.lower()
    if scheme != "https":
        raise ValueError("Video URL must use HTTPS.")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Video URL must not contain credentials.")
    if hostname is None or not hostname:
        raise ValueError("Video URL must include a hostname.")
    if parsed.netloc.count("@") > 0:
        raise ValueError("Video URL must not contain credentials.")

    host = hostname.lower()
    if host.endswith((".", ".localhost")) or host == "localhost":
        raise ValueError("Video URL must use a supported public provider.")
    if host in {"local", "localdomain"}:
        raise ValueError("Video URL must use a supported public provider.")
    try:
        ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError("Video URL must not point to an IP address.")

    if port is not None and port != 443:
        raise ValueError("Video URL must use the standard HTTPS port.")
    if host not in ALLOWED_VOD_HOSTS:
        raise ValueError("Video URL must be from an approved provider (YouTube or Twitch).")

    normalized_netloc = host if port in (None, 443) else f"{host}:{port}"
    normalized_path = parsed.path or "/"
    return urlunsplit(("https", normalized_netloc, normalized_path, parsed.query, ""))
