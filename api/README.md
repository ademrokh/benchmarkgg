# Benchmark.gg API

The Benchmark.gg API is a standalone FastAPI service that provides account registration, authentication, session refresh, logout, and the protected current-user endpoint.

## Run locally

From this directory in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
alembic upgrade head
uvicorn app.main:app --reload --env-file .env
```

The API listens at [http://localhost:8000](http://localhost:8000). Interactive Swagger documentation is available at [http://localhost:8000/docs](http://localhost:8000/docs), and ReDoc is at [http://localhost:8000/redoc](http://localhost:8000/redoc).

## Configuration

Configure the service through `api/.env`:

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./benchmarkgg.db` | SQLAlchemy database connection |
| `JWT_SECRET_KEY` | placeholder in `.env.example` | Signs access and email-verification JWTs |
| `COOKIE_SECURE` | `false` | Enables the `Secure` cookie attribute for HTTPS deployments |
| `FRONTEND_ORIGINS` | local frontend origins | Comma-separated credentialed CORS origins |

Set `JWT_SECRET_KEY` to a unique random value of at least 32 characters.

## Database

The API uses the pooled `DATABASE_URL` for application traffic. The Neon CLI keeps its
connection strings in the ignored `api/.env` file; Alembic uses the direct
`DATABASE_URL_UNPOOLED` from that file for migrations. Both URLs stay server-side.
Do not expose either URL through a `NEXT_PUBLIC_` variable or connect to Postgres
directly from browser code.

Apply migrations with:

```powershell
alembic upgrade head
```

For local-only development without `api/.env`, SQLite remains the default and stores
data in `benchmarkgg.db`. Tests also use an isolated SQLite database.

Create a new migration after changing SQLAlchemy models:

```powershell
alembic revision --autogenerate -m "describe the change"
```

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | API health check |
| `POST` | `/auth/register` | Create a casual account |
| `POST` | `/auth/login` | Start an authenticated session |
| `POST` | `/auth/refresh` | Rotate the refresh session |
| `POST` | `/auth/logout` | Revoke the refresh session |
| `GET` | `/auth/me` | Return the current authenticated user |
| `GET` | `/auth/verify-email` | Verify an email-verification token |

Registration and login are limited to five requests per minute per client IP.

## Authentication behavior

- Public registration creates a `casual` account; elevated roles are not self-selectable.
- Passwords are hashed with Argon2.
- Access cookies expire after 15 minutes.
- Refresh sessions rotate and expire after seven days.
- Cookies are HTTP-only and use `SameSite=Lax`.
- Set `COOKIE_SECURE=true` when serving the API over HTTPS.
- Email-verification links are logged locally and expire after 24 hours.

## Tests

Run the API test suite from this directory:

```powershell
pytest
```
