# Benchmark.gg Project Tracker

Last updated: 2026-12-16

| Story | Description | Status | Files created/modified | Dependencies | Database changes | Tests added | Tests executed and actual result | Outstanding work / acceptance |
|---|---|---|---|---|---|---|---|---|
| US-03 | Repository and deployment foundation | In Review | API config, health, Docker, Compose, CI, Vercel config, Neon auth frontend/backend, env examples, and READMEs | Vercel project; Neon trusted domains and secrets; API host; Docker runtime | No migration; bearer auth materializes users in the existing users table | Health, config, auth, and Neon bearer tests | API suite: 8 passed. Backend Ruff: passed. Frontend lint/typecheck/build: passed. Compose YAML parsed. Live deployment, Docker runtime, and GitHub Actions remain unverified. | Configure live Neon/Vercel/API secrets, deploy, verify health/CORS/cookies/login, then mark Done. |
| US-04 | Valorant source investigation | In Review | `docs/valorant-data-source.md`, `api/app/games/valorant/riot_provider.py` | Riot product/API approval and RSO for personal match data | None | `test_riot_valorant_provider.py` | Riot Account-V1 and VAL-CONTENT-V1 live-tested; VAL-MATCH-V1 returned 403 with development key | Obtain Production-key and RSO approval; current dev key cannot read player match history. |
| US-02 | Riot ID linking | In Review | `api/app/models.py`, `api/app/schemas.py`, `api/app/routers/accounts.py`, `api/migrations/versions/0002_provider_and_analytics.py`, `frontend/app/components/valorant-workspace.tsx`, `frontend/lib/api.ts` | Shared user model and Neon identity mapping; Riot RSO consent | `game_accounts` table in migration 0002 | `test_riot_account_linking_and_ownership_isolation` | API suite covers ownership isolation, validation, duplicates, delete; Riot ID lookup works but is not ownership proof | Implement RSO OAuth and bind verified RSO PUUID to the account before fetching personal stats. |
| US-05 | Valorant provider architecture | In Review | `api/app/providers/{base,cache,http}.py`, `api/app/games/valorant/riot_provider.py`, `api/app/routers/valorant.py` | Riot API key; Production VAL-MATCH access and RSO opt-in for match history | Existing `provider_cache`, match, participant, metric tables | `test_riot_valorant_provider.py`, `test_valorant_api.py` | Riot provider fixture tests pass; live Account-V1/VAL-CONTENT succeed; live VAL-MATCH returns expected 403 for dev key | Riot is the active source; no scraper fallback. Keep API key server-only; complete RSO after Riot approval. |
| US-06 | Map statistics | In Review | `api/app/games/valorant/metrics.py`, `api/app/games/valorant/service.py`, `api/app/games/valorant/schemas.py`, `frontend/app/components/valorant-workspace.tsx` | US-05; match/round data | Match/participant/metric tables in migration 0002 | `test_valorant_provider_parses_real_fixtures`, `test_valorant_sync_stats_and_rating_endpoints` | Map aggregates, filters, empty state, and map table covered by tests; migration upgrade/downgrade passed | Extend UI tests when a browser test harness is added; verify with full historical sync. |
| US-08 | Explainable rating | In Review | `api/app/services/rating.py`, `api/app/games/valorant/config.py`, `api/app/games/valorant/service.py`, `frontend/app/components/valorant-workspace.tsx` | Benchmark dataset and metrics | `ratings`, `benchmarks`, `metric_snapshots` tables in migration 0002 | `test_rating.py`, `test_rating_engine_is_explainable_and_weighted` | Percentile interpolation, transparent weights, explanations, estimated labels, persisted ratings, rating-config endpoint, and radar UI implemented | v1 percentiles use transparent configured reference estimates, not measured rank distributions; recalibrate with `benchmarks` data. |
| US-09 | Screenshot import | Not Started | Vision/OCR services and security dependencies | Image storage and provider credentials | Match draft/storage later | None | Not run | Implement secure upload, extraction, correction, validation, and persistence. |
| US-11 | Weakness detection | Not Started | Validated metrics and ratings | AI provider and quotas | None | None | Not run | Generate exactly three evidence-based focus areas or an insufficient-data result. |
| US-12 | Learning resources | Not Started | US-11 weaknesses and resource provider | YouTube/API provider and quotas | None | None | Not run | Map weaknesses to allowed, relevant learning resources. |
| US-13 | Scoreboard AI analysis | Not Started | US-09 and US-11 | AI provider and validated match data | None | None | Not run | Generate structured, numerical evidence-backed match analysis. |
| US-14 | Organizations and invitations | Blocked | Developer B authorization and Must gate | US-02 through US-13 Done | Organization models later | None | Not run | Begin after the Must-story gate. |
| US-15 | Events and availability | Blocked | US-14 | Member authorization and timezone handling | Event models later | None | Not run | Begin after US-14 and the Must gate. |
| US-16 | VOD review | Blocked | US-14 | URL validation and organization authorization | VOD/comment models later | None | Not run | Begin after US-14 and the Must gate. |

## US-02/US-04/US-05/US-06/US-08 Change Record

- Commits: `1f4dea6` (API/provider/rating), `628a730` (web/auth), `e3bd983` (docs).
- Shared interface (`api/app/providers/base.py`) and migration `0002_provider_and_analytics` remain ready for Dev B's League adapter.
- The active Valorant source has since migrated from the initial op.gg MVP adapter to the Riot Web API; see `docs/valorant-data-source.md`.
- Initial implementation report: `docs/commits/2026-12-16-valorant-provider-account-linking-and-explainable-ratings.md`.
- Initial test results are recorded in that report; current Riot migration verification (28 API tests passing) is in `docs/commits/2026-12-16-riot-api-migration.md`.

## US-03 Change Record

- Commit: `feat(deploy): establish phase-one deployment and Neon auth foundation`
- Commit state: pending
- Existing `.gitignore` and `.github/` are local or implementation changes and must be staged intentionally.
- Live deployment credentials and Docker runtime are not available in the current environment.
