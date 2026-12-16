# Benchmark.gg Project Tracker

Last updated: 2026-12-16

| Story | Assigned to | Description | Status | Files created/modified | Dependencies | Database changes | Tests added | Tests executed and actual result | Outstanding work / acceptance |
|---|---|---|---|---|---|---|---|---|---|
| US-01 | Adem (Dev A) | Account creation and role-based access | In Review | Legacy and Neon auth API, login/register UI, role-aware dashboard, auth migrations | US-03 deployment and auth foundation | Existing `users.role` and refresh-session tables; no role migration added | Registration/login/refresh/logout, verification, config, and Neon bearer tests | API suite: 8 passed. Auth tests cover registration, role default, login, refresh, logout, and email verification. Live Neon sign-up/sign-in remains unverified. | Verify role assignment in the UI and live Neon flow, then mark Done. |
| US-02 | Ahmed Rayen (Dev B) | Riot ID linking | Not Started | None | Shared user model and Neon identity mapping | Linked-account migration later | None | Not run | Add owned, unverified Riot accounts and account management UI. |
| US-03 | Adem (Dev A) | Repository and deployment foundation | In Review | API config, health, Docker, Compose, CI, Vercel config, Neon auth frontend/backend, env examples, and READMEs | Vercel project; Neon trusted domains and secrets; API host; Docker runtime | No migration; bearer auth materializes users in the existing users table | Health, config, auth, and Neon bearer tests | API suite: 8 passed. Backend Ruff: passed. Frontend lint/typecheck/build: passed. Compose YAML parsed. Live deployment, Docker runtime, and GitHub Actions remain unverified. | Configure live Neon/Vercel/API secrets, deploy, verify health/CORS/cookies/login, then mark Done. |
| US-04 | Adem (Dev A) + Ahmed Rayen (Dev B) | Valorant source investigation | Not Started | None | Riot or documented third-party source access and terms review | None | None | Not run | Investigate viable sources and save representative fixtures. |
| US-05 | Adem (Dev A) | Valorant provider architecture | In Review | Riot account, match-list, and match endpoints with direct Riot API client and normalized responses | `RIOT_API_KEY` and Riot regional routing | Riot key is server-side only; no cache migration yet | Provider unit tests with mocked Riot responses | 11 focused API tests passed; provider account and pagination fixtures passed | Add live Riot API verification and caching; then mark Done. |
| US-06 | Adem (Dev A) | Map statistics | In Review | Map aggregation endpoint for match count, wins, losses, and round win rate | US-05 | Match data remains provider-only; no persistence yet | Map aggregation tests with mocked match payloads | 11 focused API tests passed; two-match/one-map fixture passed | Validate real match payload fields, expose attack/defense UI, and mark Done. |
| US-07 | Ahmed Rayen (Dev B) | League role and champion statistics | Not Started | None | US-04 | Match/provider data and champion indexes later | None | Not run | Implement role/champion aggregates and queue filtering. |
| US-08 | Adem (Dev A) + Ahmed Rayen (Dev B) | Explainable rating | Not Started | Benchmark dataset and metrics | Rating benchmark source | Rating data later | None | Not run | Implement category formulas, explanations, benchmarks, and radar UI. |
| US-09 | Adem (Dev A) | Screenshot import | Not Started | Vision/OCR services and security dependencies | Image storage and provider credentials | Match draft/storage later | None | Not run | Implement secure upload, extraction, correction, validation, and persistence. |
| US-10 | Ahmed Rayen (Dev B) | Visibility and account deletion | Not Started | None | Shared authentication and authorization | Privacy settings and deletion handling later | None | Not run | Implement private/organization visibility and linked-data account deletion. |
| US-11 | Adem (Dev A) + Ahmed Rayen (Dev B) | Weakness detection | Not Started | Validated metrics and ratings | AI provider and quotas | None | None | Not run | Generate exactly three evidence-based focus areas or an insufficient-data result. |
| US-12 | Adem (Dev A) + Ahmed Rayen (Dev B) | Learning resources | Not Started | US-11 weaknesses and resource provider | YouTube/API provider and quotas | None | None | Not run | Map weaknesses to allowed, relevant learning resources. |
| US-13 | Adem (Dev A) + Ahmed Rayen (Dev B) | Scoreboard AI analysis | Not Started | US-09 and US-11 | AI provider and validated match data | None | None | Not run | Generate structured, numerical evidence-backed match analysis. |
| US-14 | Adem (Dev A) | Organizations and invitations | Blocked | Ahmed Rayen (Dev B) authorization and Must gate | US-02 through US-13 Done | Organization models later | None | Not run | Begin after the Must-story gate. |
| US-15 | Adem (Dev A) | Events and availability | Blocked | US-14 | Member authorization and timezone handling | Event models later | None | Not run | Begin after US-14 and the Must gate. |
| US-16 | Adem (Dev A) | VOD review | Blocked | US-14 | URL validation and organization authorization | VOD/comment models later | None | Not run | Begin after US-14 and the Must gate. |

## US-03 Change Record

- Commit: `feat(deploy): establish phase-one deployment and Neon auth foundation`
- Commit: `fix(ci): update workflow actions and expose GitHub workflows`
- Commit state: committed
- Live deployment credentials and Docker runtime are not available in the current environment.

## US-01 Change Record

- Implemented in the uncommitted/current phase-one auth work and the deployed-foundation commit history.
- Local legacy registration, login, refresh, logout, email verification, and role data are implemented and tested.
- The Neon Managed Auth frontend integration and role-aware dashboard are implemented.
- Live Neon registration/sign-in and role-specific acceptance remain unverified.
