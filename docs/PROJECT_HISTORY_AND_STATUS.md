# Benchmark.gg — Project History and Current Status

Date: 2026-12-21

This document is the current project-wide record for Benchmark.gg. It consolidates the repository history, architecture, implemented features, verification results, deployment state, and remaining work. It is intended to supersede older status summaries for current-state questions; the older commit reports and testing guide remain useful for detailed historical context.

## 1. Product Summary

Benchmark.gg is a performance-analysis platform for competitive players and coaches. The repository contains:

- A Next.js frontend for landing, registration, login, protected dashboard, game selection, account linking, match sync, and analytics.
- A FastAPI backend for authentication, linked Riot accounts, provider integrations, match persistence, ratings, and game-specific analytics.
- A shared analytics/provider foundation used by Valorant and League of Legends.
- Local SQLite support and PostgreSQL/Neon-compatible production database support.
- Docker Compose configuration for local PostgreSQL, API, and frontend development.
- CI configuration for backend and frontend checks.

The current dashboard supports two games:

- **Valorant:** exclusively HenrikDev (`VALORANT_PROVIDER=henrik`).
- **League of Legends:** official Riot Account-V1, Summoner-V4, League-V4, Match-V5, and Data Dragon APIs.

## 2. Repository Layout

```text
benchmarkgg/
├── api/
│   ├── app/
│   │   ├── core/             # Configuration, database, auth dependencies, security
│   │   ├── games/
│   │   │   ├── valorant/     # Valorant providers, metrics, service, schemas, config
│   │   │   └── league/       # League provider, metrics, service, schemas, config
│   │   ├── providers/        # Shared provider contract, HTTP, cache
│   │   ├── routers/          # Auth, account, Valorant, and League routes
│   │   └── services/         # Rating engine and rate limiting
│   ├── migrations/           # Alembic migrations
│   └── tests/                # API tests and saved Valorant fixtures
├── frontend/
│   ├── app/                  # Next.js routes, dashboard, auth, and workspaces
│   ├── lib/                  # API helper and Neon auth clients
│   └── public/               # Static assets
├── docs/
│   ├── PROJECT_TRACKER.md
│   ├── WORK_SUMMARY_AND_TESTING_GUIDE.md
│   ├── league-data-source.md
│   ├── valorant-data-source.md
│   └── commits/              # Detailed historical change reports
├── docker-compose.yml
└── README.md
```

## 3. Development Timeline

The repository history shows the following major phases.

| Date | Commit(s) | Phase |
|---|---|---|
| 2026-12-03 | Initial commit, project rename, backend/frontend initiation, README updates | Initial repository and separate frontend/backend setup |
| 2026-12-05 | Neon services integration | Initial Neon/managed-auth exploration |
| 2026-12-16 | Deployment/Neon foundation, CI actions, initial API/provider/rating implementation | Phase-one deployment foundation and first complete Valorant vertical slice |
| 2026-12-16 | Web dashboard workspace, Riot API migration, direct Riot provider and map statistics | Dashboard integration and official Riot Valorant adapter |
| 2026-12-16 | Reverts of temporary implementation commits, followed by the preserved Riot migration | Repository history cleanup/reconciliation |
| 2026-12-17 | League of Legends support, matchups/champion refinements, UI connectivity fixes | Full League workspace and game switcher |
| 2026-12-17 | League RSO ownership enforcement, then revert of that enforcement | RSO design explored but deferred because real Riot Production/RSO credentials were unavailable |
| 2026-12-18 | HenrikDev Valorant provider, CORS DELETE fix | Active public Valorant provider changed from Riot-development-key flow to HenrikDev |
| 2026-12-19 | Live provider verification report | Live HenrikDev and League sync/persistence/rating checks recorded |

The most important history decisions are:

