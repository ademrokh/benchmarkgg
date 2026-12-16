# Valorant Data Source — Riot Games API

Last updated: 2026-12-16

## Current implementation

Valorant ingestion now uses the official Riot Games Web API through `RiotValorantProvider` (`api/app/games/valorant/riot_provider.py`). The API key is read only by the backend from `RIOT_API_KEY`; it is never sent to or bundled into the browser.

| Need | Riot API | Routing | Current status |
|---|---|---|---|
| Resolve Riot ID to PUUID | Account-V1 `GET /riot/account/v1/accounts/by-riot-id/{gameName}/{tagLine}` | Regional cluster: `americas`, `asia`, `europe` | Tested live with the configured development key |
| Resolve the signed-in Riot account | Account-V1 `GET /riot/account/v1/accounts/me` with RSO access token | Regional cluster | Requires Riot Sign On client approval/credentials; not yet integrated |
| Character/map/act metadata | VAL-CONTENT-V1 `GET /val/content/v1/contents?locale=en-US` | Platform route (`eu`, `na`, `ap`, `kr`, `br`, `latam`) | Tested live with the configured development key |
| Player match history | VAL-MATCH-V1 `GET /val/match/v1/matchlists/by-puuid/{puuid}` and `/matches/{matchId}` | Platform route | Implemented, but the current development key receives 403 |

VAL-MATCH-V1 response data is normalized to the shared provider models and persisted using the existing match, participant, metric, rating, and provider-cache tables. The API does not fall back to op.gg or another scraper. The old op.gg adapter and saved fixtures remain only as historical/offline regression material; the active API route uses Riot.

## Key and access requirements

Riot's Developer Portal documentation distinguishes Development, Personal, and Production API keys. Development keys expire every 24 hours. Riot's VALORANT policy additionally says player-specific stats and training tools require player opt-in through Riot Sign On (RSO); RSO is available to approved Production-key applications.

Live checks made during this migration confirmed:

- Account-V1 resolves a known Riot ID and returns its PUUID with the configured key.
- VAL-CONTENT-V1 returns character, map, and act metadata.
- VAL-MATCH-V1 matchlist returns HTTP 403 with the configured development key.

The sync route blocks unverified accounts with HTTP 403 before requesting personal match data. If a Riot-verified account reaches the provider but Riot denies the endpoint, the route returns an actionable 503 explaining that match history needs Riot-approved Production API access and RSO player opt-in. It does not retry around a 403.

**Do not treat typing a Riot ID into the account-link form as proof of ownership.** Account-V1's by-Riot-ID endpoint is a lookup endpoint and can resolve another person's account. `game_accounts.verified` therefore remains false. The proper next step for player-owned Valorant data is an RSO OAuth flow, followed by server-side validation of the RSO identity against the Riot PUUID being linked. A Benchmark.gg email login is not a substitute for Riot consent.

RSO requires credentials Riot issues after product approval. The environment template lists the expected future variables (`RIOT_RSO_CLIENT_ID`, `RIOT_RSO_CLIENT_SECRET`, `RIOT_RSO_REDIRECT_URI`) as comments; they are not currently configured and no credentials are invented or stored in source. Before launch, register the product, request Production VAL-MATCH-V1 and RSO access, implement secure OAuth state/callback/token storage and revocation, then test with opted-in accounts.

## API behavior and safeguards

- Riot API key is server-only and sent via the required `X-Riot-Token` header over HTTPS.
- Riot API errors are classified by HTTP status; 401/403 are not retried, 404 maps to not found, 429 stops and reports `Retry-After`, and 5xx/network errors are surfaced as provider-unavailable.
- Account lookup uses regional clusters: EU → `europe`, NA/BR/LATAM → `americas`, AP/KR → `asia`.
- VALORANT content and match endpoints use the platform route (for example `eu.api.riotgames.com`).
- API responses and saved normalized match records identify Riot as the source. Existing stored op.gg rows remain labeled as legacy data.
- `RIOT_API_KEY` must never be copied into `frontend/.env.local`, `NEXT_PUBLIC_*`, logs, docs, commits, or client responses. Development keys expire daily and are not for public deployment.

## Official references

- [Riot API reference](https://developer.riotgames.com/apis)
- [VALORANT policy and official APIs](https://developer.riotgames.com/docs/valorant)
- [Developer Portal: keys, response codes, rate limits, product registration](https://developer.riotgames.com/docs/portal)
- [Riot Sign On implementation guide](https://docs.google.com/document/d/1_8i2PvPA3edFHIh1IwfO5vs5rcl04O62Xfj0o7zCP3c/edit)

## Historical notes

The initial MVP used op.gg public profile pages and saved fixtures. That source was removed from the active provider selection as part of the Riot migration. See the prior commit report for the historical investigation and fixture provenance.
