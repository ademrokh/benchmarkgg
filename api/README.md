# Benchmark.gg API

The Benchmark.gg API is a standalone FastAPI service for application APIs, health checks, analytics, AI tools, and dual-mode authentication through legacy FastAPI sessions or Neon-issued bearer JWTs.

## Run locally

From this directory in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
alembic upgrade head
```

Use Python 3.11 for the complete API feature set, including the PaddleOCR
dependencies used by the Valorant screenshot importer. Check the selected
interpreter with `python --version` after activating the virtual environment.

The API listens at [http://localhost:8000](http://localhost:8000). Interactive Swagger documentation is available at [http://localhost:8000/docs](http://localhost:8000/docs), and ReDoc is at [http://localhost:8000/redoc](http://localhost:8000/redoc).

## Configuration

Configure the service through `api/.env`:

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./benchmarkgg.db` | SQLAlchemy database connection |
| `JWT_SECRET_KEY` | placeholder in `.env.example` | Signs access and email-verification JWTs |
| `ENVIRONMENT` | `development` | Enables production cookie defaults and suppresses verification-token URLs in logs |
| `API_PUBLIC_URL` | `http://localhost:8000` | Public API base used when forming local verification links |
| `FRONTEND_PUBLIC_URL` | `http://localhost:3000` | Public frontend base used when forming invitation acceptance links |
| `COOKIE_SECURE` | `false` locally, `true` in production | Enables the `Secure` cookie attribute |
| `COOKIE_SAMESITE` | `lax` locally, `none` in production | Cookie cross-site behavior; `none` requires `COOKIE_SECURE=true` |
| `CORS_ORIGINS` | local frontend origins | Comma-separated credentialed CORS origins; `FRONTEND_ORIGINS` remains a compatibility fallback |
| `AUTH_PROVIDER` | `legacy` | `legacy` accepts FastAPI cookies; `neon` accepts Neon bearer JWTs |
| `NEON_AUTH_BASE_URL` | unset | Managed Neon Auth URL; required when `AUTH_PROVIDER=neon` |
| `NEON_AUTH_JWKS_URL` | `<NEON_AUTH_BASE_URL>/.well-known/jwks.json` | Optional explicit JWKS endpoint override |
| `NEON_PROJECT_ID` | unset | Neon project ID; required for Neon account deletion |
| `NEON_BRANCH_ID` | unset | Neon branch ID; required for Neon account deletion |
| `NEON_API_KEY` | unset | Server-side Neon API key; required for Neon account deletion; never expose to frontend |
| `HENRIK_API_KEY` | unset | Server-side API key for live Valorant profile and match data |
| `RIOT_API_KEY` | unset | Server-side API key for League of Legends data |
| `YOUTUBE_API_KEY` | unset | Server-side YouTube Data API key for approved-channel learning resources |
| `OPENROUTER_API_KEY` | unset | Server-side OpenRouter key for user-requested Valorant scoreboard analysis |
| `OPENROUTER_MODEL` | `nvidia/nemotron-3.5-super-vl:free` | OpenRouter chat-completion model used for scoreboard analysis |
| `NEON_STORAGE_ENDPOINT` | unset | Neon Object Storage S3 endpoint for the API server |
| `NEON_STORAGE_ACCESS_KEY_ID` | unset | Server-side Neon Object Storage access key |
| `NEON_STORAGE_SECRET_ACCESS_KEY` | unset | Server-side Neon Object Storage secret |
| `NEON_STORAGE_REGION` | unset | Region for the Neon Object Storage branch |
| `NEON_STORAGE_BUCKET` | `uploads` | Private bucket declared in `frontend/neon.ts` |

Set `JWT_SECRET_KEY` to a unique random value of at least 32 characters for legacy authentication. Production
requires `ENVIRONMENT=production`, `COOKIE_SECURE=true`, and `COOKIE_SAMESITE=none`.
Set `CORS_ORIGINS` to the exact Vercel frontend origin or origins, for example
`https://benchmarkgg.vercel.app`. Add preview origins explicitly only where preview
authentication is required. Set `API_PUBLIC_URL` to the deployed API public origin.
Verification email delivery is not configured; only development logs the generated link.

