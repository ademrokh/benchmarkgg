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

VALORANT currently uses op.gg public profile data. League of Legends uses Riot's official API and
requires `RIOT_API_KEY` to be enabled for the required endpoints. See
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
- Python 3.11 or newer

## Quick start

### 1. Start the API

From the repository root:

```powershell
cd api
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
alembic upgrade head
uvicorn app.main:app --reload --env-file .env
```

The Neon connection strings are stored in the ignored `api/.env` file for the
FastAPI service. If `api/.env` does not exist yet, copy `.env.example`.
For local FastAPI-only auth, `AUTH_PROVIDER=legacy` is the default. To test
Neon bearer JWT verification, set `AUTH_PROVIDER=neon` and configure
`NEON_AUTH_BASE_URL` or `NEON_AUTH_JWKS_URL`. Set a unique `JWT_SECRET_KEY`
for the legacy auth path.

The API is available at [http://localhost:8000](http://localhost:8000), with interactive Swagger documentation at [http://localhost:8000/docs](http://localhost:8000/docs).

### 2. Start the frontend

Open a second terminal from the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

The frontend expects the API at `http://localhost:8000` by default. Create `frontend/.env.local`:

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000
NEON_AUTH_BASE_URL=https://your-neon-auth-url.neonauth.aws.neon.tech/neondb/auth
NEON_AUTH_COOKIE_SECRET=<generated-random-secret-at-least-32-characters>
```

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

- [Project history and current status](docs/PROJECT_HISTORY_AND_STATUS.md)
- [Frontend README](frontend/README.md)
- [API README](api/README.md)
- [League of Legends data source](docs/league-data-source.md)
- [Valorant data source](docs/valorant-data-source.md)
