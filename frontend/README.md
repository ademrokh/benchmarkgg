# Benchmark.gg Frontend

The Benchmark.gg web application is built with Next.js 16, React 19, and TypeScript. It provides the public landing page, account registration and login screens, and a protected player dashboard.

## Run locally

Start the API from the sibling `api` directory first. API setup is documented in [the API README](../api/README.md).

From this directory:

```powershell
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000).

## API configuration

The frontend uses `http://localhost:8000` by default. To point it at another API, add `NEXT_PUBLIC_API_URL` to `.env.local`:

```dotenv
NEXT_PUBLIC_API_URL=http://localhost:8000
```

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
| `/dashboard` | Protected profile view |

The dashboard calls `/auth/me` and attempts `/auth/refresh` once when the access cookie is missing or expired. Logout revokes the refresh session and clears the authentication cookies.

## Commands

| Command | Purpose |
| --- | --- |
| `npm run dev` | Start the Next.js development server |
| `npm run lint` | Run ESLint |
| `npm run build` | Create a production build |
| `npm run start` | Serve a completed production build |

## Project structure

- `app/page.tsx` - public landing page
- `app/login/page.tsx` - login page
- `app/register/page.tsx` - registration page
- `app/dashboard/page.tsx` - authenticated starter profile
- `app/components/` - shared authentication UI components
- `app/globals.css` - shared theme and application styles