## Vercel frontend deployment

Deploy the sibling `frontend/` directory as a Vercel Next.js project. Configure
`NEXT_PUBLIC_API_URL` in Vercel as the browser-visible API base URL. Do not place
Neon/Postgres credentials or JWT secrets in Vercel environment variables, because
Next.js exposes values prefixed with `NEXT_PUBLIC_` to the browser.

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
| `GET` | `/health` | API and database health check; returns 503 when the database probe fails |
| `POST` | `/auth/register` | Create a casual account |
| `POST` | `/auth/login` | Start an authenticated session |
| `POST` | `/auth/refresh` | Rotate the refresh session |
| `POST` | `/auth/logout` | Revoke the refresh session |
| `GET` | `/auth/me` | Return the current authenticated user |
| `PATCH` | `/auth/me/profile` | Update Player/Pro role, profile, and account preferences |
| `POST` | `/auth/me/avatar` | Upload a private avatar image (JPEG, PNG, or WebP; max 5 MiB) |
| `DELETE` | `/auth/me/avatar` | Remove the current user's avatar |
| `DELETE` | `/auth/me` | Delete the current user's application data and account profile |
| `GET` | `/auth/verify-email` | Verify an email-verification token |
| `GET` | `/accounts` | List the signed-in user's linked Riot accounts (optional `game` filter) |
| `POST` | `/accounts` | Link a Riot ID for `valorant` or `league` |
| `DELETE` | `/accounts/{accountId}` | Remove an owned linked account |
| `GET` | `/valorant/rating-config` | Return the transparent Valorant rating configuration |
| `POST` | `/valorant/accounts/{accountId}/sync` | Sync recent Valorant matches |
| `GET` | `/valorant/accounts/{accountId}/matches/{matchId}/details` | Get stored Henrik match scoreboard and round details for an owned linked account |
| `GET` | `/valorant/accounts/{accountId}/scoreboards` | List the signed-in user's confirmed screenshot-imported matches |
| `GET` | `/valorant/accounts/{accountId}/scoreboard/{matchId}` | Load an owned screenshot match and full roster for editing |
| `PUT` | `/valorant/accounts/{accountId}/scoreboard/{matchId}` | Validate and update an owned screenshot match and roster |
| `POST` | `/valorant/accounts/{accountId}/scoreboard/{matchId}/analysis` | Generate an on-demand AI analysis of an owned, confirmed screenshot match (limited to three requests per minute) |
| `GET` | `/valorant/accounts/{accountId}/stats` | Get Valorant stats and agent/map aggregates, including attack/defense round win rates when round data is complete (`queue`, `agent`, `map`, `start_date`, `end_date` filters) |
| `GET` | `/valorant/accounts/{accountId}/rating` | Get the explainable Valorant rating (`queue`, `start_date`, `end_date`) |
| `GET` | `/valorant/accounts/{accountId}/weaknesses` | Get three deterministic, rating-based Valorant focus areas or an insufficient-data result (`queue`, `start_date`, `end_date`) |
| `GET` | `/league/rating-config` | Return the transparent League of Legends rating configuration |
| `POST` | `/league/accounts/{accountId}/sync` | Sync recent League of Legends matches from Riot Match-V5 |
| `GET` | `/league/accounts/{accountId}/stats` | Get League summary, champions, roles, lane matchups, insights, and matches (`queue`, `role`, `champion` filters) |
| `GET` | `/league/accounts/{accountId}/rating` | Get the explainable League rating for a queue scope |
| `GET` | `/league/accounts/{accountId}/weaknesses` | Get three deterministic, rating-based League focus areas or an insufficient-data result (`queue`) |
| `GET` | `/learning-resources/{game}/accounts/{accountId}` | Get up to three YouTube videos per weakness from approved channels (`scope`) |
| `POST` | `/organizations` | Create an organization with the caller as owner |
| `GET` | `/organizations` | List the caller's active organizations |
| `GET` | `/organizations/{organizationId}` | Get private organization details for active members |
| `PATCH` | `/organizations/{organizationId}` | Update organization name/slug (owner/manager) |
| `DELETE` | `/organizations/{organizationId}?confirm=true` | Delete an organization and its private children (owner, explicit confirmation) |
| `GET` | `/organizations/{organizationId}/members` | List the roster and linked game accounts |
| `PATCH` | `/organizations/{organizationId}/members/{membershipId}` | Change a member's role/status (owner/manager, last-owner protected) |
| `DELETE` | `/organizations/{organizationId}/members/{membershipId}` | Remove a member without deleting the user or linked accounts |
| `PUT` | `/organizations/{organizationId}/members/{membershipId}/game-accounts` | Replace a member's linked game accounts after ownership validation |
| `POST` | `/organizations/{organizationId}/invitations` | Create an invitation and return a one-time acceptance URL (owner/manager) |
| `GET` | `/organizations/{organizationId}/invitations` | List outstanding invitations without tokens (owner/manager) |
| `DELETE` | `/organizations/{organizationId}/invitations/{invitationId}` | Revoke an invitation (owner/manager) |
| `POST` | `/organizations/{organizationId}/invitations/{invitationId}/resend` | Revoke the old token and issue a replacement invitation (owner/manager) |
| `POST` | `/organization-invitations/{token}/accept` | Accept an invitation as the signed-in matching email |
| `POST` | `/organizations/{organizationId}/transfer-ownership` | Transfer ownership to another active member (owner only) |
| `GET` | `/organizations/{organizationId}/events` | List events in a bounded date range with pagination and game/type/status filters |
| `POST` | `/organizations/{organizationId}/events` | Create an event, returning structured conflicts unless conflicts are confirmed |
| `GET` | `/organizations/{organizationId}/events/{eventId}` | Get an event and participant responses |
| `PATCH` | `/organizations/{organizationId}/events/{eventId}` | Edit an event and rerun conflict checks (owner/manager/coach) |
| `DELETE` | `/organizations/{organizationId}/events/{eventId}` | Cancel an event with responses or delete one without responses |
| `PUT` | `/organizations/{organizationId}/events/{eventId}/response` | Accept or decline as the named participant |
| `GET` | `/organizations/{organizationId}/availability` | List availability intervals by date range/member |
| `POST` | `/organizations/{organizationId}/availability` | Create the caller's availability/unavailability interval |
| `DELETE` | `/organizations/{organizationId}/availability/{availabilityId}` | Delete own availability, or another member's with owner/manager role and `reason` |
| `GET` | `/organizations/{organizationId}/vod-reviews` | List accessible VOD reviews with status/game/player/creator/date filters |
| `POST` | `/organizations/{organizationId}/vod-reviews` | Create a private VOD review for an active player (staff) |
| `GET` | `/organizations/{organizationId}/vod-reviews/{reviewId}` | Get review details and timestamped comments |
| `PATCH` | `/organizations/{organizationId}/vod-reviews/{reviewId}` | Update URL/title/duration or move the workflow status (staff) |
| `DELETE` | `/organizations/{organizationId}/vod-reviews/{reviewId}` | Delete a review and its comments (staff) |
| `POST` | `/organizations/{organizationId}/vod-reviews/{reviewId}/comments` | Add a timestamped, tagged comment (staff or assigned player reply) |
| `PATCH` | `/organizations/{organizationId}/vod-reviews/{reviewId}/comments/{commentId}` | Edit feedback (staff) or own player reply |
| `DELETE` | `/organizations/{organizationId}/vod-reviews/{reviewId}/comments/{commentId}` | Delete feedback (staff) or own player reply |

