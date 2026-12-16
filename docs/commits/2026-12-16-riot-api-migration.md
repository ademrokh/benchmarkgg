# Commit Report — Valorant Riot API Migration

Date: 2026-12-16
Owner: Dev A
Status: Implemented; live match-history access is blocked pending Riot Production API + RSO approval.

## Summary

Switched the active Valorant API provider from the earlier op.gg MVP adapter to official Riot Web APIs. The backend now resolves Riot IDs through Account-V1, resolves agent/map/act names through VAL-CONTENT-V1, and requests matchlists/details through VAL-MATCH-V1. Riot credentials remain server-side in `api/.env` as `RIOT_API_KEY`.

The former op.gg implementation and its real fixtures are retained only for historical regression tests. `get_valorant_provider` now instantiates `RiotValorantProvider`; there is no fallback to scraping.

## Riot docs reviewed

- [Riot API reference](https://developer.riotgames.com/apis)
- [VALORANT policy and official APIs](https://developer.riotgames.com/docs/valorant)
- [Developer Portal API keys, response codes, rate limits](https://developer.riotgames.com/docs/portal)
- [Riot Sign On implementation guide](https://docs.google.com/document/d/1_8i2PvPA3edFHIh1IwfO5vs5rcl04O62Xfj0o7zCP3c/edit)

## Live verification and blocker

- Account-V1 Riot ID lookup succeeded with the configured development key.
- VAL-CONTENT-V1 succeeded and returned content metadata.
- VAL-MATCH-V1 matchlist returned HTTP 403 with the same development key.
- Riot's Valorant policy requires RSO/player opt-in for player-specific match-history/stat products; RSO is available to approved Production-key products. A development key alone cannot complete this data flow.
- Sync rejects unverified Valorant accounts with HTTP 403 before requesting personal match data. If a Riot-verified account reaches a provider-level 401/403, the route returns an actionable 503 explaining the Production API and RSO requirements. The API key is not included in logs/responses.

No Riot OAuth client credentials were supplied. The RSO authorize/callback, code exchange, identity validation, token refresh/revocation, and verified PUUID binding are therefore not falsely simulated or enabled. `game_accounts.verified` remains false. See `docs/valorant-data-source.md` for prerequisites and next steps.

## Changed files

- `api/app/games/valorant/riot_provider.py`: Riot API client, region routing, account/content/profile parsing, match normalization, cache use, per-agent aggregation, typed Riot errors.
- `api/app/providers/base.py`: added `ProviderAuthorizationError`.
- `api/app/core/config.py`, `api/.env.example`: server-side `RIOT_API_KEY` and user-agent settings, RSO config placeholders.
- `api/app/routers/valorant.py`: select Riot provider and return actionable key/approval errors.
- `api/app/games/valorant/service.py`, `api/app/games/valorant/schemas.py`, `api/app/models.py`: official source labels, legacy source identification, provider defaults, and avoid a redundant aggregate request during sync.
- `frontend/app/components/valorant-workspace.tsx`: Riot source copy and ownership/RSO notice.
- `api/tests/test_riot_valorant_provider.py`, `api/tests/test_valorant_api.py`: Riot normalization, routing, auth errors, and key requirements.
- `docs/valorant-data-source.md`, `docs/WORK_SUMMARY_AND_TESTING_GUIDE.md`, `docs/PROJECT_TRACKER.md`: current Riot migration and access status.

## Validation

- API tests: 28 passed (including mock transport tests; no API secret required by tests).
- Ruff: `python -m ruff check --select E4,E7,E9,F api/app api/tests` passed.
- Frontend lint and typecheck passed.
- Live Account-V1/VAL-CONTENT-V1 passed; live VAL-MATCH-V1 403 verified with the provided development key.

## Next steps

1. Register Benchmark.gg and request Production VAL-MATCH-V1 and RSO access with Riot.
2. Obtain RSO client ID/secret and register an HTTPS redirect URI.
3. Implement secure OAuth state, callback/code exchange, protected refresh-token storage, userinfo/Account-V1 `/accounts/me` identity validation, disconnect/revocation, and PUUID-to-Benchmark-user binding.
4. Only fetch/store personal match data for the RSO-opted-in PUUID; then test matchlist and match detail with the approved credentials.
5. Review rating metric coverage against Riot's official match schema before presenting unavailable fields as measured values.
