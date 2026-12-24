# League of Legends Data Source — Riot Games API

Last updated: 2026-12-17

## Current implementation

League of Legends ingestion uses the official Riot Games Web API through
`RiotLeagueProvider` (`api/app/games/league/riot_provider.py`). The API key is read only by the
backend from `RIOT_API_KEY`; it is never sent to or bundled into the browser. Public Data Dragon
requests are made without the Riot token.

| Need | Riot API | Routing | Notes |
|---|---|---|---|
| Resolve Riot ID to PUUID | Account-V1 `GET /riot/account/v1/accounts/by-riot-id/{gameName}/{tagLine}` | Regional cluster: `europe`, `americas`, `asia`, `sea` | Platform aliases such as `euw`/`euw1` and `na`/`na1` are normalized server-side |
| Summoner level and profile icon | Summoner-V4 `GET /lol/summoner/v4/summoners/by-puuid/{puuid}` | Platform route | Optional enrichment; sync still works if profile fields are missing |
| Ranked standing | League-V4 `GET /lol/league/v4/entries/by-summoner/{summonerId}` | Platform route | Rank display only; unranked or denied responses are tolerated |
| Match history IDs | Match-V5 `GET /lol/match/v5/matches/by-puuid/{puuid}/ids` | Regional cluster | Defaults to all queues (no queue filter); supports known queue IDs and `type=ranked`, `type=normal`, `type=tourney`, and `type=tutorial`; unrecognized queue IDs are still stored under their numeric ID |
| Match details | Match-V5 `GET /lol/match/v5/matches/{matchId}` | Regional cluster | All 10 participants are returned, which lets the backend identify the opposing laner |
| Champion names and icons | Data Dragon `versions.json` and `cdn/{version}/data/en_US/champion.json` | Public CDN (no API key) | Cached in `provider_cache`; failures only remove icons/display names and never block stats |

## Supported regions

Platform aliases are mapped to Riot platform hosts (`euw1`, `eun1`, `na1`, `br1`, `la1`, `la2`,
`tr1`, `ru`, `me1`, `kr`, `jp1`, `oc1`, and Southeast Asia platform hosts) and regional clusters
(`europe`, `americas`, `asia`, `sea`). The frontend exposes the main League platform regions and
sends the chosen region when linking an account.

## Normalization and analytics

Match-V5 participants are normalized into the shared `NormalizedMatch` model and persisted in the
existing `matches`, `match_participants`, `metric_snapshots`, and `ratings` tables with
`game="league"`.

The tracked player's lane is derived from `teamPosition` (falling back to `individualPosition`;
unrecognized positions become `OTHER`). The lane opponent is the opposing-team participant with
the same valid `teamPosition`, or the same `individualPosition` when needed. This powers the
"best/worst win rate vs champion per lane" view. For modes without assigned lanes (such as ARAM),
the player is grouped under `Other` and matchup cards are omitted.

League analytics include:

- Summary: games, wins/losses, win rate, KDA and K/D, damage per game/minute and damage share,
  CS per game/minute, vision score per game/minute, gold per game/minute, kill participation,
  average game length, and match-to-match damage/KDA standard deviation.
- Roles played: games, win rate, KDA, CS/min, damage/min, vision score, and kill participation.
- Champion pool: most played champions plus highest and lowest win-rate champions (preferring
  champions with at least two games when available). The highest and lowest lists are partitioned
  so the same champion never appears in both.
- Lane matchups: all tracked opponents grouped by role. Best and worst win-rate opponents are
  selected only from opponents with at least five games in that role, and both are omitted when
  fewer than five games are available.
- Coaching insights: strengths, focus areas, and up to three concrete improvement goals with
  current value, target, and advice.

## Rating configuration

`api/app/games/league/config.py` defines the League category/metric/weight configuration consumed
by the shared rating engine (`api/app/services/rating.py`). Categories are Combat (30%), Farming
(25%), Vision (20%), Consistency (15%, marked estimated), and Impact (10%). Reference points are
transparent v1 estimates rather than measured rank distributions and should be recalibrated with
stored `benchmark` data later. The configuration is exposed at `GET /league/rating-config`.

## API endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/league/rating-config` | Return the transparent League rating configuration |
| `POST` | `/league/accounts/{accountId}/sync` | Sync recent League matches for an owned League account (`queue` defaults to `all`, `limit`) |
| `GET` | `/league/accounts/{accountId}/stats` | Return League summary, champions, roles, lane matchups, coaching insights, and matches (filters: `queue`, `role`, `champion`) |
| `GET` | `/league/accounts/{accountId}/rating` | Return the explainable League rating for a queue scope (filter: `queue`) |
| `GET` | `/league/accounts/{accountId}/weaknesses` | Return the three lowest-scoring rating categories with their source metrics, or an explicit insufficient-data result (filter: `queue`) |