Organization resources are scoped by active membership: nonmembers receive `404`, and active
members lacking a required organization role receive `403`. Invitations store only SHA-256 token
hashes, expire after seven days, and are returned as one-time frontend acceptance URLs; no email is
sent. Events use UTC-aware persistence with validated IANA timezones and half-open `[start, end)`
conflict checks. VOD links accept HTTPS YouTube/Twitch URLs only and are never fetched or resolved
by the API.

Registration and login are limited to five requests per minute per client IP.

VALORANT is restricted to the HenrikDev adapter (`VALORANT_PROVIDER=henrik`). Set server-side
`HENRIK_API_KEY` in `api/.env`. The API rejects any `VALORANT_PROVIDER` value other than `henrik`.
League uses Riot's API; set server-side `RIOT_API_KEY` in `api/.env`. Never expose provider credentials
through `NEXT_PUBLIC_*` variables or return them in API responses. League analytics and endpoint
details are documented in [docs/league-data-source.md](../docs/league-data-source.md).
Learning resources require the YouTube Data API to be enabled for the server-side `YOUTUBE_API_KEY`.
Search results are restricted to the configured channel allow-list and cached for 24 hours; channel IDs
are cached for 30 days. Each video search consumes YouTube Data API quota, so set an appropriate quota
limit for the project. Searches try category-specific terms first, then terms for the lowest-scoring
rating metrics when needed; each channel search can return up to 50 candidates, with three selected per
weakness. The current allow-list is Valorant: `@OD26`, `@OD26Coaching`, `@Woohoojin`,
`@trickvalcoach`, `@CoachKonpeki`, and `@skillcappedvalorant`; League of Legends: `@skillcapped`,
`@AloisNL`, `@CoachCurtis`, and `@Virkayu`.

