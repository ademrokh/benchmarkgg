# Valorant Data Source — HenrikDev for the Current MVP

Last updated: 2026-12-17

## Current implementation

Valorant ingestion currently uses the HenrikDev public API adapter through
`HenrikValorantProvider` (`api/app/games/valorant/henrik_provider.py`). The active provider is selected
by `VALORANT_PROVIDER`, which defaults to `henrik`.

| Need | Source | Routing | Current status |
|---|---|---|---|
| Resolve public profile | HenrikDev Account-V1 | `/valorant/v1/account/{name}/{tag}` | Active |
| Rank and season metadata | HenrikDev MMR-V3 | `/valorant/v3/mmr/{affinity}/{platform}/{name}/{tag}` | Active |
| Match history | HenrikDev Matches-V4 | `/valorant/v4/matches/{affinity}/{platform}/{name}/{tag}` | Active |

HenrikDev response data is normalized to the shared provider models and persisted using the existing
match, participant, metric, rating, and provider-cache tables.

## Key and access requirements

Set `HENRIK_API_KEY` on the API server. The key is sent only in the `Authorization` header and is
never exposed to the frontend. The API accepts `VALORANT_PROVIDER=henrik`, `opgg`, or `riot`.

The sync route accepts public-profile data without the Riot RSO gate when `VALORANT_PROVIDER=henrik`.
The `verified` field remains available for future Riot ownership verification.

## API behavior and safeguards

- Requests are throttled and provider-cache entries are used when available.
- Provider errors are classified; 403/429 stop immediately and return actionable API errors.
- API responses and saved normalized match records identify `henrik` as the source.
- Keep action IDs and API credentials server-side; never add them to frontend environment variables.

## Future Riot source

The Riot adapter remains available for explicit opt-in with `VALORANT_PROVIDER=riot`. It requires
Riot-approved Production VAL-MATCH-V1 access and RSO player opt-in. The current Riot route also
requires `game_accounts.verified=true`, which is intentionally not established by Riot ID entry.
RSO credentials and callback/token handling are still not implemented.

## Official references

- [Riot API reference](https://developer.riotgames.com/apis)
- [VALORANT policy and official APIs](https://developer.riotgames.com/docs/valorant)
- [Developer Portal: keys, response codes, rate limits, product registration](https://developer.riotgames.com/docs/portal)
- [Riot Sign On implementation guide](https://docs.google.com/document/d/1_8i2PvPA3edFHIh1IwfO5vs5rcl04O62Xfj0o7zCP3c/edit)

## Historical notes

The initial MVP used op.gg public profile pages and saved fixtures. Riot was activated for a later
migration, but the active source is now HenrikDev. The legacy op.gg adapter and Riot adapter remain
available through `VALORANT_PROVIDER=opgg` and `VALORANT_PROVIDER=riot`.