- The initial Valorant provider was later replaced with HenrikDev for ongoing account and match collection.
- The project then migrated to Riot's official Valorant APIs, but a development key could not access personal match history.
- The active Valorant provider was later changed to HenrikDev for live account/match access.
- The Riot Valorant adapter remains available for approved Production API/RSO deployments.
- League of Legends was implemented against Riot's official APIs.
- A League RSO ownership gate was temporarily implemented and reverted; the documented design remains future work.

## 4. Current Architecture

### 4.1 Frontend

The frontend is a Next.js 16 / React 19 / TypeScript application.

Current routes:

| Route | Purpose |
|---|---|
| `/` | Public product landing page |
| `/register` | Neon Managed Auth registration |
| `/login` | Neon Managed Auth login |
| `/verify-email` | Email verification UI |
| `/dashboard` | Protected player dashboard |
| `/api/auth/[...path]` | Server-side Neon auth proxy/catch-all route |

The dashboard:

- Reads the Neon session.
- Uses a persisted game selection (`valorant` or `league`) in local storage.
- Displays a game switcher.
- Shows a compact profile card.
- Renders either `ValorantWorkspace` or `LeagueWorkspace`.
- Sends an available Neon bearer token to protected FastAPI routes.
- Supports logout and redirects unauthenticated users to `/login`.

Frontend components include:

- `auth-form.tsx`, `auth-shell.tsx`, and `verify-email-form.tsx` for auth flows.
- `game-switcher.tsx` for the two-game selector.
- `valorant-workspace.tsx` for account linking, sync, filters, rating, map/agent stats, and match history.
- `league-workspace.tsx` for account linking, queue sync, rating, champion/role/lane-matchup analytics, insights, and match history.

The frontend uses `frontend/lib/api.ts` for API URL resolution and bearer-token handling.

### 4.2 Backend

The backend is FastAPI with SQLAlchemy/Alembic, Pydantic, HTTPX, PyJWT, and SlowAPI.

`api/app/main.py`:

- Registers auth, linked-account, Valorant, and League routers.
- Enables credentialed CORS for configured frontend origins.
- Allows `Authorization` for Neon bearer auth.
- Adds SlowAPI rate-limit handling.
- Exposes database-backed `GET /health`.

The backend has two authentication modes:

| Mode | Behavior |
|---|---|
| `legacy` | FastAPI HS256 access cookies and rotating refresh sessions |
| `neon` | Neon EdDSA bearer JWT verification through JWKS and lazy application-user materialization |

Legacy mode remains available for migration/testing. Neon mode is the intended frontend auth path.

### 4.3 Shared Provider Layer

`api/app/providers/base.py` defines the shared `GameProvider` contract and normalized models:

- `fetch_profile(...)`
- `fetch_matches(...)`
- `fetch_agent_or_champion_stats(...)`
- `PlayerProfile`
- `NormalizedMatch`
- `NormalizedCharacterStats`
- Typed provider errors for authorization, blocked/rate-limited, not found, and unavailable responses.

`api/app/providers/http.py` provides:

- Request throttling.
- Retry/backoff behavior.
- Immediate stop on 403/429.
- Typed provider errors.
- Provider identification and timeout handling.

`api/app/providers/cache.py` reads/writes provider cache rows using the `provider_cache` table.

### 4.4 Database

Migration `0001_auth` creates the initial auth tables.

Migration `0002_provider_and_analytics` creates:

- `game_accounts` — linked Riot ID, game, region, platform, verification flag.
- `provider_cache` — provider response cache with TTL.
- `matches` — normalized match headers.
- `match_participants` — per-player rows linked to matches/accounts.
- `metric_snapshots` — per-participant metric values and percentiles.
- `ratings` — persisted overall/category/explanation JSON.
- `benchmarks` — reference distribution table for future calibration.

The schema is shared by both games. Game-specific behavior is selected with `game` and `scope` fields.

## 5. Implemented Authentication

### Legacy FastAPI auth

