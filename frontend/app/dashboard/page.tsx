"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { authClient } from "../../lib/auth/client";
import { apiFetch, clearBearerToken } from "../../lib/api";
import {
  clearPendingSignupRole,
  readPendingSignupRole,
  type AccountProfile,
  type SelfSelectableRole,
} from "../../lib/account-profile";
import GameSwitcher, { type GameKey } from "../components/game-switcher";
import BrandMark from "../components/brand-mark";
import LeagueWorkspace from "../components/league-workspace";
import ValorantWorkspace from "../components/valorant-workspace";

type User = { email: string };

const GAME_STORAGE_KEY = "benchmarkgg:selected-game";

function isGameKey(value: string | null): value is GameKey {
  return value === "valorant" || value === "league";
}

export default function DashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [profile, setProfile] = useState<AccountProfile | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [savingTheme, setSavingTheme] = useState(false);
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
        let accountProfile: AccountProfile | null = null;
        try {
          accountProfile = await apiFetch<AccountProfile>("/auth/me");
          let pendingRole: SelfSelectableRole | null = null;
          try {
            pendingRole = readPendingSignupRole(sessionUser.email);
          } catch (caughtError) {
            if (!cancelled) {
              setError(
                caughtError instanceof Error
                  ? caughtError.message
                  : "Could not read the saved signup role.",
              );
            }
          }
          if (pendingRole) {
            if (accountProfile.role !== pendingRole) {
              accountProfile = await apiFetch<AccountProfile>("/auth/me/profile", {
                method: "PATCH",
                body: JSON.stringify({ role: pendingRole }),
              });
            }
            clearPendingSignupRole(sessionUser.email);
          }
        } catch (caughtError) {
          if (!cancelled) {
            setError(
              caughtError instanceof Error
                ? caughtError.message
                : "Could not load your account settings from the API.",
            );
          }
        }

        if (!cancelled) {
          setUser({
            email: sessionUser.email,
          });
          setProfile(accountProfile);
          if (accountProfile && isGameKey(accountProfile.preferred_game)) {
            setGame(accountProfile.preferred_game);
            window.localStorage.setItem(GAME_STORAGE_KEY, accountProfile.preferred_game);
          }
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
    const stored = window.localStorage.getItem(GAME_STORAGE_KEY);
    if (isGameKey(stored)) {
      queueMicrotask(() => setGame(stored));
    }
  }, []);

  async function selectGame(nextGame: GameKey) {
    const previousGame = game;
    setGame(nextGame);
    window.localStorage.setItem(GAME_STORAGE_KEY, nextGame);
    if (!profile) return;
    setError("");
    try {
      const updated = await apiFetch<AccountProfile>("/auth/me/profile", {
        method: "PATCH",
        body: JSON.stringify({ preferred_game: nextGame }),
      });
      setProfile(updated);
    } catch (caughtError) {
      setGame(previousGame);
      window.localStorage.setItem(GAME_STORAGE_KEY, previousGame);
      setError(caughtError instanceof Error ? caughtError.message : "Could not save your default game.");
    }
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

  async function toggleTheme() {
    if (!profile || savingTheme) return;

    const previousProfile = profile;
    const nextTheme = profile.theme === "dark" ? "light" : "dark";
    setProfile({ ...profile, theme: nextTheme });
    setSavingTheme(true);
    setError("");

    try {
      const updated = await apiFetch<AccountProfile>("/auth/me/profile", {
        method: "PATCH",
        body: JSON.stringify({ theme: nextTheme }),
      });
      setProfile(updated);
    } catch (caughtError) {
      setProfile(previousProfile);
      setError(caughtError instanceof Error ? caughtError.message : "Could not save your theme preference.");
    } finally {
      setSavingTheme(false);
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

  const avatarLetter = (profile?.display_name?.trim().slice(0, 1) || user.email.trim().slice(0, 1) || "B")
    .toUpperCase();

  return (
    <div
      className="dashboard-shell"
      data-density={profile?.dashboard_density ?? "comfortable"}
      data-theme={profile?.theme ?? "light"}
    >
      <header className="site-header dashboard-header app-header">
        <div className="app-header-inner">
          <Link className="wordmark" href="/">
            <BrandMark />
            benchmark<span className="wordmark-dot">.gg</span>
          </Link>
          <div className="app-header-actions">
            <GameSwitcher game={game} onChange={selectGame} />
            <Link className="header-organizations-link" href="/dashboard/organizations">
              Organizations
            </Link>
            <Link
              aria-label="Open profile and account settings"
              className="header-user"
              href="/dashboard/profile"
              title="Profile and account settings"
            >
              <span className="header-avatar" aria-hidden="true">
                {profile?.avatar_url ? <img src={profile.avatar_url} alt="" /> : avatarLetter}
              </span>
              <span className="header-email">{profile?.display_name || user.email}</span>
            </Link>
            <button
              aria-checked={profile?.theme === "dark"}
              aria-label={profile?.theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              className="theme-switch"
              disabled={!profile || savingTheme}
              onClick={() => void toggleTheme()}
              role="switch"
              type="button"
            >
              <span className="theme-switch-icon" data-active={profile?.theme === "light"} aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" focusable="false">
                  <circle cx="12" cy="12" r="4" />
                  <path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42" />
                </svg>
              </span>
              <span className="theme-switch-track" aria-hidden="true">
                <span className="theme-switch-thumb" />
              </span>
              <span className="theme-switch-icon" data-active={profile?.theme === "dark"} aria-hidden="true">
                <svg viewBox="0 0 24 24" fill="none" focusable="false">
                  <path d="M20.2 15.1A8.5 8.5 0 0 1 8.9 3.8 8.5 8.5 0 1 0 20.2 15.1Z" />
                </svg>
              </span>
            </button>
            <button className="text-button logout-button" onClick={logOut} type="button">
              Log out <span aria-hidden="true">↗</span>
            </button>
          </div>
        </div>
      </header>

      <main className="dashboard-page">
        {error && <p className="form-error dashboard-notice" role="alert">{error}</p>}
        {game === "league" ? <LeagueWorkspace /> : <ValorantWorkspace />}
      </main>
    </div>
  );
}
