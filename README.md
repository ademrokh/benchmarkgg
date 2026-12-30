<p align="center">
  <img src="frontend/public/brand-logo.png" alt="Benchmark.gg logo" width="240">
</p>

# Benchmark.gg

Benchmark.gg is a performance-analysis platform for competitive players and coaches. The repository contains a Next.js web application and a FastAPI authentication service.

## Project status

The current foundation includes:

- A custom Next.js landing page
- Neon Managed Auth registration and login flows
- Neon HTTP-only session cookies
- A protected player dashboard with a game-switcher header for Valorant and League of Legends
- Riot ID linking, match syncing, explainable ratings, and performance dashboards for both games
- A FastAPI service for application APIs, analytics, AI tools, and dual-mode authentication
- Local SQLite and production-ready Neon PostgreSQL database support

VALORANT uses the HenrikDev public API. League of Legends uses Riot's official API and requires
`RIOT_API_KEY` to be enabled for the required endpoints. See
[League data source](docs/league-data-source.md) and
[Valorant data source](docs/valorant-data-source.md).

## Repository layout

```text
benchmarkgg/
├── frontend/    Next.js 16 and React 19 web application
└── api/         FastAPI authentication API
```

## Prerequisites

- Node.js 20 or newer
- npm
- Python 3.11 (required for the local PaddleOCR runtime)

## Quick start

The full browser dashboard uses Neon Managed Auth. For API-only testing with
FastAPI's built-in authentication, keep `AUTH_PROVIDER=legacy` and use the API
directly; the dashboard's Neon session will not authenticate against that mode.

### 1. Configure and start the API

From the repository root:

```powershell
cd api
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
alembic upgrade head
```

Edit `api/.env` before starting the API:

- For the full dashboard, set `AUTH_PROVIDER=neon` and `NEON_AUTH_BASE_URL` to
  your Neon Auth URL. Use the same `NEON_AUTH_BASE_URL` in `frontend/.env.local`.
- For live Valorant match data, set `HENRIK_API_KEY`.
- For League data, set `RIOT_API_KEY`. Riot match-history access requires the
  appropriate Riot approval and player opt-in.
- For weakness-based learning videos, set `YOUTUBE_API_KEY` in `api/.env`.
- For API-only legacy authentication, keep `AUTH_PROVIDER=legacy` and set a
  unique `JWT_SECRET_KEY` of at least 32 characters.

These provider credentials belong only in `api/.env`; do not put them in the
frontend environment or commit them. If you do not have provider keys yet, you
can still start the app and use API tests, but live match syncing will not work.

Start the API after configuring `.env`:

```powershell
uvicorn app.main:app --reload --env-file .env
```

The API is available at [http://localhost:8000](http://localhost:8000), with interactive Swagger documentation at [http://localhost:8000/docs](http://localhost:8000/docs).

Valorant scoreboard screenshots are processed locally by PaddleOCR. The first extraction may download OCR model
weights; uploaded screenshots are not sent to an OCR service and are discarded after confirmation. Use Python 3.11
for the PaddleOCR dependencies. The requirements pin NumPy below 2 for compatibility with the bundled PaddlePaddle
and OpenCV binaries.

For an existing database, `alembic upgrade head` applies available migrations but
cannot repair a database stamped with a revision absent from this checkout (for
example, `0003_backlog_features`). Back up existing data and resolve its migration
history before continuing; do not delete the database if you need its contents.

### 2. Configure and start the frontend

Open a second terminal from the repository root:

```powershell
cd frontend
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
npm install
```

Edit `frontend/.env.local` and set:

- `NEXT_PUBLIC_API_URL=http://localhost:8000`
- `NEON_AUTH_BASE_URL` to the same Neon Auth URL configured for the API
- `NEON_AUTH_COOKIE_SECRET` to a random secret of at least 32 characters

Start the frontend after configuring `.env.local`:

```powershell
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). Restart the frontend after
changing environment variables.

### Run the full development stack with Docker Compose

From the repository root:

```powershell
docker compose up --build
```

This starts PostgreSQL, runs the API migration, and starts the API and frontend at
`http://localhost:8000` and `http://localhost:3000`. The default Compose credentials
and JWT secret are for local development only.

### Production deployment

Deploy `frontend/` to Vercel and set `NEXT_PUBLIC_API_URL` in Vercel to the deployed
FastAPI origin, for example `https://benchmarkgg-api.example.com`. The API host must
allow that exact Vercel origin through `CORS_ORIGINS`, and it must run with
`COOKIE_SECURE=true` and `COOKIE_SAMESITE=none`.

In the Vercel project settings, use `frontend` as the root directory. Vercel should
use the Next.js framework preset and run `npm ci`, `npm run build`, and the repository's
configured output directory. Set `NEON_AUTH_BASE_URL` and `NEON_AUTH_COOKIE_SECRET`
from the linked Neon branch. Preview deployments need their exact `*.vercel.app` origin
added to Neon trusted domains and API `CORS_ORIGINS` if they are expected to authenticate.

Deploy the API container separately through a container host such as Render. Use Neon
Postgres in production, set `DATABASE_URL`, `JWT_SECRET_KEY`, `API_PUBLIC_URL`,
`CORS_ORIGINS`, `COOKIE_SECURE`, and `COOKIE_SAMESITE`, and run migrations before the
API starts. Set `AUTH_PROVIDER=neon` and `NEON_AUTH_BASE_URL` on the API when protected
routes must accept Neon-issued bearer JWTs. The default `AUTH_PROVIDER=legacy` keeps
existing FastAPI HS256 cookie authentication during migration.

## Development checks

Run API tests:

```powershell
cd api
pytest
```

The API CI lint check uses Ruff and can be installed with
`python -m pip install -r api/requirements-dev.txt` from the repository root.
The frontend checks are `npm run lint`, `npm run typecheck`, and `npm run build`
from `frontend/`.

Run frontend lint and production build checks:

```powershell
cd frontend
npm run lint
npm run build
```

## Documentation

- [Current status and handoff](docs/CURRENT_STATUS_AND_HANDOFF.md)
- [Project history and current status](docs/PROJECT_HISTORY_AND_STATUS.md)
- [Frontend README](frontend/README.md)
- [API README](api/README.md)
- [League of Legends data source](docs/league-data-source.md)
- [Valorant data source](docs/valorant-data-source.md)