- Registration creates a casual user.
- Passwords are hashed with Argon2.
- Access cookies expire after 15 minutes.
- Refresh sessions rotate and expire after seven days.
- Login/register are limited to five requests per minute per IP.
- Email-verification tokens expire after 24 hours.
- Development can log verification links; production email delivery is not configured.

### Neon Managed Auth

- Frontend sign-up/sign-in/session/logout use the Neon SDK.
- FastAPI can verify Neon EdDSA bearer JWTs through JWKS.
- Required claims include `sub`, `exp`, and `iat`.
- A matching application `User` row is materialized lazily.
- The frontend forwards a bearer token when the Neon SDK exposes one.
- Production requires matching Neon URLs, trusted domains, API CORS origins, secure cookies, and database configuration.

## 6. Linked Accounts and Ownership

`POST /accounts` creates a linked account for `valorant` or `league`.

Validation and behavior:

- Riot ID must match `GameName#TAG`.
- Region/platform are normalized.
- Duplicate links for the same user/game/name/tag/region return 409.
- Account listing supports an optional game filter.
- Delete is ownership-checked.
- Other users receive 404 for accounts they do not own.
- Accounts are stored with `verified=false`.

The current implementation does **not** prove ownership merely from Riot ID entry. Riot Sign On is required for a real ownership-verification flow.

## 7. Valorant Implementation

### Current active source

`VALORANT_PROVIDER` must be `henrik`; other values are rejected at startup.

`HenrikValorantProvider`:

- Uses `https://api.henrikdev.xyz`.
- Requires `HENRIK_API_KEY`.
- Resolves account profile and match history.
- Normalizes match metadata, player stats, rounds, kills, agent, map, queue, and result.
- Uses provider cache helpers.
- Returns normalized `NormalizedMatch` objects.

The active provider was live-verified on 2026-12-19:

- Account endpoint: HTTP 200.
- Match endpoint: HTTP 200.
- Three matches returned.
- Full backend sync stored three matches.
- Calculated rating: 65.26.

### Excluded provider options

Only HenrikDev is selectable for Valorant; any other `VALORANT_PROVIDER` value is rejected at
startup. Riot API credentials are used by the League of Legends provider, not by Valorant.

The configured development key was live-tested:

- Account-V1 succeeded.
- VAL-CONTENT-V1 succeeded.
- VAL-MATCH-V1 returned 403.

The project therefore does not falsely claim that Riot Valorant personal match history is available with a development key.

### Valorant analytics

The backend derives:

- Summary metrics: games, wins/losses, win rate, ACS, ADR, K/D, KAST, headshot percentage, first K/D, kill participation, and round counts.
- Agent aggregates.
- Map aggregates.
- Role aggregates.
- Recent match log.
- Queue, agent, and map filters.

The frontend displays:

- Account list and sync controls.
- Unverified status.
- Data-source labels.
- Queue/agent/map filters.
- Overall rating and SVG radar chart.
- Summary metric cards.
- Category cards with weights, backing metrics, percentiles, explanations, and estimated badges.
- Map table.
- Agent list.
- Recent match table.

## 8. League of Legends Implementation

League uses the official Riot APIs:

- Account-V1 for Riot ID resolution.
- Summoner-V4 for profile/rank enrichment.
- League-V4 for ranked entries.
- Match-V5 for match IDs/details.
- Data Dragon for champion metadata.

The provider:

- Normalizes platform aliases and routing clusters.
- Handles queue filters and queue fallback.
- Normalizes all ten participants.
- Infers an opposing laner from team position.
- Caches champion metadata.
- Uses match and profile TTL caches.

League analytics include:

- Damage, CS/min, vision, KDA, kill participation, gold, damage share, and consistency.
- Role aggregates.
- Champion aggregates.
- Highest/lowest win-rate champions.
- Lane-matchup aggregates.
- Best/worst opponent per role.
- Coaching strengths, focus areas, and improvement plans.
- Queue, role, and champion filters.

