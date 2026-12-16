# US-02 / US-04 / US-05 / US-06 / US-08 Valorant Provider, Account Linking, Map Stats and Explainable Ratings

## 1. Commit Information

- Commit name: Valorant provider layer, Riot ID linking, map statistics, and explainable ratings
- Commit message: `feat(valorant): add provider layer, account linking, map stats and explainable ratings`
- Commit hash: Not available; changes are uncommitted.
- Date: 2026-12-16
- Developer: Dev A (AI coding agent)
- Related user stories: US-02, US-04, US-05, US-06, US-08
- Phase: M1
- Category: Feature

## 2. Executive Summary

This change adds the shared provider contract (`api/app/providers/base.py`) and migration
`0002_provider_and_analytics` that Dev B's League adapter consumes, plus an end-to-end Valorant
vertical slice: op.gg source investigation and saved fixtures, a polite throttled/cached op.gg
adapter, owned/unverified Riot ID linking, match/participant/metric persistence, map/agent/role
aggregates, an explainable weighted rating engine, and a dashboard workspace with account linking,
sync, radar, explanations, map/agent stats, and match history.

## 3. Detailed Changes

- Added normalized Pydantic models and abstract `GameProvider` interface with `fetch_profile`,
  `fetch_matches`, and `fetch_agent_or_champion_stats`.
- Added `ProviderHttpClient` with throttling, robots.txt checks, retries/backoff, typed errors,
  immediate stop on 403/429, and `provider_cache` read/write helpers with TTLs.
- Added SQLAlchemy models and Alembic migration `0002_provider_and_analytics` for `game_accounts`,
  `provider_cache`, `matches`, `match_participants`, `metric_snapshots`, `ratings`, and
  `benchmarks`.
- Added Riot ID validation and `/accounts` endpoints (create, list, delete) with per-user
  ownership isolation and duplicate protection.
- Added op.gg Valorant adapter parsing Next.js flight profile/metadata, server-action stats, and
  match history into normalized models; action IDs are env-overridable.
- Added Valorant metrics/aggregates, sync service persisting matches/participants/metric snapshots
  and ratings, and endpoints for sync, stats (queue/agent/map filters), rating, and rating config.
- Added shared explainable rating engine with linear percentile interpolation, configurable
  category/metric weights, estimated-category labels, per-metric backing evidence, and formulas.
- Added dashboard workspace UI: link/remove/sync accounts, select account, data-source label,
  radar chart, summary metrics, category explanations, map/agent tables, and match log.
- Added offline fixture-replay tests using real saved op.gg fixtures and updated docs/tracker.

## 4. Files Created

- `api/app/providers/__init__.py`, `api/app/providers/base.py`, `api/app/providers/cache.py`,
  `api/app/providers/http.py`
- `api/app/games/__init__.py`, `api/app/games/valorant/__init__.py`,
  `api/app/games/valorant/config.py`, `api/app/games/valorant/metrics.py`,
  `api/app/games/valorant/provider.py`, `api/app/games/valorant/schemas.py`,
  `api/app/games/valorant/service.py`
- `api/app/services/rating.py`, `api/app/routers/accounts.py`, `api/app/routers/valorant.py`
- `api/migrations/versions/0002_provider_and_analytics.py`
- `api/tests/fixtures/valorant/opgg_profile.html`,
  `api/tests/fixtures/valorant/opgg_stats_competitive.txt`,
  `api/tests/fixtures/valorant/opgg_matches_competitive.txt`,
  `api/tests/fixtures/valorant/opgg_teammates_competitive.txt`
- `api/tests/test_provider_http.py`, `api/tests/test_rating.py`,
  `api/tests/test_valorant_provider.py`, `api/tests/test_valorant_api.py`
- `frontend/lib/api.ts`, `frontend/app/components/valorant-workspace.tsx`
- `docs/valorant-data-source.md`
- `docs/commits/2026-12-16-valorant-provider-account-linking-and-explainable-ratings.md`

## 5. Files Modified

- `api/app/models.py`: new analytics/provider/account tables.
- `api/app/schemas.py`: `Game`, Riot ID validation, account response with computed `riot_id`,
  sync request.
- `api/app/main.py`: register accounts/Valorant routers; allow `Authorization` CORS header.
- `api/.env.example`: document provider user agent and op.gg action overrides.
- `frontend/app/dashboard/page.tsx`: render Valorant workspace.
- `frontend/app/globals.css`: workspace, report, radar, table, and responsive styles.
- `docs/PROJECT_TRACKER.md`: story statuses and change record.

## 6. Files Deleted or Renamed

None.

## 7. Backend Changes

- `POST /accounts`, `GET /accounts?game=`, `DELETE /accounts/{id}` require authenticated user
  ownership; accounts are stored `verified=false`.
- `POST /valorant/accounts/{id}/sync` fetches profile, agent stats, and matches (queue/limit
  configurable), upserts matches/participants/metric snapshots, recomputes and stores a rating.
