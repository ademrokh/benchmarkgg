"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { authClient } from "../../lib/auth/client";
import { apiBaseUrl, clearBearerToken, getBearerToken } from "../../lib/api";
import GameSwitcher, { type GameKey } from "../components/game-switcher";
import LeagueWorkspace from "../components/league-workspace";
import ValorantWorkspace from "../components/valorant-workspace";

type User = { email: string; emailVerified: boolean; role?: string };

const GAME_STORAGE_KEY = "benchmarkgg:selected-game";

const GAME_COPY: Record<GameKey, { eyebrow: string; intro: string }> = {
  valorant: {
    eyebrow: "PLAYER PROFILE · VALORANT",
    intro: "Link a Riot ID below to build your Valorant performance profile and find your next edge.",
  },
  league: {
    eyebrow: "PLAYER PROFILE · LEAGUE OF LEGENDS",
    intro:
      "Link a Riot ID below to break down damage, CS, vision, KDA, champion pool, and lane matchups across your League games.",
  },
};

function isGameKey(value: string | null): value is GameKey {
  return value === "valorant" || value === "league";
}

export default function DashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [game, setGame] = useState<GameKey>("valorant");

  useEffect(() => {
    let cancelled = false;

    async function loadProfile() {
      try {
        const result = await authClient.getSession();
        if (cancelled) return;
        if (result.error || !result.data?.session) {
          router.replace("/login");
          return;
        }

        const sessionUser = result.data.user;
        let role: string | undefined;

        try {
          const bearerToken = await getBearerToken();
          if (bearerToken) {
            const apiResponse = await fetch(`${apiBaseUrl}/auth/me`, {
              headers: { Authorization: `Bearer ${bearerToken}` },
              cache: "no-store",
            });
            if (apiResponse.ok) {
              const apiUser = (await apiResponse.json()) as { role?: string };
              role = apiUser.role;
            }
          }
        } catch {
          // API profile lookup is optional; keep the Neon Auth profile usable.
        }

        if (!cancelled) {
          setUser({
            email: sessionUser.email,
            emailVerified: sessionUser.emailVerified,
            role,
          });
        }
      } catch (caughtError) {
        if (!cancelled) {
          const message = caughtError instanceof Error && caughtError.message ? caughtError.message : "";
          setError(message || "Could not load your profile. Check your connection and try again.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void loadProfile();
    return () => {
      cancelled = true;
    };
  }, [router]);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const requestedGame = params.get("game");
    if (isGameKey(requestedGame)) {
      window.localStorage.setItem(GAME_STORAGE_KEY, requestedGame);
      queueMicrotask(() => setGame(requestedGame));
      return;
    }
    const stored = window.localStorage.getItem(GAME_STORAGE_KEY);
    if (isGameKey(stored)) {
      queueMicrotask(() => setGame(stored));
    }
  }, []);

  function selectGame(nextGame: GameKey) {
    setGame(nextGame);
    window.localStorage.setItem(GAME_STORAGE_KEY, nextGame);
  }

  async function logOut() {
    setError("");
    try {
      await authClient.signOut();
      clearBearerToken();
      router.replace("/login");
    } catch {
      setError("We couldn’t log you out. Check the API connection and try again.");
    }
  }

  if (loading) {
    return <main className="dashboard-page"><p className="dashboard-status">Loading your profile…</p></main>;
  }

  if (error && !user) {
    return (
      <main className="dashboard-page">
        <p className="form-error" role="alert">{error}</p>
        <Link className="text-link" href="/login">Return to log in</Link>
      </main>
    );
  }

  if (!user) return null;

  const copy = GAME_COPY[game];
  const avatarLetter = user.email.trim().slice(0, 1).toUpperCase() || "B";

  return (
    <main className="dashboard-page">
      <header className="site-header dashboard-header app-header">
        <Link className="wordmark" href="/">
          <span className="wordmark-mark" aria-hidden="true">B</span>
          benchmark<span className="wordmark-dot">.gg</span>
        </Link>
        <div className="app-header-actions">
          <GameSwitcher game={game} onChange={selectGame} />
          <div className="header-user" title={user.email}>
            <span className="header-avatar" aria-hidden="true">{avatarLetter}</span>
            <span className="header-email">{user.email}</span>
          </div>
          <button className="text-button logout-button" onClick={logOut} type="button">
            Log out <span aria-hidden="true">↗</span>
          </button>
        </div>
      </header>

      <section className="dashboard-card dashboard-profile-card">
        <div className="dashboard-profile-copy">
          <p className="eyebrow"><span className="status-dot" /> {copy.eyebrow}</p>
          <h1>You’re in. Let’s get to work.</h1>
          <p className="dashboard-intro">{copy.intro}</p>
        </div>
        <div className="dashboard-profile-meta">
          <dl className="profile-details">
            <div><dt>EMAIL</dt><dd>{user.email}</dd></div>
            <div><dt>ACCOUNT TYPE</dt><dd>{user.role ?? "Neon Auth account"}</dd></div>
            <div><dt>EMAIL STATUS</dt><dd>{user.emailVerified ? "Verified" : "Verification required"}</dd></div>
          </dl>
          {error && <p className="form-error" role="alert">{error}</p>}
          <Link className="text-link dashboard-home-link" href="/">Explore Benchmark <span aria-hidden="true">→</span></Link>
        </div>
      </section>

      {game === "league" ? <LeagueWorkspace /> : <ValorantWorkspace />}
    </main>
  );
}
