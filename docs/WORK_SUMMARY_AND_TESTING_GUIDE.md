# Benchmark.gg — Work Summary and User Testing Guide

Date: 2026-12-19
Owner: Dev A
Scope: Valorant end-to-end slice, shared provider architecture, Riot ID linking, map statistics, explainable ratings, dashboard UI, documentation, and tests.

---

## Current data-source status

Valorant uses HenrikDev through `VALORANT_PROVIDER=henrik`; the API rejects any other value. No legacy Valorant scraper adapter is retained. League of Legends uses the official Riot Account-V1, Summoner-V4, League-V4, and Match-V5 APIs.

## Part 1 — Work Summary

### 1.1 What was implemented

#### Shared provider layer (`api/app/providers/`)

- `base.py`
  - Abstract `GameProvider` interface consumed by both Valorant and (future) League adapters:
    - `fetch_profile(game_name, tag_line, ...)`
    - `fetch_matches(game_name, tag_line, queue, limit, ...)`
    - `fetch_agent_or_champion_stats(game_name, tag_line, queue, ...)`
  - Normalized Pydantic models: `PlayerProfile`, `NormalizedMatch`, `NormalizedCharacterStats`.
  - Typed errors: `ProviderBlockedError`, `ProviderNotFoundError`, `ProviderUnavailableError`.
- `http.py`
  - `ProviderHttpClient` with request throttling, `robots.txt` enforcement, retry with exponential backoff, and immediate stop on HTTP 403/429.
- `cache.py`
  - PostgreSQL-backed cache helpers using `provider_cache` (`cache_key`, `payload`, `fetched_at`, `expires_at`).

#### Database schema (`api/migrations/versions/0002_provider_and_analytics.py`)

New migration chained after `0001_auth` creates:

- `game_accounts` — owned Riot ID links (`game`, `game_name`, `tag_line`, `region`, `platform`, `verified`)
- `provider_cache` — cached provider payloads with TTL
- `matches` — normalized match headers
- `match_participants` — per-player match rows linked to accounts
- `metric_snapshots` — per-match metric values and percentiles
- `ratings` — persisted rating results (`overall`, categories, explanations)
- `benchmarks` — benchmark reference table (ready for calibrated distributions)

Migration upgrade and downgrade verified on SQLite.

#### Riot ID linking (US-02)

- `POST /accounts` — link an owned, unverified Riot ID (`game`, `riot_id` = `Name#TAG`, `region`, `platform`)
- `GET /accounts?game=valorant|league` — list the current user's linked accounts
- `DELETE /accounts/{id}` — remove own linked account
- Validation: Riot ID format, region/platform normalization, duplicate ownership protection (409), per-user isolation (other users receive 404).
- Accounts are intentionally stored with `verified=false` until a real ownership verification flow exists.

#### Valorant data source and adapter (US-04, US-05)

- Current source decision and Riot access limitations are recorded in `docs/valorant-data-source.md`.
- The active API provider is `api/app/games/valorant/riot_provider.py` and calls official Riot endpoints:
  - Account-V1 resolves a Riot ID to a PUUID.
  - VAL-CONTENT-V1 supplies character/map/act metadata.
  - VAL-MATCH-V1 obtains matchlists/details, but requires Riot-approved Production API access and player opt-in through RSO.
- `RIOT_API_KEY` is server-only. Never add it to frontend configuration, `NEXT_PUBLIC_*`, logs, docs, or commits.
- The local development key was live-tested: Account-V1 and VAL-CONTENT-V1 succeeded, while VAL-MATCH-V1 returned 403 as expected for a development key.
- No scraping fallback is used; Valorant match collection uses HenrikDev.
- RSO OAuth ownership verification is a required follow-up; entering a Riot ID is not proof of account ownership.

#### Valorant stats, map aggregates, and explainable ratings (US-06, US-08)

API endpoints:

- `POST /valorant/accounts/{account_id}/sync` — resolve the Riot profile, fetch opted-in match details (queue/limit), derive agent stats, upsert match/participant/metrics, persist a rating.
- `GET /valorant/accounts/{account_id}/stats?queue=&agent=&map=` — summary, by-agent, by-map, by-role aggregates, and recent match log; includes `data_source_label`.
- `GET /valorant/accounts/{account_id}/rating?queue=` — overall score, category scores, backing metrics/percentiles/weights, explanation, formula, version, benchmark note.
- `GET /valorant/accounts/{account_id}/weaknesses?queue=` — three deterministic focus areas from the saved rating, or an explicit insufficient-data result.
- `GET /valorant/rating-config` — transparent v1 category/metric weights and reference points.

