import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./benchmarkgg.db")
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()
AUTH_PROVIDER = os.getenv("AUTH_PROVIDER", "legacy").lower()
API_PUBLIC_URL = os.getenv("API_PUBLIC_URL", "http://localhost:8000").rstrip("/")
FRONTEND_PUBLIC_URL = os.getenv("FRONTEND_PUBLIC_URL", "http://localhost:3000").rstrip("/")
NEON_AUTH_BASE_URL = os.getenv("NEON_AUTH_BASE_URL", "").rstrip("/")
NEON_PROJECT_ID = os.getenv("NEON_PROJECT_ID", "").strip()
NEON_BRANCH_ID = os.getenv("NEON_BRANCH_ID", "").strip()
NEON_API_KEY = os.getenv("NEON_API_KEY", "").strip()
RIOT_API_KEY = os.getenv("RIOT_API_KEY", "").strip()
HENRIK_API_KEY = os.getenv("HENRIK_API_KEY", "").strip()
YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "").strip()
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_MODEL = (
    os.getenv("OPENROUTER_MODEL") or "nvidia/nemotron-3.5-super-vl:free"
).strip()
NEON_STORAGE_ENDPOINT = (
    os.getenv("NEON_STORAGE_ENDPOINT") or os.getenv("AWS_ENDPOINT_URL_S3", "")
).strip()
NEON_STORAGE_ACCESS_KEY_ID = (
    os.getenv("NEON_STORAGE_ACCESS_KEY_ID") or os.getenv("AWS_ACCESS_KEY_ID", "")
).strip()
NEON_STORAGE_SECRET_ACCESS_KEY = os.getenv(
    "NEON_STORAGE_SECRET_ACCESS_KEY",
    "",
).strip() or os.getenv("AWS_SECRET_ACCESS_KEY", "").strip()
NEON_STORAGE_REGION = (os.getenv("NEON_STORAGE_REGION") or os.getenv("AWS_REGION", "")).strip()
NEON_STORAGE_BUCKET = os.getenv("NEON_STORAGE_BUCKET", "uploads").strip()
VALORANT_PROVIDER = os.getenv("VALORANT_PROVIDER", "henrik").lower()
RIOT_API_USER_AGENT = os.getenv(
    "RIOT_API_USER_AGENT",
    "Benchmark.gg development app (contact: support@benchmarkgg.app)",
).strip()
NEON_AUTH_JWKS_URL = os.getenv("NEON_AUTH_JWKS_URL", "").strip() or (
    f"{NEON_AUTH_BASE_URL}/.well-known/jwks.json" if NEON_AUTH_BASE_URL else ""
)
JWT_SECRET_KEY = os.getenv(
    "JWT_SECRET_KEY",
    "local-development-only-secret-do-not-use-in-production",
)
COOKIE_SECURE = os.getenv(
    "COOKIE_SECURE",
    "true" if ENVIRONMENT == "production" else "false",
).lower() == "true"
COOKIE_SAMESITE = os.getenv(
    "COOKIE_SAMESITE",
    "none" if ENVIRONMENT == "production" else "lax",
).lower()
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        os.getenv(
            "FRONTEND_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000",
        ),
    ).split(",")
    if origin.strip()
]
FRONTEND_ORIGINS = CORS_ORIGINS
ACCESS_TOKEN_MINUTES = 15
REFRESH_TOKEN_DAYS = 7
ACCESS_COOKIE = "benchmark_access"
REFRESH_COOKIE = "benchmark_refresh"

if AUTH_PROVIDER not in {"legacy", "neon"}:
    raise RuntimeError("AUTH_PROVIDER must be 'legacy' or 'neon'.")

if VALORANT_PROVIDER != "henrik":
    raise RuntimeError("VALORANT_PROVIDER must be 'henrik'.")

if AUTH_PROVIDER == "neon" and not NEON_AUTH_JWKS_URL:
    raise RuntimeError("NEON_AUTH_BASE_URL or NEON_AUTH_JWKS_URL is required for Neon auth.")

if COOKIE_SAMESITE not in {"lax", "strict", "none"}:
    raise RuntimeError("COOKIE_SAMESITE must be 'lax', 'strict', or 'none'.")

if COOKIE_SAMESITE == "none" and not COOKIE_SECURE:
    raise RuntimeError("COOKIE_SECURE must be true when COOKIE_SAMESITE is 'none'.")

if ENVIRONMENT == "production" and (not COOKIE_SECURE or COOKIE_SAMESITE != "none"):
    raise RuntimeError("Production requires COOKIE_SECURE=true and COOKIE_SAMESITE=none.")

if len(JWT_SECRET_KEY) < 32:
    raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters.")

if ENVIRONMENT == "production" and JWT_SECRET_KEY.startswith("local-development-only"):
    raise RuntimeError("Set a unique JWT_SECRET_KEY before running in production.")