The frontend displays:

- Riot ID linking and account management.
- Queue sync selection.
- Overall rating/radar chart.
- Summary cards.
- Category explanations.
- Coaching insights and goals.
- Role/champion pool.
- Win-rate champion rankings.
- Lane matchup cards.
- Match log and filters.

The active League provider was live-verified on 2026-12-19:

- Account endpoint: HTTP 200.
- Match-ID endpoint: HTTP 200.
- Three match IDs returned.
- Full backend sync stored three matches.
- Calculated rating: 56.32.

### League RSO status

A League RSO ownership gate was implemented in commit `d7363ee` and then reverted in `91ed33b`. It was reverted because real Riot Production API/RSO credentials were unavailable and the repository should not simulate a verified ownership flow.

The future design is documented in `docs/league-data-source.md` and includes:

- OAuth state validation.
- Authorization/callback/code exchange.
- Protected refresh-token storage.
- Identity validation.
- PUUID-to-user binding.
- Verified-account gating.
- Frontend verification UX.
- Full mocked transport tests.

## 9. Explainable Rating Engine

`api/app/services/rating.py` is shared by both games.

The engine:

- Converts metrics to 0–100 percentiles.
- Supports higher-is-better and lower-is-better metrics.
- Uses linear interpolation and clamping.
- Applies category weights.
- Applies an overall weighted score.
- Returns exact backing metrics, values, percentiles, weights, and explanation text.
- Marks timeline-dependent categories as estimated.

Valorant v1 categories:

- Mechanics
- Macro
- Game sense
- Consistency

League v1 categories are configured in `api/app/games/league/config.py`.

Current rating behavior:

- Ratings use each account's own history, partitioned by game and queue; no population percentile or cross-account comparison is presented.
- The latest 5 eligible matches are compared with rolling 5-match windows from up to 15 earlier eligible matches. At least 10 earlier matches (6 rolling windows) are required.
- Percentiles use mid-ranks for ties and invert lower-is-better metrics. If history or measured metrics are insufficient, the rating is unavailable rather than falling back to configured population estimates.
- Static configured points are omitted from public rating configuration responses. Old persisted ratings without the personal-history source/version are not used for weakness insights.
- A local aggregate check on 2026-12-28 found one owner per game, 40 Henrik Valorant matches plus one screenshot match, 20 Riot League matches, and no `benchmarks` rows. The user chose private personal baselines instead of population calibration.

## 10. API Surface

### Authentication

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/auth/register` | Create legacy account |
| `POST` | `/auth/login` | Start legacy session |
| `POST` | `/auth/refresh` | Rotate refresh session |
| `POST` | `/auth/logout` | Revoke refresh session |
| `GET` | `/auth/me` | Return current user |
| `GET` | `/auth/verify-email` | Verify email token |

### Accounts

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/accounts` | Link Riot ID |
| `GET` | `/accounts` | List linked accounts; optional `game` filter |
| `DELETE` | `/accounts/{account_id}` | Remove owned linked account |

### Valorant

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/valorant/rating-config` | Return transparent rating configuration |
| `POST` | `/valorant/accounts/{account_id}/sync` | Sync recent matches |
| `GET` | `/valorant/accounts/{account_id}/stats` | Return summary, agent/map/role stats, and matches |
| `GET` | `/valorant/accounts/{account_id}/rating` | Return explainable rating |

### League

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/league/rating-config` | Return transparent rating configuration |
| `POST` | `/league/accounts/{account_id}/sync` | Sync recent matches |
| `GET` | `/league/accounts/{account_id}/stats` | Return summary, champions, roles, lane matchups, insights, and matches |
| `GET` | `/league/accounts/{account_id}/rating` | Return explainable rating |

### Health

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Execute `SELECT 1`; return 503 on database failure |

## 11. Deployment and Configuration

### Local API