Rating engine (`api/app/services/rating.py`):

- Shared/game-agnostic; League can pass a config of the same shape.
- Converts metrics to 0–100 percentiles using configurable reference points (supports higher-is-better and lower-is-better).
- Weighted category scores and weighted overall score.
- Every score includes the exact metrics, percentiles, weights, and textual explanation.
- Timeline-dependent categories (Game sense, Consistency) are explicitly flagged `estimated: true`.
- v1 reference points are transparent configured estimates, not empirically measured rank distributions.

#### Frontend dashboard

- `frontend/lib/api.ts`: authenticated API helper that includes cookies and, when available, the Neon bearer access token.
- `frontend/app/components/valorant-workspace.tsx`:
  - Link/remove/sync Valorant Riot accounts and select the active account.
  - Show `Unverified` status and clear data-source labels.
  - Filters for queue, agent, and map.
  - Overall rating, SVG radar chart, summary metric grid.
  - Category cards with weights, source metrics, percentiles, estimated badges, and explanations.
  - Map statistics table, agent statistics list, recent match log.
  - Empty, loading, sync, and error states.
- `frontend/app/dashboard/page.tsx` now renders the Valorant workspace beneath the profile card.
- `frontend/app/globals.css`: matching purple/gold responsive styles for all workspace components.
- `api/app/main.py`: CORS now allows the `Authorization` header for Neon bearer auth.

#### Documentation

- `docs/valorant-data-source.md` — Riot API endpoints, key requirements, RSO consent, and current access limitations.
- `docs/PROJECT_TRACKER.md` — updated US-02, US-04, US-05, US-06, US-08 statuses and change record.
- `docs/commits/2026-12-16-valorant-provider-account-linking-and-explainable-ratings.md` — detailed commit report.

### 1.2 Test and verification results

| Area | Test / check | Result |
|---|---|---|
| Existing auth/config/health/Neon auth | 8 tests (`test_auth.py`, `test_config.py`, `test_health.py`, `test_neon_auth.py`) | **PASS** |
| Provider HTTP behavior | 4 tests: retries, robots.txt, 403/429 stop, typed errors | **PASS** |
| Rating engine | 5 tests: interpolation/clamping, lower-is-better, validation, weights/explanations | **PASS** |
| Riot VALORANT provider | 4 tests: Account/Content/Match normalization, typed 403/404, missing-key behavior | **PASS** |
| HenrikDev Valorant adapter | Mocked profile/match normalization and provider behavior | **PASS** |
| Riot account linking | 1 test: auth, validation, duplicate, list/filter, ownership isolation, delete | **PASS** |
| Valorant API flow | 1 test: fixture sync/resync, stats/filters, rating, rating config, wrong-game rejection, delete | **PASS** |
| **Total API suite** | **27 tests** | **27 passed, 0 failed** |
| Backend Ruff lint | `python -m ruff check --select E4,E7,E9,F api/app api/tests` | **PASS** |
| Alembic migration | `alembic upgrade head` then `alembic downgrade base` on SQLite | **PASS** |
| Frontend lint | `npm run lint` | **PASS** |
| Frontend typecheck | `npm run typecheck` | **PASS** |
| Frontend production build | `npm run build` | **PASS** |

Not yet verified live: deployed Vercel/Neon environment, Docker Compose runtime, GitHub Actions run, and automated browser E2E. An authenticated local browser smoke was completed against the local Neon-mode API and SQLite database.

### 1.3 Known limitations and remaining work

