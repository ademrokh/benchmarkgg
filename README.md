# Benchmark.gg

Benchmark.gg is a performance-analysis platform for competitive players and coaches. The repository contains a Next.js web application and a FastAPI authentication service.

## Project status

The current foundation includes:

- A custom Next.js landing page
- Registration and login flows
- HTTP-only access and refresh cookies
- Automatic refresh-token rotation
- A protected starter player dashboard
- A local FastAPI service with SQLite storage
- Email-verification link generation for local development

Match ingestion and full analytics features are still being built.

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
FastAPI service. If `api/.env` does not exist yet, the copy command creates it
from the SQLite example; otherwise it preserves the existing Neon URLs.
Before starting the API, set `JWT_SECRET_KEY` in `api/.env` to a random secret
of at least 32 characters.

The API is available at [http://localhost:8000](http://localhost:8000), with interactive Swagger documentation at [http://localhost:8000/docs](http://localhost:8000/docs).

### 2. Start the frontend

Open a second terminal from the repository root:

```powershell
cd frontend
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

The frontend expects the API at `http://localhost:8000` by default. To use another API address, create `frontend/.env.local`:

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000
```

## Development checks

Run API tests:

```powershell
cd api
pytest
```

Run frontend lint and production build checks:

```powershell
cd frontend
npm run lint
npm run build
```

## Documentation

- [Frontend README](frontend/README.md)
- [API README](api/README.md)
