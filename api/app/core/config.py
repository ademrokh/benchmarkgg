import os


DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./benchmarkgg.db")
JWT_SECRET_KEY = os.getenv(
    "JWT_SECRET_KEY",
    "local-development-only-secret-do-not-use-in-production",
)
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if origin.strip()
]
ACCESS_TOKEN_MINUTES = 15
REFRESH_TOKEN_DAYS = 7
ACCESS_COOKIE = "benchmark_access"
REFRESH_COOKIE = "benchmark_refresh"

if len(JWT_SECRET_KEY) < 32:
    raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters.")

if os.getenv("ENVIRONMENT", "development") == "production" and JWT_SECRET_KEY.startswith(
    "local-development-only"
):
    raise RuntimeError("Set a unique JWT_SECRET_KEY before running in production.")