- The configured Riot development key can access Account-V1 and VAL-CONTENT-V1, but VAL-MATCH-V1 returns 403. Match-history sync remains gated until Riot approves Production API access and RSO for the product.
- RSO sign-in, callback, secure token persistence/refresh/revocation, and PUUID ownership binding are not implemented. Riot ID entry alone does not establish ownership.
- Valorant screenshot import supports in-game and Tracker.gg layouts, ranked and non-ranked examples, and API-side review/confirmation flows. An authenticated local browser smoke extracted and validated the supplied in-game PNG fixture; it was discarded without saving. Review and confirmation using the user's own screenshot remain pending.
- Rating reference points are configured estimates; they should be recalibrated from stored benchmark data.
- Sync endpoints use an in-memory per-user rate limit of five requests per minute; limiter state resets when the API process restarts.
- Weakness detection (US-11) is implemented deterministically from saved rating categories for both games; it uses no LLM or external provider and does not fulfill the separate AI-advice acceptance criterion. Learning resources (US-12), scoreboard AI analysis (US-13), and organizations/events/VOD (US-14–16) are not implemented yet.
- Local browser smoke exercised Neon Auth against a Neon-mode API, using local SQLite; the hosted deployment and cross-origin cookie flow remain unverified. Automated API tests continue to use legacy auth unless a test explicitly supplies a Neon bearer token.
- Neon bearer verification allows a 5-second `iat` clock-skew window; an authenticated local reload passed without API errors after this adjustment.

---

## Live verification report — 2026-12-19

This report records the live provider and backend verification performed for Dev A's two remaining live-data acceptance items:

1. Active HenrikDev Valorant provider.
2. Official Riot League of Legends provider.

### Test scope

The verification was intentionally split into two independent layers:

- **Direct live HTTP checks** confirmed that the configured server-side credentials could reach the external provider and return the expected account/match data.
- **Backend service-path checks** exercised the application's provider adapters, sync service, database persistence, and rating calculation using a fresh temporary SQLite database.

The API keys were read from `api/.env` by the test process. They were not printed, committed, added to frontend configuration, or included in the report.

### Environment and safety controls

- Backend virtual environment: `api/.venv`
- Environment file: `api/.env`
- `VALORANT_PROVIDER=henrik`
- `HENRIK_API_KEY` configured
- `RIOT_API_KEY` configured
- Database for the service-path check: a fresh temporary SQLite file outside the repository
- External requests used the provider's official URLs and server-side authentication headers
- The temporary database was deleted after the checks
- No repository source files or production database records were changed by the live checks

### 1. HenrikDev Valorant live provider check

Test account:

- Riot ID: `Njk#tun`
- Region: `eu`
- Platform: `pc`
- Queue: `competitive`
- Requested match limit: `3`

#### Direct live HTTP result

The following provider endpoints were called directly:

- `GET https://api.henrikdev.xyz/valorant/v1/account/Njk/tun`
- `GET https://api.henrikdev.xyz/valorant/v4/matches/eu/pc/Njk/tun`

Observed result:

| Check | Result |
|---|---|
| Account endpoint HTTP status | `200` |
| Returned account name/tag | `Njk#tun` |
| Match endpoint HTTP status | `200` |
| Match records returned | `3` |

This confirms that the configured HenrikDev key is accepted and that the active account/match endpoints return usable live data.

#### Full backend sync/persistence/rating result

The application's `HenrikValorantProvider` and `sync_valorant_account` service were exercised with the same account and a `3`-match limit.

Observed result:

| Check | Result |
|---|---|
| Provider source | `henrik` |
| Profile name/tag | `Njk#tun` |
| Matches fetched | `3` |
| Matches newly stored | `3` |
| Database match rows for Valorant | `3` |
| Calculated rating | `65.26` |

The database was queried after the sync to confirm that the three returned matches were actually persisted. The sync service therefore completed the live provider call, normalized match handling, database persistence, and rating calculation.

### 2. Riot League of Legends live provider check

Test account:

- Riot ID: `Hide on bush#KR1`
- Region/platform: `kr`
- Queue scope: `all`
- Requested match limit: `3`

#### Direct live HTTP result

The following provider endpoints were called directly:

- `GET https://asia.api.riotgames.com/riot/account/v1/accounts/by-riot-id/Hide%20on%20bush/KR1`
- `GET https://asia.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids`

Observed result:

| Check | Result |
|---|---|
| Account endpoint HTTP status | `200` |
| Returned account name/tag | `Hide on bush#KR1` |
| Match-ID endpoint HTTP status | `200` |
| Match IDs returned | `3` |

This confirms that the configured Riot key is accepted for the account-routing cluster and Match-V5 match-list endpoint used by the League provider.

#### Full backend sync/persistence/rating result

The application's `RiotLeagueProvider` and `sync_league_account` service were exercised with the same account and a `3`-match limit.

