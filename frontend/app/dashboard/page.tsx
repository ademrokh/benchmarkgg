"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { authClient } from "../../lib/auth/client";
import { apiBaseUrl, clearBearerToken, getBearerToken } from "../../lib/api";
import ValorantWorkspace from "../components/valorant-workspace";

type User = { email: string; emailVerified: boolean; role?: string };

export default function DashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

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

  return (
    <main className="dashboard-page">
      <header className="site-header dashboard-header">
        <Link className="wordmark" href="/">
          <span className="wordmark-mark" aria-hidden="true">B</span>
          benchmark<span className="wordmark-dot">.gg</span>
        </Link>
        <button className="text-button" onClick={logOut} type="button">Log out <span aria-hidden="true">↗</span></button>
      </header>
      <section className="dashboard-card">
        <p className="eyebrow"><span className="status-dot" /> PLAYER PROFILE</p>
        <h1>You’re in. Let’s get to work.</h1>
        <p className="dashboard-intro">Your account is ready. Link a Riot ID below to build your Valorant performance profile.</p>
        <dl className="profile-details">
          <div><dt>EMAIL</dt><dd>{user.email}</dd></div>
          <div><dt>ACCOUNT TYPE</dt><dd>{user.role ?? "Neon Auth account"}</dd></div>
          <div><dt>EMAIL STATUS</dt><dd>{user.emailVerified ? "Verified" : "Verification required"}</dd></div>
        </dl>
        {error && <p className="form-error" role="alert">{error}</p>}
        <Link className="button button-green" href="/">Explore Benchmark <span aria-hidden="true">→</span></Link>
      </section>
      <ValorantWorkspace />
    </main>
  );
}