Valorant scoreboard analysis uses OpenRouter's Chat Completions API. Set `OPENROUTER_API_KEY` only in the API
environment; `OPENROUTER_MODEL` can override the default model. The default is the free
`nvidia/nemotron-3.5-super-vl:free` variant, which supports strict JSON Schema output. Free-model availability and
rate limits may change. Analysis is user-triggered, uses only
numeric player statistics and anonymous team averages, and does not send player names or screenshots
to OpenRouter. Requests are limited to three per minute per authenticated user.

After configuring `api/.env`, start the API from this directory:

```powershell
uvicorn app.main:app --reload --env-file .env
```

## Authentication behavior

> The Next.js frontend uses Neon Managed Better Auth. Set `AUTH_PROVIDER=neon` on FastAPI to verify Neon EdDSA bearer JWTs through the Neon JWKS endpoint. `AUTH_PROVIDER=legacy` preserves the existing FastAPI HS256 cookie auth during migration.

Account deletion in Neon mode also requires `NEON_PROJECT_ID`, `NEON_BRANCH_ID`, and `NEON_API_KEY`. Keep the API key only in the API server's environment. The API verifies the configured project and branch before removing app data, then deletes the Neon Auth user using the subject from the verified bearer token.

- For the full browser dashboard, configure `AUTH_PROVIDER=neon` and the same
  `NEON_AUTH_BASE_URL` in both `api/.env` and `frontend/.env.local`. Set
  `NEON_AUTH_COOKIE_SECRET` (at least 32 characters) in the frontend environment.
- `AUTH_PROVIDER=legacy` is suitable for API-only development and tests; the
  Neon-authenticated dashboard sends Neon bearer tokens and cannot use legacy
  authentication mode.
- Signup offers Player (`casual`) and Pro roles. Coach and organization roles are
  not self-selectable. Legacy registration accepts only those same two roles.
- In `neon` mode, sign-up and password management remain in Neon Managed Auth.
- Account profiles remain private. Display name, bio, role, default game, theme,
  dashboard density, and an opt-in product-update email preference are stored in
  the application database. The email preference defaults off; email delivery is
  not configured.
- `frontend/neon.ts` declares the `uploads` bucket as private. Configure
  `NEON_STORAGE_ENDPOINT`, `NEON_STORAGE_ACCESS_KEY_ID`,
  `NEON_STORAGE_SECRET_ACCESS_KEY`, and `NEON_STORAGE_REGION` in the API
  environment from the Neon Console's Storage connection details. Keep these
  credentials server-side; the API validates and re-encodes uploads, stores
  owner-derived object keys, and returns short-lived signed reads only to the
  account owner. Account deletion also removes the avatar object.
- Legacy access cookies expire after 15 minutes and refresh sessions rotate and expire after seven days.
- Cookies are HTTP-only; local development uses `SameSite=Lax`, while production defaults to `Secure` and `SameSite=None` for cross-site frontend/API deployments.
- Email-verification links expire after 24 hours and are logged only in development. A production email delivery provider remains unconfigured.

## Tests

Run the API test suite from this directory:

```powershell
pytest
```

Run the full development stack from the repository root with `docker compose up --build`.
Docker Compose and the remote deployment platform were not verified as part of this change.
