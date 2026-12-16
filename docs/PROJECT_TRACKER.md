# Benchmark.gg Project Tracker

Last updated: 2026-12-16

| Story | Description | Status | Files created/modified | Dependencies | Database changes | Tests added | Tests executed and actual result | Outstanding work / acceptance |
|---|---|---|---|---|---|---|---|---|
| US-03 | Repository and deployment foundation | In Review | API config, health, Docker, Compose, CI, Vercel config, Neon auth frontend/backend, env examples, and READMEs | Vercel project; Neon trusted domains and secrets; API host; Docker runtime | No migration; bearer auth materializes users in the existing users table | Health, config, auth, and Neon bearer tests | API suite: 8 passed. Backend Ruff: passed. Frontend lint/typecheck/build: passed. Compose YAML parsed. Live deployment, Docker runtime, and GitHub Actions remain unverified. | Configure live Neon/Vercel/API secrets, deploy, verify health/CORS/cookies/login, then mark Done. |
| US-04 | Valorant source investigation | Not Started | None | Riot or documented third-party source access and terms review | None | None | Not run | Investigate viable sources and save representative fixtures. |
| US-02 | Riot ID linking | Not Started | None | Shared user model and Neon identity mapping | Linked-account migration later | None | Not run | Add owned, unverified Riot accounts and account management UI. |
| US-05 | Valorant provider architecture | Not Started | US-04 | Provider choice and credentials | Match/provider cache models later | None | Not run | Implement provider, normalization, caching, retries, and fixture tests. |
| US-06 | Map statistics | Not Started | US-05 | Match/round data | Match data later | None | Not run | Implement map aggregates and UI states. |
| US-08 | Explainable rating | Not Started | Benchmark dataset and metrics | Rating benchmark source | Rating data later | None | Not run | Implement category formulas, explanations, benchmarks, and radar UI. |
| US-09 | Screenshot import | Not Started | Vision/OCR services and security dependencies | Image storage and provider credentials | Match draft/storage later | None | Not run | Implement secure upload, extraction, correction, validation, and persistence. |
| US-11 | Weakness detection | Not Started | Validated metrics and ratings | AI provider and quotas | None | None | Not run | Generate exactly three evidence-based focus areas or an insufficient-data result. |
| US-12 | Learning resources | Not Started | US-11 weaknesses and resource provider | YouTube/API provider and quotas | None | None | Not run | Map weaknesses to allowed, relevant learning resources. |
| US-13 | Scoreboard AI analysis | Not Started | US-09 and US-11 | AI provider and validated match data | None | None | Not run | Generate structured, numerical evidence-backed match analysis. |
| US-14 | Organizations and invitations | Blocked | Developer B authorization and Must gate | US-02 through US-13 Done | Organization models later | None | Not run | Begin after the Must-story gate. |
| US-15 | Events and availability | Blocked | US-14 | Member authorization and timezone handling | Event models later | None | Not run | Begin after US-14 and the Must gate. |
| US-16 | VOD review | Blocked | US-14 | URL validation and organization authorization | VOD/comment models later | None | Not run | Begin after US-14 and the Must gate. |

## US-03 Change Record

- Commit: `feat(deploy): establish phase-one deployment and Neon auth foundation`
- Commit state: pending
- Existing `.gitignore` and `.github/` are local or implementation changes and must be staged intentionally.
- Live deployment credentials and Docker runtime are not available in the current environment.