Observed result:

| Check | Result |
|---|---|
| Provider source | `riot` |
| Profile name/tag | `Hide on bush#KR1` |
| Matches fetched | `3` |
| Matches newly stored | `3` |
| Database match rows for League | `3` |
| Calculated rating | `56.32` |

The database was queried after the sync to confirm that the three returned matches were actually persisted. The sync service therefore completed account resolution, match-list retrieval, match-detail normalization, database persistence, and rating calculation.

### Independent confirmation

The direct HTTP checks and the full backend service checks were run separately:

- Direct HTTP checks confirmed external provider availability and credential acceptance.
- Backend service checks confirmed application-level normalization, persistence, and rating behavior.
- Database counts were queried after the service checks rather than inferred from the sync response.

The live outputs were reproducible in separate runs:

- HenrikDev: account `200`, match endpoint `200`, `3` matches, sync `3/3`, rating `65.26`.
- League: account `200`, match-ID endpoint `200`, `3` IDs, sync `3/3`, rating `56.32`.

### Verification conclusion

The live provider and backend sync/persistence/rating paths are confirmed for:

- **Dev A item 1 — HenrikDev Valorant:** complete.
- **Dev A item 2 — Riot League:** complete.

The existing project tracker should reflect:

- US-04: Done.
- US-05: Done.
- US-17: live provider/sync verification complete, with rating calibration and RSO ownership work still outstanding.

### What this live verification does not cover

This report does **not** claim that the following have been verified:

- Authenticated `/valorant/.../sync` or `/league/.../sync` HTTP route behavior.
- Neon Auth login/session behavior.
- Frontend dashboard behavior.
- Deployed Vercel/Neon/API configuration.
- Docker Compose runtime.
- GitHub Actions execution.
- Full historical match synchronization.
- Riot Valorant personal match-history access.
- Riot RSO ownership verification.
- Rating recalibration from measured benchmark distributions.

Those items remain separate acceptance or future work.

---

## Part 2 — Step-by-Step User Testing Guide

Two testing paths are provided:

- **Path A (API-only smoke test, no Neon credentials needed):** uses legacy cookie authentication via Swagger or PowerShell. Best for verifying the new backend, provider, sync, stats, and ratings.
- **Path B (Full browser dashboard test):** requires the team's Neon Auth credentials/configuration because `/dashboard` is protected by Neon Auth. Best for verifying the complete UI experience.

You can run both.

### Prerequisites

- Windows PowerShell (commands below use PowerShell)
- Python 3.11 or newer (`python --version`)
- Node.js 20 or newer (`node --version`) and npm
- Optional: a Neon Auth project matching `frontend/.env.example` (for Path B)
- `RIOT_API_KEY` in `api/.env` for server-side Riot API calls; VAL-MATCH sync also needs Riot-approved Production access and RSO
- Run all commands from `D:\benchmarkgg` unless a step says otherwise

### Step 1 — Configure the API environment

1. Open PowerShell and go to the API directory:

   ```powershell
   cd D:\benchmarkgg\api
   ```

2. Copy the example environment file if `api/.env` does not exist:

   ```powershell
   if (-not (Test-Path .env)) { Copy-Item .env.example .env }
   ```

3. For **Path A (legacy cookie auth)**, keep these values in `api/.env`:

   ```dotenv
   ENVIRONMENT=development
   AUTH_PROVIDER=legacy
   DATABASE_URL=sqlite:///./benchmarkgg.db
   JWT_SECRET_KEY=replace-this-with-a-random-secret-at-least-32-characters
   COOKIE_SECURE=false
   COOKIE_SAMESITE=lax
   CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
   ```

   Note: `JWT_SECRET_KEY` must be at least 32 characters. The placeholder in `.env.example` satisfies the length check but should be replaced for any shared use.

4. For **Path B (full UI with Neon Auth)**, also set the team's Neon values in `api/.env`:

   ```dotenv
   AUTH_PROVIDER=neon
   NEON_AUTH_BASE_URL=<same Neon Auth base URL as frontend/.env.local>
   ```

   Optionally set `NEON_AUTH_JWKS_URL` explicitly. If `NEON_AUTH_BASE_URL` is set, JWKS defaults to `<NEON_AUTH_BASE_URL>/.well-known/jwks.json`.

   Keep `DATABASE_URL` as SQLite for a quick local test, or use the team's PostgreSQL URL if testing the shared database. Set `RIOT_API_KEY=<server-side Riot key>` in `api/.env`; never put it in frontend env or commit it. The current development key can test account/content endpoints only; VAL-MATCH sync needs Production+RSO approval. Do not commit `api/.env`.

