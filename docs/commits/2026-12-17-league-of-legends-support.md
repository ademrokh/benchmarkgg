# Commit Report — League of Legends Support & Game Switcher

Date: 2026-12-17

## Summary

Added a complete League of Legends analytics workspace alongside Valorant, backed by Riot's
official Account-V1, Summoner-V4, League-V4, Match-V5, and Data Dragon APIs. After login, the
dashboard now has a sticky header with a game-switcher dropdown (styled with Valorant and League
logos), persisted selection, compact profile details, and the matching game workspace.

## Backend changes

- `api/app/games/league/riot_provider.py`: `RiotLeagueProvider` with platform/regional routing,
  Riot ID resolution, ranked profile enrichment, Data Dragon champion metadata caching, Match-V5
  queue filtering, and normalization of all 10 participants. The tracked player's opposing laner
  is inferred from the opposing team's matching `teamPosition`/`individualPosition`.
- `api/app/games/league/metrics.py`: summary metrics (damage, CS/min, vision, KDA, kill
  participation, gold, damage share, consistency), role aggregates, champion aggregates,
  highest/lowest win-rate champions, lane-matchup aggregates with best/worst opponent per role,
  and strengths/focus/improvement-plan insights.
- `api/app/games/league/config.py`: League category/metric/weight configuration for the shared
  explainable rating engine.
- `api/app/games/league/service.py`: sync/persistence/load/rating/stats orchestration plus sync
  fallback to all queues when a requested ranked queue has no matches.
- `api/app/games/league/schemas.py`, `api/app/routers/league.py`: API response models and
  ownership-checked endpoints (`/league/accounts/{id}/sync`, `/stats`, `/rating`,
  `/league/rating-config`) with actionable provider error mapping.
- `api/app/providers/base.py`: added optional League-specific fields to `NormalizedMatch`.
- `api/app/games/valorant/riot_provider.py`: `RiotApiClient.get_json` now supports unauthenticated
  public metadata requests and explicit timeouts without forwarding `X-Riot-Token`.
- `api/app/schemas.py`, `api/app/main.py`: `LeagueSyncRequest` and League router registration.

## Frontend changes

- `frontend/app/components/game-switcher.tsx`: accessible dropdown with Valorant and League
  logos, descriptions, and selected state.
- `frontend/app/dashboard/page.tsx`: modern sticky header with game switcher, user chip, logout,
  compact profile card, persisted game selection, and conditional League/Valorant workspace.
- `frontend/app/components/league-workspace.tsx`: Riot ID linking with League platform regions,
  sync queue selector, account management, RadarChart rating, summary cards, rating category
  breakdown, coaching insights and goals, roles, champion pool, highest/lowest win-rate
  champions, lane matchup cards with opponent chips, and match log with filters.
- `frontend/app/globals.css`: styling for the header, game switcher, League workspace, component
  bars/cards, responsive layouts, and sticky header behavior.

## Tests and verification

- API tests: 37 passed (`pytest`), including 9 new League provider/API/metrics tests covering
  normalization, Data Dragon key isolation, missing metadata tolerance, routing errors, sync,
  persistence, deduplication, rating, filters, ownership isolation, queue fallback, end-to-end
  mocked Riot transport, and actionable 403 translation.
- Frontend: `npm run lint`, `npm run typecheck`, and `npm run build` passed.

## Outstanding work

- Verify live League match retrieval with the deployed `RIOT_API_KEY` and an eligible account;
  Riot Production access/rate limits apply for production usage.
- v1 League rating reference points are transparent configured estimates; recalibrate with stored
  benchmark data when available.
- Consider Riot Sign On binding before presenting linked Riot IDs as verified ownership.
