import os


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./benchmarkgg.db")
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()
AUTH_PROVIDER = os.getenv("AUTH_PROVIDER", "legacy").lower()
API_PUBLIC_URL = os.getenv("API_PUBLIC_URL", "http://localhost:8000").rstrip("/")
NEON_AUTH_BASE_URL = os.getenv("NEON_AUTH_BASE_URL", "").rstrip("/")
RIOT_API_KEY = os.getenv("RIOT_API_KEY", "").strip()
RIOT_API_USER_AGENT = os.getenv(
    "RIOT_API_USER_AGENT",
    "Benchmark.gg development app (contact: support@benchmarkgg.app)",
).strip()
NEON_AUTH_JWKS_URL = os.getenv(
    "NEON_AUTH_JWKS_URL",
    f"{NEON_AUTH_BASE_URL}/.well-known/jwks.json" if NEON_AUTH_BASE_URL else "",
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
FRONTEND_URL = os.getenv(
    "FRONTEND_URL",
    CORS_ORIGINS[0] if CORS_ORIGINS else "http://localhost:3000",
).rstrip("/")
RIOT_RSO_CLIENT_ID = os.getenv("RIOT_RSO_CLIENT_ID", "").strip()
RIOT_RSO_CLIENT_SECRET = os.getenv("RIOT_RSO_CLIENT_SECRET", "").strip()
RIOT_RSO_REDIRECT_URI = os.getenv("RIOT_RSO_REDIRECT_URI", "").strip()
ACCESS_TOKEN_MINUTES = 15
REFRESH_TOKEN_DAYS = 7
ACCESS_COOKIE = "benchmark_access"
REFRESH_COOKIE = "benchmark_refresh"

if AUTH_PROVIDER not in {"legacy", "neon"}:
    raise RuntimeError("AUTH_PROVIDER must be 'legacy' or 'neon'.")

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
