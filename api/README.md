# Benchmark.gg API

Standalone FastAPI service for the Benchmark.gg frontend.

## Run locally

From this directory in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Set `JWT_SECRET_KEY` in `.env` to a unique random value of at least 32 characters, then run:

```powershell
alembic upgrade head
uvicorn app.main:app --reload --env-file .env
```

The API listens at [http://localhost:8000](http://localhost:8000), with interactive docs at [http://localhost:8000/docs](http://localhost:8000/docs). SQLite is the local default; its database file is `benchmarkgg.db`.

Run tests with:

```powershell
pytest
```

Set `FRONTEND_ORIGINS` to the exact web origin when the frontend is served from a different address. Set `COOKIE_SECURE=true` when serving the API over HTTPS.
