# Commit Report - League Account Access Control & Riot Sign On

Date: 2026-12-17

## Summary

Tightened League of Legends account ownership so each signed-in Benchmark.gg user can only view and
manage League accounts linked to their own login. Typing a Riot ID still saves an account record,
but personal match sync, stats, and ratings stay locked until ownership is proven through Riot Sign
On (RSO). Multiple League accounts can be linked and independently verified under one Benchmark.gg
account.

## Backend changes

- `api/app/services/riot_rso.py`: server-side Riot Sign On OAuth client with signed, expiring state
  tokens (bound to Benchmark user, region, game, and optional account), authorization-code exchange
  at `https://auth.riotgames.com/token`, and verified Riot identity lookup via Account-V1
  `GET /riot/account/v1/accounts/me` on the region's routing cluster. Riot errors map to provider
  errors without retrying 401/403.
- `api/app/routers/riot_oauth.py`:
  - `GET /riot/oauth/start` (authenticated) validates the owned account/region, rejects
    non-League games and already-verified accounts, returns 503 when RSO is not configured, sets an
    HTTP-only state cookie, and returns the Riot authorize URL.
  - `GET /riot/oauth/callback` requires the state cookie to match, rejects cancelled/expired
    states, exchanges the code, fetches `/accounts/me`, binds `provider_account_id` (PUUID) and
    `verified=true`, merges a typed Riot ID account to the RSO identity (including renames),
    prevents rebinding a verified account to another PUUID, enforces per-user isolation, and
    redirects to `/dashboard?game=league&account_id=...&league=verified` or `league_error=...`.
- `api/app/routers/league.py`: `_league_account` now rejects unverified League accounts with HTTP
  403 and Riot Sign On guidance before any provider call. Ownership lookups always filter by both
  account ID and authenticated user ID.
- `api/app/routers/accounts.py`: list/create/delete and `get_owned_account` continue to scope every
  query to the authenticated user; another user's account ID returns 404.
- `api/app/models.py`, `api/migrations/versions/0003_game_account_provider_id.py`: adds
  `game_accounts.provider_account_id` for the verified Riot PUUID.
- `api/app/core/config.py`, `api/app/main.py`, `api/.env.example`: `FRONTEND_URL` and
  `RIOT_RSO_CLIENT_ID`/`RIOT_RSO_CLIENT_SECRET`/`RIOT_RSO_REDIRECT_URI` configuration, RSO router
  registration, and DELETE in CORS methods.

## Frontend changes

- `frontend/app/components/league-workspace.tsx`: adds "Link with Riot Sign On" and per-account
  "Verify with Riot" actions, locks unverified accounts behind a verification panel instead of
  loading personal stats, displays sync only for verified accounts, reads
  `league=verified`/`account_id`/`league_error` redirect parameters, and updates the linked-account
  helper text. Multiple League accounts remain listed and selectable.
- `frontend/app/dashboard/page.tsx`: honors the `game` query parameter from the RSO redirect and
  persists the selected game.
- `frontend/app/globals.css`: adds outline button and League link-action layout styles.

## Security / ownership notes

- Riot Sign On is the official ownership proof; a Benchmark.gg email is not treated as Riot account
  ownership. RSO credentials are issued only after Riot product approval.
- The state is a signed JWT with a nonce and 10-minute expiry and must match an HTTP-only cookie set
  on the same browser before the callback proceeds.
- Provider secrets (`RIOT_API_KEY`, `RIOT_RSO_CLIENT_SECRET`, `JWT_SECRET_KEY`) remain server-side.

## Tests and verification

- API tests: 44 passed (`pytest`), including new coverage for unverified 403s, cross-user isolation
  across list/stats/rating/sync/delete/RSO start, multiple verified League accounts under one user,
  RSO start/callback/state-cookie validation, typed-account rename merge, verified-account rebind
  rejection, RSO-not-configured 503, and the RSO client's official authorize/token/accounts-me
  requests with a mocked HTTP transport.
- Frontend: `npm run lint`, `npm run typecheck`, and `npm run build` passed.

## Outstanding work

- Live RSO verification requires approved `RIOT_RSO_CLIENT_ID`, `RIOT_RSO_CLIENT_SECRET`, and
  `RIOT_RSO_REDIRECT_URI` credentials plus the registered callback URI; it was verified with mocked
  transport only in this environment.
- Live League match sync still depends on a deployed `RIOT_API_KEY` with League Match-V5 access.
- VALORANT account verification can reuse this RSO flow once Riot approves the product's RSO and
  Production VAL-MATCH access.
