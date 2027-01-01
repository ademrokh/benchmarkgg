from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import CORS_ORIGINS
from app.core.database import get_db
from app.routers.accounts import router as accounts_router
from app.routers.auth import router as auth_router
from app.routers.league import router as league_router
from app.routers.learning_resources import router as learning_resources_router
from app.routers.organizations import router as organizations_router
from app.routers.organizations_events import router as organizations_events_router
from app.routers.organizations_vod import router as organizations_vod_router
from app.routers.valorant import router as valorant_router
from app.services.rate_limit import limiter

app = FastAPI(title="Benchmark.gg API", version="0.1.0")
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

app.include_router(auth_router)
app.include_router(accounts_router)
app.include_router(league_router)
app.include_router(valorant_router)
app.include_router(learning_resources_router)
app.include_router(organizations_router)
app.include_router(organizations_events_router)
app.include_router(organizations_vod_router)


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "unavailable", "database": "unavailable"},
        ) from exc
    return {"status": "ok", "database": "ok"}
