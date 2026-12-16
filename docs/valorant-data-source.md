# Valorant Data Source Investigation (US-04)

Date: 2026-12-16
Owner: Dev A
Status: Decision recorded; fixtures captured from the live public source.

## Sources checked

| Source | Result | Notes |
|---|---|---|
| `op.gg/valorant` | Available | Public profile HTML returned 200; `robots.txt` allows general crawling (`User-agent: *`). Profile and game metadata are embedded in Next.js server-rendered flight data; recent matches and agent stats are loaded through same-origin RSC server-action POSTs. |
| `blitz.gg` | Rejected | `robots.txt` disallows profile and match paths. |
| `u.gg` | Rejected | Returned HTTP 403. |
| `tracker.gg` | Rejected | Returned HTTP 403. |
| Riot/third-party match API (`api.henrikdev.xyz`) | Not used | Returned HTTP 401; needs an API key that is not available for this project. |
| `vlr.gg` | Not primary | Esports statistics only, not per-player public match history. |
| `valorant-api.com` | Reference only | Static agent/map/rank metadata; no player match history. |

## Decision

Use **op.gg** as the primary public data source for Valorant profile, agent statistics, and recent
match history. Keep the adapter behind the shared `GameProvider` interface so it can be replaced
with a keyed official/Riot-approved API later without changing persistence, rating, or UI code.

`valorant-api.com`/op.gg embedded metadata is used for agent names, roles, map names, and rank names.
The data source is displayed in the UI and API responses (`data_source_label`) and is labelled as
unofficial scraped public profile data.

## Access and ethics controls

- Shared HTTP client sends an identifying `User-Agent` (`PROVIDER_USER_AGENT` override) and
  `Accept-Language`.
- Every request is throttled to one request per `min_interval_seconds` (2 s for op.gg in production).
- `robots.txt` is fetched and enforced before provider requests.
- HTTP 403/429 stops immediately with `ProviderBlockedError` (mapped to HTTP 503 by the API);
  no bypass or retry-around is attempted.
- Transient 5xx/network failures retry at most twice with exponential backoff.
- Responses are cached in PostgreSQL `provider_cache` with TTLs: profile and agent stats 6 h,
  match list 1 h. Cache entries are keyed by provider, game, endpoint, and normalized parameters.
- Only public profile pages are fetched. No login cookies, credential sharing, or user scraping.
- Saved real fixtures are kept under `api/tests/fixtures/valorant/` for deterministic tests; tests
  never hit the live network.

## Known fragility

The op.gg profile page uses Next.js server actions whose action IDs are build-specific. The IDs
observed during investigation are:

- agent/statistics action: `40f84215c0839269c5bc24e38b0a8c5d0ecbf5de08`
- recent matches action: `4049a0e3f627049acc6980e87b25b22afb6b2a40a3`

They can rotate when op.gg redeploys. The adapter allows overriding them with
`OPGG_VALORANT_STATS_ACTION` and `OPGG_VALORANT_MATCHES_ACTION`, and raises a typed
`ProviderUnavailableError` (HTTP 502) when a response no longer contains the expected payload.
A future improvement is discovering the action IDs from the profile page bundle at runtime or
moving to a supported API key. Screenshot import (US-09) remains the fallback when scraping fails.

## Captured fixtures

Sample public profile: `foeluvhartyuann#vogue` (EU), captured 2026-12-16.

| File | Content |
|---|---|
| `api/tests/fixtures/valorant/opgg_profile.html` | Profile page HTML with embedded Next.js flight data (profile, agent/map metadata, season ids). |
| `api/tests/fixtures/valorant/opgg_stats_competitive.txt` | Agent/statistics server-action RSC response for competitive queue. |
| `api/tests/fixtures/valorant/opgg_matches_competitive.txt` | Recent-match-list server-action RSC response (20 matches). |
| `api/tests/fixtures/valorant/opgg_teammates_competitive.txt` | Teammates server-action response, retained as extra reference for future enrichment (not parsed yet). |

These fixtures contain only publicly visible game data. No account credentials or secrets are stored.