- Default database: `sqlite:///./benchmarkgg.db`.
- Default auth mode: `legacy`.
- `api/.env` is ignored and should contain server-side secrets.
- Alembic migrations must be applied before account/analytics routes are used.

### Production API

Production configuration requires:

- `DATABASE_URL` to a PostgreSQL/Neon database.
- `JWT_SECRET_KEY` of at least 32 characters.
- `ENVIRONMENT=production`.
- `COOKIE_SECURE=true`.
- `COOKIE_SAMESITE=none`.
- Exact frontend origins in `CORS_ORIGINS`.
- `AUTH_PROVIDER=neon` and matching Neon JWKS configuration for Neon frontend sessions.
- Server-side provider credentials (`HENRIK_API_KEY`, `RIOT_API_KEY`) only.

### Frontend

The frontend expects `NEXT_PUBLIC_API_URL`.

Neon configuration requires:

- `NEON_AUTH_BASE_URL`.
- `NEON_AUTH_COOKIE_SECRET`.
- Exact trusted domains in Neon.
- Matching API auth configuration.

### Docker Compose

`docker-compose.yml` defines:

- PostgreSQL 16.
- FastAPI container with migrations and Uvicorn.
- Next.js frontend container.
- Persistent PostgreSQL volume.
- Health checks and service dependencies.

Docker runtime was not live-verified in the repository session.

### CI

`.github/workflows/ci.yml` runs backend lint/tests and frontend lint/typecheck/build.

GitHub Actions runs confirm checkout works with the repository's SHA-256 object format; the latest run's frontend job passed. Its API job failed because the shared in-memory auth rate-limit bucket leaked across tests, not because of hashing. Added an autouse test fixture to reset limiter state between tests. Local CI-equivalent verification passed: 91 API tests and Ruff. A remote Actions run after pushing this fix is still pending.

## 12. Verification Results

Current repository verification, run on 2026-12-21:

| Check | Result |
|---|---|
| API test suite | **46 passed, 0 failed** |
| Backend Ruff | **Passed** |
| Frontend ESLint | **Passed** |
| Frontend TypeScript check | **Passed** |
| Frontend production build | **Passed** |
| Alembic upgrade/downgrade | Previously verified on SQLite |
| Compose YAML parse | Previously verified |

The API test suite uses deterministic mocks and fixtures. It does not require provider credentials or external network access.

The live provider verification performed on 2026-12-19 confirmed:

- HenrikDev account/match access.
- Full HenrikDev backend sync/persistence/rating path.
- Riot League account/match-list access.
- Full League backend sync/persistence/rating path.

Additional live provider verification on 2026-12-28:

- The authenticated dashboard displayed learning-resource recommendations for Valorant and League of Legends.
- After evicting exactly one League search-cache entry, the running API repopulated it with HTTP 200, confirming a fresh YouTube Data API search succeeded without an authorization or quota error.
- This confirms quota was available for that request; the app does not expose the remaining daily quota, which must be checked in Google Cloud Console.
- No API key was inspected or displayed. The user's prior Valorant workspace selection was restored after the check.

The live checks did not verify:

- Deployed Vercel/Neon/API configuration.
- Docker Compose runtime.
- GitHub Actions execution.
- Automated browser E2E.
- Live Neon dashboard flow.
- Full historical match synchronization.
- Riot Valorant personal match history.
- Riot RSO ownership verification.
- A representative multi-account population dataset; this is not required by the accepted personal-rating design.

## 13. Known Limitations and Remaining Work

### Access and ownership

- Riot ID linking does not prove account ownership.
- Riot RSO OAuth is not implemented.
- Riot Valorant personal match history requires Production API approval and RSO opt-in.
- League RSO ownership work is deferred.
- The current active HenrikDev provider is not Riot-owned account verification.

### Analytics and ratings

