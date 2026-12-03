# Benchmark.gg

Benchmark.gg is a player-performance app built with Next.js and a separate local FastAPI service. The initial foundation includes the shared purple, orange, and green theme; account registration and login; cookie-based sessions; and a starter profile page. The API project lives beside this frontend in `..\api`.

## Run locally

Use two terminals from the project directory.

### FastAPI

```powershell
cd ..\api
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

The API is available at [http://localhost:8000](http://localhost:8000); its OpenAPI page is at [http://localhost:8000/docs](http://localhost:8000/docs). The local default database is SQLite at `..\api\benchmarkgg.db`.

### Next.js

```powershell
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). The frontend uses `http://localhost:8000` by default. Set `NEXT_PUBLIC_API_URL` if the API runs at a different address.

## Authentication foundation

- Public registration creates a `casual` account; elevated roles are not self-selectable.
- Passwords are hashed with Argon2. Access cookies expire after 15 minutes; refresh sessions rotate and expire after seven days.
- Register and login endpoints are limited to five requests per minute per client IP.
- Email verification is a local stub: the verification URL is logged by the API and expires after 24 hours.
- Cookies are HTTP-only and same-site. Set `COOKIE_SECURE=true` when serving the API over HTTPS.
- Configure `FRONTEND_ORIGINS` with the exact web origins allowed to send credentialed requests.

Run API tests from the sibling `api` folder:

```powershell
cd ..\api
pytest
```

Run frontend checks from the project directory:

```powershell
npm run lint
npm run build
```