All League endpoints require authentication, enforce account ownership, and reject Valorant
accounts with HTTP 400. Provider 401/403 responses become actionable 503 responses; 404 becomes an
unknown-Riot-ID response. League sync does not require the Valorant-only RSO verification gate,
but typing a Riot ID is still not proof of ownership and should be paired with RSO / Production API
onboarding before personal-data access is considered verified.

## Future improvements: Riot Sign On ownership access control (pending Production API approval)

Riot account ownership verification is intentionally deferred until the project has an approved
Production API key and Riot Sign On (RSO) client credentials. Typing a Riot ID is only a lookup and
does not prove ownership. When Riot approves the product, implement the following access-control
design:

- **Per-user isolation:** continue scoping every account listing, deletion, League sync, stats, and
  rating request by the authenticated Benchmark.gg `user_id`; another user's account ID should
  return `404 {"detail":"Linked account not found."}`. Support multiple League accounts under one
  Benchmark.gg login.
- **RSO OAuth flow:** add `GET /riot/oauth/start` (authenticated) and `GET /riot/oauth/callback`.
  Start should validate an owned account/region, reject non-League games and already-verified
  accounts, return `503` with clear configuration guidance when RSO is unconfigured, set a signed
  expiring `state` JWT plus an HTTP-only cookie bound to the Benchmark user/region/account, and
  redirect to `https://auth.riotgames.com/authorize` (`response_type=code`, `scope=openid`).
- **Callback verification:** require the cookie to match the signed state, exchange the code at
  `https://auth.riotgames.com/token`, and resolve the signed-in Riot identity through Account-V1
  `GET /riot/account/v1/accounts/me` on the region's routing cluster. Bind the returned PUUID to
  `game_accounts.provider_account_id` (new nullable column with an Alembic migration), mark
  `verified=true`, merge a typed Riot ID account with the RSO `gameName`/`tagLine` (including
  renames), and reject rebinding an already-verified account to a different PUUID. Redirect to
  `<FRONTEND_URL>/dashboard?game=league&account_id=...&league=verified` or `league_error=...`.
- **Verified gate:** reject unverified League accounts with HTTP 403 and RSO guidance on sync,
  stats, and rating before any Riot provider call. Keep `verified=false` for typed Riot IDs.
- **Frontend UX:** add “Link with Riot Sign On” and per-account “Verify with Riot” actions, lock
  unverified accounts behind a verification panel instead of loading personal stats, show sync only
  for verified accounts, and handle the callback query parameters on the dashboard.
- **Configuration:** add `RIOT_RSO_CLIENT_ID`, `RIOT_RSO_CLIENT_SECRET`,
  `RIOT_RSO_REDIRECT_URI` (must exactly match the URI registered with Riot and point at
  `<API origin>/riot/oauth/callback`), and `FRONTEND_URL` (defaults to the first `CORS_ORIGINS`
  entry). Keep all client secrets server-side.
- **Tests:** cover unverified 403s, cross-user isolation for list/stats/rating/sync/delete/start,
  multiple verified accounts per user, state-cookie validation, callback binding/rename merge,
  verified-account rebind rejection, RSO-not-configured 503, and the RSO client against a mocked
  HTTP transport. Live RSO testing is possible only after Riot approval.

A Benchmark.gg email address is not a substitute for Riot consent, and Riot does not expose an
email-verification endpoint for Riot accounts. Until RSO is available, the UI should continue to
label typed Riot IDs as unverified rather than presenting them as verified ownership.

## Key and access requirements

- `RIOT_API_KEY` must be enabled for League Account-V1, Summoner-V4, League-V4, and Match-V5.
- `RIOT_RSO_CLIENT_ID`, `RIOT_RSO_CLIENT_SECRET`, and `RIOT_RSO_REDIRECT_URI` are required for
  ownership verification and are issued only after Riot approves the product for RSO.
- `FRONTEND_URL` controls the dashboard redirect after RSO completes (defaults to the first
  `CORS_ORIGINS` entry).
- Production deployment and personal-data use should follow Riot's Production key and player
  consent requirements; development keys expire daily and are rate-limited.
- `RIOT_API_KEY`, `RIOT_RSO_CLIENT_SECRET`, and `JWT_SECRET_KEY` must never be copied into
  `frontend/.env.local`, `NEXT_PUBLIC_*`, logs, docs, commits, or client responses.
- The backend never sends the Riot token to Data Dragon and never retries around a 401/403.

## Official references

- [Riot API reference](https://developer.riotgames.com/apis)
- [Riot Sign On implementation guide](https://docs.google.com/document/d/1_8i2PvPA3edFHIh1IwfO5vs5rcl04O62Xfj0o7zCP3c/edit)
- [League of Legends API documentation](https://developer.riotgames.com/docs/lol)
- [Data Dragon](https://developer.riotgames.com/docs/lol#data-dragon)
- [Developer Portal: keys, response codes, rate limits](https://developer.riotgames.com/docs/portal)