- Personal ratings require 5 scored matches and at least 10 earlier eligible matches from the same account/game/queue; otherwise the rating is unavailable.
- Personal-history percentiles describe relative performance across an account's own rolling windows and must not be interpreted as population ranks or compared across accounts.
- Timeline-dependent categories are explicitly estimated.
- Complete historical sync is not guaranteed; the current personal window only includes matches available to the account.

### Reliability and security

- Sync endpoints have an in-memory per-user limit of five requests per minute; limiter state resets when the API process restarts.
- Focused sync-rate-limit verification on 2026-12-28 passed (2 tests): the sixth request was rejected on both game routes, and forged Neon JWTs could not select a user bucket. Providers were mocked; no live sync was triggered. Multi-worker deployments would need shared limiter storage.
- Production email delivery is not configured.
- Live CORS/cookie behavior across deployed frontend/API origins remains to be verified.
- Docker, CI, and remote deployment remain live-verification items.
- Browser end-to-end confirmation of the Valorant screenshot import and authenticated dashboards remains outstanding.

### Future stories

The tracker records the following as active or blocked:

- US-11 weakness detection is complete for Valorant and League of Legends; US-13 scoreboard AI analysis is complete for saved Valorant scoreboard matches per user acceptance. League scoreboard analysis is outside the accepted US-13 scope.
- Organizations/invitations.
- Events/availability.
- VOD review.

Learning-resource recommendations, screenshot import, deterministic rating-based weakness insights, and Valorant saved-scoreboard AI analysis are implemented locally. US-10, US-11, and US-13 are done per user confirmation. US-17 is discarded because it requires Riot RSO.

## 14. Current Project Status

| Area | Status |
|---|---|
| Repository/deployment foundation | Implemented locally; live deployment verification pending |
| Legacy/FastAPI auth | Implemented and tested |
| Neon auth integration | Implemented; live configuration/E2E pending |
| Linked accounts | Implemented; ownership verification pending |
| Shared provider architecture | Implemented and tested |
| HenrikDev Valorant provider | Active, live-verified |
| Riot Valorant provider | Implemented; blocked by Production/RSO requirements |
| Valorant analytics/dashboard | Implemented and tested |
| League Riot provider | Implemented and live-verified |
| League analytics/dashboard | Implemented and tested |
| Explainable rating engine | Implemented with account-private personal-history percentiles; population percentiles are not used |
| US-10 account deletion | Done per user confirmation |
| Valorant screenshot import | Implemented; authenticated browser confirmation pending |
| Deterministic weakness insights (US-11) | Implemented for both games; done per user confirmation |
| Learning resources | Implemented; one fresh League YouTube search succeeded on 2026-12-28; exact remaining quota not verified |
| US-13 scoreboard AI | Done per user confirmation for Valorant saved-scoreboard analysis; live authenticated UI analysis verified on 2026-12-28 |
| US-17 League support | Discarded per user decision (Riot RSO requirement) |
| Organizations, events, and VOD | Blocked by backlog dependencies |

## 15. Primary Documentation

- [README](../README.md) — repository overview and quick start.
- [API README](../api/README.md) — API setup, configuration, endpoints, and auth behavior.
- [Frontend README](../frontend/README.md) — frontend setup and Neon configuration.
- [Project tracker](PROJECT_TRACKER.md) — story-level status and outstanding acceptance work.
- [US-14–US-16 implementation guide](US14-US16_IMPLEMENTATION_GUIDE.md) — detailed plan for organizations, team events, and VOD review.
- [Work summary and testing guide](WORK_SUMMARY_AND_TESTING_GUIDE.md) — detailed historical testing walkthrough.
- [Valorant data source](valorant-data-source.md) — provider decision and Riot access limitations.
- [League data source](league-data-source.md) — Riot endpoints, routing, analytics, and deferred RSO design.
- [Commit reports](commits/) — detailed reports for major implementation phases.

This document should be updated when a live deployment, RSO flow, benchmark calibration, or new major feature changes the current project status.
