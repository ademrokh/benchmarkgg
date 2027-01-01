# Benchmark.gg Frontend

The Benchmark.gg web application is built with Next.js 16, React 19, and TypeScript. It provides the public landing page, account registration and login screens, and a protected player dashboard.

## Run locally

For the complete local app, follow the root [README quick start](../README.md),
which configures Neon Auth for the browser dashboard and starts both services.
The API's legacy authentication mode is intended for API-only development and
tests; it does not authenticate the dashboard's Neon sessions.

From this directory:

```powershell
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
npm install
```

## API configuration

The frontend uses `http://localhost:8000` by default. Copy `.env.example` to
`.env.local` and set local values:

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000
NEON_AUTH_BASE_URL=https://your-neon-auth-url.neonauth.aws.neon.tech/neondb/auth
NEON_AUTH_COOKIE_SECRET=<generated-secret-at-least-32-characters>
```

Set `NEON_AUTH_BASE_URL` to the same Neon Auth URL configured in `api/.env`, and
generate a random `NEON_AUTH_COOKIE_SECRET` of at least 32 characters. Restart
the development server after changing environment variables. See the
[API README](../api/README.md) for the API Python version and server-side provider
credentials required for live game data.

After configuring `.env.local`, start the frontend:

```powershell
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

For Vercel, set `NEXT_PUBLIC_API_URL` in the Vercel project environment to the deployed
FastAPI origin. Use a Production value for `https://...` and a Preview value only for
preview API routing that you intentionally support.

Set `NEON_AUTH_BASE_URL` and `NEON_AUTH_COOKIE_SECRET` in Vercel for Managed Neon Auth.
Add the exact Vercel production and preview domains to Neon Managed Auth trusted domains.
Configure the FastAPI `CORS_ORIGINS` to include the exact frontend origins that should
call protected API routes.

In Vercel project settings, set the Root Directory to `frontend`, select the Next.js
framework preset, and keep `.env.example` as a local template rather than as deployed
configuration.

Restart the development server after changing environment variables.

Neon project configuration lives in `neon.ts`, and the Neon CLI writes its local
environment values to this directory's ignored `.env.local`. Keep database
connection strings server-side; the browser should continue to call the FastAPI
service rather than connecting directly to Postgres.

## Routes

| Route | Purpose |
| --- | --- |
| `/` | Public product landing page |
| `/register` | Create a player account |
| `/login` | Sign in |
| `/invitations/accept?token=...` | Signed-in invitation acceptance page |
| `/dashboard` | Protected profile view |
| `/dashboard/organizations` | List/create organizations and open the workspace |
| `/dashboard/organizations/[organizationId]` | Organization overview, roster, invitations, calendar/events, availability, and VOD reviews |

Organization resources are visible only to active members. Role controls follow organization
membership roles rather than the global account role. Event times display in a selectable viewer
timezone while retaining the event source timezone, and VOD review embeds are built only for
allowlisted YouTube/Twitch URLs. Invitations are shared as one-time links; no email is sent.

The dashboard reads and signs out through the Neon session. If the Neon SDK exposes an access token, the dashboard forwards it to protected FastAPI routes as `Authorization: Bearer <token>` while the API uses `AUTH_PROVIDER=neon`.

## Commands

| Command | Purpose |
| --- | --- |
| `npm run dev` | Start the Next.js development server |
| `npm run lint` | Run ESLint |
| `npm run typecheck` | Generate Next types and run TypeScript checks |
| `npm run build` | Create a production build |
| `npm run start` | Serve a completed production build |

## Project structure

- `app/page.tsx` - public landing page
- `app/login/page.tsx` - login page
- `app/register/page.tsx` - registration page
- `app/dashboard/page.tsx` - authenticated starter profile
- `app/components/` - shared authentication UI components
- `app/globals.css` - shared theme and application styles

## Valorant thumbnails

Drop authorized thumbnail files into:

- `public/valorant/agents/`
- `public/valorant/maps/`

Use PNG files named with the lowercase item name converted to a hyphenated slug,
for example `agents/kay-o.png` and `maps/ascent.png`. The Valorant
workspace uses these thumbnails in the agent pool and map/match tables. In the
scoreboard import review, the custom agent picker shows these portraits so the
player can select and visually verify an agent against the screenshot. Missing
files show an initial placeholder until the matching image is added.

## Brand logo

The site wordmark uses the transparent PNG at `public/brand-logo.png`.

## Game switcher logos

To replace the game switcher's built-in logos, add transparent PNGs named
`valorant.png` and `league.png` to `public/game-logos/`. The logos are displayed
at 24×24 px in the switcher; if a file is missing, the built-in vector logo is
used.
