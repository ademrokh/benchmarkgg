# Valorant Data Source — HenrikDev for the Current MVP

Last updated: 2026-12-25

## Current implementation

Valorant ingestion is restricted to the HenrikDev public API adapter through
`HenrikValorantProvider` (`api/app/games/valorant/henrik_provider.py`). `VALORANT_PROVIDER` must be
`henrik`; any other value is rejected at API startup.

| Need | Source | Routing | Current status |
|---|---|---|---|
| Resolve public profile | HenrikDev Account-V1 | `/valorant/v1/account/{name}/{tag}` | Active |
| Rank and season metadata | HenrikDev MMR-V3 | `/valorant/v3/mmr/{affinity}/{platform}/{name}/{tag}` | Active |
| Match history | HenrikDev Matches-V4 | `/valorant/v4/matches/{affinity}/{platform}/{name}/{tag}` | Active |

HenrikDev response data is normalized to the shared provider models and persisted using the existing
match, participant, metric, rating, and provider-cache tables.

## Key and access requirements

Set `HENRIK_API_KEY` on the API server. The key is sent only in the `Authorization` header and is
never exposed to the frontend. The API accepts only `VALORANT_PROVIDER=henrik`.

The sync route accepts public-profile data without a Riot RSO gate. The `verified` field remains
available for future ownership verification, but it is not used by the HenrikDev provider.

## API behavior and safeguards

- Requests are throttled and provider-cache entries are used when available.
- Match-history sync defaults to `queue=all`, which omits the provider queue filter so
  matches from every game mode returned by HenrikDev can be stored. The app syncs the
  20 most recent returned matches per request; the provider's available history and
  API limits still apply.
- The Valorant workspace lists queues found in the account's stored match history and
  applies the selected queue independently to stats and rating requests. An explicit
  queue-specific sync stays scoped to that queue instead of silently retrying all queues.
- Provider errors are classified; 403/429 stop immediately and return actionable API errors.
- API responses and saved normalized match records identify `henrik` as the source.
- HenrikDev v4 match details include each round's winning team and winning-team role. The map report derives the tracked player's attack/defense round records from these fields, and uses only matches whose round entries are complete; missing or partial round data is reported as unavailable.
- Keep action IDs and API credentials server-side; never add them to frontend environment variables.

## Riot Valorant exclusion

The Riot Valorant adapter is not selectable by the application. Riot API credentials are used by
the League of Legends provider only. Riot Valorant Production API access and RSO are not part of
the current Valorant data path.

## Official references

- [Riot API reference](https://developer.riotgames.com/apis)
- [VALORANT policy and official APIs](https://developer.riotgames.com/docs/valorant)
- [Developer Portal: keys, response codes, rate limits, product registration](https://developer.riotgames.com/docs/portal)
- [Riot Sign On implementation guide](https://docs.google.com/document/d/1_8i2PvPA3edFHIh1IwfO5vs5rcl04O62Xfj0o7zCP3c/edit)

## Provider scope

HenrikDev is the only selectable Valorant match-data provider. The unused legacy scraper has been
removed; Riot API credentials are used only by the League of Legends provider.