### Step 2 — Install API dependencies and apply migrations

From `D:\benchmarkgg\api`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
alembic upgrade head
```

Expected result:

- Dependencies install without errors.
- Alembic logs `Running upgrade -> 0001_auth` (first time) and `Running upgrade 0001_auth -> 0002_provider_and_analytics`.
- If you already ran migrations, Alembic reports no new upgrade or stays at head.

### Step 3 — Start the API server

Keep the virtual environment active and run:

```powershell
uvicorn app.main:app --reload --env-file .env
```

Expected result:

- Console shows `Uvicorn running on http://127.0.0.1:8000` and `Application startup complete.`

### Step 4 — Verify API health

Open a **new PowerShell window** and run:

```powershell
Invoke-RestMethod http://localhost:8000/health
```

Expected result:

```text
status database
------ --------
ok     ok
```

If this fails, confirm the API server is still running and `DATABASE_URL` is valid.

### Step 5 — Path A: Test the API with Swagger UI (easiest)

1. Open [http://localhost:8000/docs](http://localhost:8000/docs) in a browser.
2. Expand `POST /auth/register`, click **Try it out**, and use a valid email and a password of 12+ characters:

   ```json
   {"email": "tester@example.com", "password": "correct horse battery"}
   ```

3. Click **Execute**.
   - Expected: HTTP `201`, response contains `id`, `email`, `role: "casual"`, `email_verified: false`.
   - Swagger/browser now holds the `benchmark_access` and `benchmark_refresh` cookies.
4. Expand `GET /auth/me` and click **Execute**.
   - Expected: HTTP `200` with your registered email.
5. Expand `POST /accounts`, click **Try it out**, and execute:

   ```json
   {"game": "valorant", "riot_id": "Njk#tun", "region": "eu", "platform": "pc"}
   ```

   Use a real Riot ID. Linking stores the supplied ID but does not yet verify ownership through Riot Sign On.

   - Expected: HTTP `201`, response includes `id`, `riot_id`, `region: "eu"`, `verified: false`.
   - Copy the returned `id`; it is the `account_id` for the next calls.

6. Expand `GET /accounts`, click **Execute**.
   - Expected: HTTP `200`, an array containing the linked account.
   - Optional: add query parameter `game=valorant`; non-matching game (e.g. `league`) returns `[]`.

7. Expand `POST /valorant/accounts/{account_id}/sync`, click **Try it out**, enter your `account_id`, and use:

   ```json
   {"queue": "competitive", "limit": 20}
   ```

   - The API first resolves the Riot ID through Account-V1 and reads VAL-CONTENT-V1 metadata.
   - Expected current result for an unverified linked account: HTTP `403` explaining that Riot Sign On is required; the app blocks before requesting personal match data. After RSO verification, the current development key would still receive HTTP `503` from VAL-MATCH-V1 until Production API access is approved.
   - After Production API and RSO approval are granted and the OAuth flow is configured, expected success is HTTP `200` with `matches_fetched`, `matches_stored`, `profile_game_name`, `profile_tag_line`, and `rating_overall`.
   - `404`: Riot ID not found. `401`: Benchmark.gg login/session missing.

8. Expand `GET /valorant/accounts/{account_id}/stats`, enter `account_id`, click **Execute**.
   - Expected: HTTP `200` with:
     - `source: "riot"` and a `data_source_label` noting Riot's official API and player opt-in.
     - `summary` containing `games`, `wins`, `losses`, `win_rate`, `acs`, `adr`, `kd_ratio`, `kast_pct`, `headshot_pct`, etc.
     - Non-empty `by_agent`, `by_map`, and `by_role` arrays.
     - `matches` array of recent match summaries.
   - Try optional filters:
     - `agent=<an agent name from by_agent>` → `matches` only for that agent.
     - `map=<a map name from by_map>` → `matches` only for that map.
     - `queue=deathmatch` (no stored data) → HTTP `404` with "No stored Valorant matches...".

9. Expand `GET /valorant/accounts/{account_id}/rating`, enter `account_id`, click **Execute**.
   - Expected: HTTP `200` with:
     - `overall` between 0 and 100.
     - `categories` containing `mechanics`, `macro`, `game_sense`, `consistency`.
     - Every category has `score`, `weight`, `explanation`, `metrics` (each with `value`, `percentile`, `weight`).
     - `game_sense` and `consistency` have `estimated: true`.
     - `formula`, `explanation`, `benchmark_note`, and `data_source_label`.
   - Expected: overall score is consistent with the rating returned by sync.

10. Expand `GET /valorant/rating-config` and execute.
    - Expected: HTTP `200` showing transparent category weights and metric reference points.

11. Optional error/validation checks:
    - `POST /accounts` with `"riot_id": "not-a-riot-id"` → HTTP `422`.
    - `POST /accounts` with the same Riot ID, game, and region again → HTTP `409`.
    - `POST /accounts` with `"game": "lol"` → HTTP `422`.
    - `GET /valorant/accounts/{league_account_id}/stats` for a League-linked account → HTTP `400`.
    - `GET /valorant/accounts/{account_id}/stats` before any sync → HTTP `404`.
    - `DELETE /accounts/{account_id}` → HTTP `204`; subsequent stats request with that id → HTTP `404`.

### Step 6 — Path A alternative: PowerShell API smoke commands

If you prefer the terminal over Swagger, run these from a new PowerShell window (API server must be running). Keep the same window for the session cookies:

```powershell
# 1. Register (also signs you in via cookies)
$registerBody = '{"email":"tester2@example.com","password":"correct horse battery"}'
$user = Invoke-RestMethod -Method Post -Uri http://localhost:8000/auth/register `
  -ContentType 'application/json' -Body $registerBody -SessionVariable apiSession
$user.email

# 2. Check current user
(Invoke-RestMethod -Uri http://localhost:8000/auth/me -WebSession $apiSession).email

# 3. Link a Riot ID
$linkBody = '{"game":"valorant","riot_id":"foeluvhartyuann#vogue","region":"eu","platform":"pc"}'
$account = Invoke-RestMethod -Method Post -Uri http://localhost:8000/accounts `
  -ContentType 'application/json' -Body $linkBody -WebSession $apiSession
$account.id

# 4. Sync matches (requires Riot Production VAL-MATCH access and RSO opt-in)
$syncBody = '{"queue":"competitive","limit":20}'
$sync = Invoke-RestMethod -Method Post `
  -Uri "http://localhost:8000/valorant/accounts/$($account.id)/sync" `
  -ContentType 'application/json' -Body $syncBody -WebSession $apiSession
$sync

# 5. Fetch stats and rating
$stats = Invoke-RestMethod `
  -Uri "http://localhost:8000/valorant/accounts/$($account.id)/stats" -WebSession $apiSession
$stats.summary
$stats.by_map | Select-Object -First 3

$rating = Invoke-RestMethod `
  -Uri "http://localhost:8000/valorant/accounts/$($account.id)/rating" -WebSession $apiSession
$rating.overall
$rating.categories.PSObject.Properties.Name
```

Expected: each call returns data without an exception; `$sync.matches_fetched` is greater than 0, `$stats.by_map` lists maps, `$rating.overall` is a number 0–100, and category names include `mechanics`, `macro`, `game_sense`, `consistency`.

Note: registration/login are limited to 5 requests per minute per IP. If you get HTTP `429`, wait a minute before retrying.

### Step 7 — Path B: Configure and start the frontend for browser UI testing

The frontend uses Neon Managed Auth. For the dashboard to call the API successfully, use the team's Neon configuration.

1. In a new PowerShell window, create `frontend/.env.local` (copy `.env.example` and edit values). It needs:

   ```dotenv
   NEXT_PUBLIC_API_URL=http://localhost:8000
   NEON_AUTH_BASE_URL=<team Neon Auth base URL>
   NEON_AUTH_COOKIE_SECRET=<team cookie secret, at least 32 characters>
   ```

   Use the **same** `NEON_AUTH_BASE_URL` value in `api/.env` with `AUTH_PROVIDER=neon`. Ask a teammate for the values if you do not have them; do not commit `.env.local`.

2. Restart the API so it picks up `AUTH_PROVIDER=neon` and the Neon URL (stop with `Ctrl+C`, then run `uvicorn app.main:app --reload --env-file .env` again from `api/` with the virtual environment active).

3. Install frontend dependencies and start the dev server:

   ```powershell
   cd D:\benchmarkgg\frontend
   npm install
   npm run dev
   ```

   Expected: Next.js starts on `http://localhost:3000`.

4. Open [http://localhost:3000](http://localhost:3000).
   - Expected: Benchmark.gg landing page with "Log in" / account links.

5. Click through to **Create an account** (`/register`), sign up with an email and password through Neon Auth (or log in at `/login` if you already have an account).
   - Expected: after successful auth, you land on `/dashboard`.
   - If you are redirected back to `/login`, check the Neon Auth URL/secret and browser console.

6. On `/dashboard`, expected page elements:
   - Header with Benchmark.gg wordmark and **Log out**.
   - "PLAYER PROFILE" card with your email, account type, and email status.
   - "LINKED ACCOUNTS" panel with the **Riot ID linking** form.

7. Link a Valorant Riot ID:
   - In **Riot ID**, enter `foeluvhartyuann#vogue` (or another existing public Riot ID; format `Name#TAG`).
   - Choose region (`EU` for the sample) and platform (`PC`).
   - Click **Link Valorant account**.
   - Expected: the account appears in the list below with `EU · PC · Unverified`, and the form clears.
   - Expected invalid input: entering a malformed Riot ID (no `#TAG`) shows a validation error; linking the same ID/region twice shows "already linked" (conflict).

8. Sync the account:
   - Click **Sync** next to the linked account.
   - Wait for the Riot requests to complete; match details are fetched from the official API.
   - Expected: a green status note appears: `Synced N matches (X new, Y already stored).` (First sync usually has `Y = 0`; repeated sync has `X = 0`.)
   - Expected before first sync: the report area may show `No stored Valorant matches for this account yet. Run a sync first.` — this is normal until sync completes.
   - If sync fails, the panel shows an error message; see Troubleshooting.

9. View the Valorant report below the accounts panel. Expected sections:
   - **VALORANT PERFORMANCE** header with queue, agent, and map filters.
   - **Data source** note: "Official Riot Games API data (player opt-in required)" plus the benchmark note.
   - **Performance profile** panel: overall score `/ 100`, 4-axis radar chart with Mechanics, Macro, Game sense, Consistency scores, the overall explanation text, and the formula.
   - **Summary** panels: ACS, ADR, K/D, Win Rate, KAST, Headshot %, First K/D, Kill Participation, plus match/round counts.
   - **What drives each score**: four category cards. Each shows score, weight percentage, description, metric rows with values and `P##` percentiles, and an explanation sentence. Game sense and Consistency show an **Estimated category** badge.
   - **Map statistics** table: map name, games, W–L, win %, ACS, K/D, ADR.
   - **Agent statistics** list: agent name, role, games, win rate, ACS, K/D.
   - **Recent matches** table: date, map, agent, result pill, K/D/A, ACS, ADR, KAST %, HS %, FK/FD.
   - All numbers vary depending on the linked player's Riot match history and granted consent.

10. Test filters:
    - Change **QUEUE** to `All stored queues` → report refreshes using all stored matches.
    - Select an **AGENT** from the dropdown → summary/map/agent lists reflect only that agent's matches; all visible matches should show that agent.
    - Select a **MAP** → visible matches should show that map, and summary counts should match.
    - Selecting a combination with no stored matches displays `No stored Valorant matches for this account yet. Run a sync first.` Clear the filters to restore the report.

11. Test account selection/removal:
    - Link a second account (if desired); click its row to select it. The report switches to that account (and shows the no-data message until synced).
    - Click **Remove** on an account. Expected: it disappears from the list; if it was selected, the report switches to another account or returns to the "START HERE" empty state.
    - After both are removed, the empty state says "Link a Riot ID to see your Valorant profile."

12. Log out:
    - Click **Log out** in the header. Expected: redirected to `/login`.
    - Visiting `/dashboard` while logged out should redirect to `/login`.

### Step 8 — Run the automated checks (optional but recommended)

From the repository root (`D:\benchmarkgg`) with the API virtual environment active:

```powershell
cd D:\benchmarkgg
python -m pytest api/tests -q
python -m ruff check --select E4,E7,E9,F api/app api/tests
```

(Alternatively, from `api/`, run `python -m pytest tests -q`.)

Expected:
- `27 passed` (automated tests use in-memory SQLite and deterministic fixtures; no network needed).
- `All checks passed!`

From `D:\benchmarkgg\frontend`:

```powershell
npm run lint
npm run typecheck
npm run build
```

Expected: all commands exit successfully with no errors.

Migration check (optional, from `api/`):

```powershell
$env:DATABASE_URL='sqlite:///./migration-check.db'
python -m alembic upgrade head
python -m alembic downgrade base
Remove-Item Env:DATABASE_URL
Remove-Item .\migration-check.db -ErrorAction SilentlyContinue
```

Expected: Alembic logs upgrade through `0002_provider_and_analytics`, then downgrade back to base with no errors.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `503` during sync with Riot access message | Riot VAL-MATCH-V1 denied access to the configured key / product | Development keys cannot read player match history. Request Production API + RSO approval; do not retry or fall back to scraping. |
| `502` during sync | Riot API network/5xx failure or unexpected response | Check Riot API status and API server logs; retry later without bypassing Riot rate limits. |
| `404` "Riot ID was not found at the data source" | Account-V1 did not resolve the Riot ID | Double-check spelling, tag, and account routing region. |
| `401` on `/accounts` or sync | Not signed in, cookie/session missing, or frontend/API auth mode mismatch | For Swagger/PowerShell Path A, register/login in the same session with `AUTH_PROVIDER=legacy`. For the browser Path B, set API `AUTH_PROVIDER=neon` and the same Neon URL as the frontend, then sign in again. |
| `404` "No stored Valorant matches..." before any report | Account has not been synced yet, or filters matched nothing | Run **Sync** for that account, or clear queue/agent/map filters. |
| `422` on linking | Riot ID is not `Name#TAG` (tag must be 2–12 alphanumeric characters), missing region, or invalid game | Use a format like `Player#EUW` and a supported game (`valorant`, `league`). |
| `409` on linking | Same Riot ID, game, and region is already linked to your user | Use the existing linked account or remove it first. |
| `429` on register/login | More than 5 auth attempts per minute from your IP | Wait 60 seconds and retry. |
| "no such table" / database errors | Migration not applied, or wrong DB file/path | From `api/` run `alembic upgrade head`; confirm `DATABASE_URL` in `api/.env` and that you started `uvicorn` with `--env-file .env`. |
| Browser requests fail with CORS error | API `CORS_ORIGINS` missing the frontend origin | Ensure `CORS_ORIGINS` includes `http://localhost:3000` (and `http://127.0.0.1:3000` if used) and restart the API. |
| Frontend redirects from `/dashboard` to `/login` | Neon Auth is not configured or session missing | Verify `frontend/.env.local` has the correct `NEON_AUTH_BASE_URL` and `NEON_AUTH_COOKIE_SECRET`, restart `npm run dev`, and sign in again. |
| Dashboard shows "Not authenticated" after sign-in | API still in `legacy` mode while frontend sends Neon bearer token, or Neon session did not expose an access token | Set `AUTH_PROVIDER=neon` and matching Neon URL on the API and restart it. Check browser devtools Network tab for the failing request and response. |

---

## Quick test summary checklist

- [ ] API server starts and `GET /health` returns `ok`
- [ ] Alembic at revision `0002_provider_and_analytics`
- [ ] Register/login works and `GET /auth/me` returns user
- [ ] Link Valorant Riot ID returns unverified account
- [ ] Duplicate link returns 409; invalid Riot ID returns 422; other user gets 404
- [ ] Sync returns fetched/stored counts and rating overall
- [ ] Stats return summary, by_agent, by_map, by_role, matches, data-source label
- [ ] Stats filters by queue/agent/map work; empty filter returns 404
- [ ] Rating returns overall, 4 categories with metrics/explanations, estimated flags, benchmark note
- [ ] Rating config shows weights and reference points
- [ ] Frontend sign-up/sign-in reaches `/dashboard`
- [ ] Dashboard links/syncs/removes accounts and shows radar, summaries, map/agent/match tables
- [ ] Automated checks: 21 API tests pass, Ruff passes, frontend lint/typecheck/build pass