- `GET /valorant/accounts/{id}/stats` returns summary, agent/map/role aggregates, recent matches,
  and explicit data-source label; supports `queue`, `agent`, and `map` filters.
- `GET /valorant/accounts/{id}/rating` returns overall score, category breakdown with backing
  metrics/percentiles/weights, formula, explanation, version, and benchmark note.
- `GET /valorant/rating-config` exposes the transparent v1 weights and reference points.
- Provider errors map to 503 (blocked/robots), 404 (not found), 502 (unavailable/unparseable).

## 8. Frontend Changes

- Added authenticated API helper supporting cookie auth and optional Neon bearer access token.
- Dashboard now includes Riot ID linking form (region/platform), account list with unverified
  status, sync/remove actions, and status/error feedback.
- Valorant report includes queue/agent/map filters, overall score, SVG radar chart, summary
  metrics, category cards with metric evidence and estimated badges, map stats table, agent list,
  match log, and visible data-source/benchmark notes.

## 9. Database Changes

- New migration `0002_provider_and_analytics` (down revision `0001_auth`) creates:
  `game_accounts`, `provider_cache`, `matches`, `match_participants`, `metric_snapshots`,
  `ratings`, `benchmarks` with indexes and uniqueness constraints.
- Upgrade and downgrade both verified on SQLite.

## 10. Security Implications

- Account endpoints enforce per-user ownership (404 for other users' accounts).
- Riot ID/region/platform inputs validated and normalized; no arbitrary URLs accepted from users.
- Scraping respects robots.txt, throttles, stops on 403/429, identifies itself, and caches to limit
  load; no credentials or private data are collected.
- Provider raw payloads are stored as JSON; no secrets are stored in cache.
- CORS now permits the `Authorization` header for Neon bearer auth.
- Rate limiting is applied to auth endpoints; provider sync endpoints rely on auth and caching and
  should get explicit per-user rate limits before public launch.

## 11. Dependencies and Integrations

- No new Python or npm runtime dependencies; uses existing FastAPI, httpx, SQLAlchemy, Pydantic.
- External data source: op.gg public Valorant profile pages (unofficial; see
  `docs/valorant-data-source.md`).
- Dev B integration: `api/app/providers/base.py`, `GameProvider`, normalized models, cache/HTTP
  helpers, `api/app/services/rating.py`, and migration `0002` are game-agnostic.

## 12. Tests and Verification

- `python -m pytest api/tests -q`: **21 passed** (8 existing + 13 new).
- New tests: rating interpolation/weights/explanations; HTTP retries, robots, 403/429, typed
  errors; real-fixture provider parsing and DB cache; API account linking/ownership isolation;
  sync/stats/rating/filter/error flows.
- `python -m ruff check --select E4,E7,E9,F api/app api/tests`: passed.
- Alembic `upgrade head` then `downgrade base` on SQLite: passed.
- `npm run lint` in `frontend`: passed.
- `npm run typecheck` in `frontend`: passed.
- `npm run build` in `frontend`: passed (dashboard route built).
- Live op.gg replay was verified during investigation before saving fixtures; automated tests do
  not call the network.

## 13. Breaking Changes and Compatibility

- New migration must be applied before using account/Valorant endpoints.
- Existing auth endpoints and user model remain compatible; `game_accounts` links to `users`.
- op.gg server action IDs are build-specific and may rotate; override via env vars documented in
  `api/.env.example`.

## 14. Known Issues and Remaining Work

- Rating percentiles use transparent configured reference estimates, not measured rank
  distributions; calibrate from stored `benchmarks` once data is collected.
- op.gg scraping is unofficial and fragile; screenshot import (US-09) and keyed API fallback
  remain future work.
- Riot ID ownership stays unverified (no Riot verification flow).
- Frontend was verified by lint/typecheck/build; live end-to-end browser flow against a deployed
  API/Neon session was not exercised in this environment.
- No per-user rate limit on sync yet; add before public launch.

## 15. Acceptance Criteria

- US-02: owned, unverified Riot accounts and management UI implemented and tested — completed
  (live UI verification pending).
- US-04: source investigation, robots/terms decision, and real fixtures saved — completed.
- US-05: provider interface, normalization, caching, retries, and fixture tests — completed for
  Valorant; League adapter pending Dev B.
- US-06: map aggregates and UI states — completed.
- US-08: category formulas, explanations, reference benchmarks, and radar UI — completed with
  configured reference estimates.

## 16. Next Steps

1. Dev B implements League adapter against `GameProvider` and the shared migration/models.
2. Add per-user sync rate limiting and background/cached refresh policy.
3. Calibrate rating reference points from collected benchmark data.
4. Verify end-to-end dashboard flow against deployed API and Neon auth.
5. Implement US-09 screenshot import fallback and subsequent AI/weakness stories.
