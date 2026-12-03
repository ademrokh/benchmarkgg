"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

type User = { email: string; role: string; email_verified: boolean };

const apiBaseUrl = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

async function loadCurrentUser() {
  const request = () => fetch(`${apiBaseUrl}/auth/me`, { credentials: "include", cache: "no-store" });
  let response = await request();

  if (response.status === 401) {
    const refreshed = await fetch(`${apiBaseUrl}/auth/refresh`, {
      method: "POST",
      credentials: "include",
      cache: "no-store",
    });
    if (!refreshed.ok) return null;
    response = await request();
  }

  if (response.status === 401) return null;
  if (!response.ok) throw new Error("The API could not load your account.");
  return (await response.json()) as User;
}

export default function DashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadCurrentUser()
      .then((currentUser) => {
        if (!currentUser) {
          router.replace("/login");
          return;
        }
        setUser(currentUser);
      })
      .catch(() => setError("Could not connect to the local API. Check that the FastAPI service is running."))
      .finally(() => setLoading(false));
  }, [router]);

  async function logOut() {
    setError("");
    try {
      const response = await fetch(`${apiBaseUrl}/auth/logout`, {
        method: "POST",
        credentials: "include",
      });
      if (!response.ok) throw new Error("The API could not end your session.");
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
        <p className="dashboard-intro">Your account is ready. This is the starting line for your performance profile.</p>
        <dl className="profile-details">
          <div><dt>EMAIL</dt><dd>{user.email}</dd></div>
          <div><dt>ACCOUNT TYPE</dt><dd>{user.role}</dd></div>
          <div><dt>EMAIL STATUS</dt><dd>{user.email_verified ? "Verified" : "Verification link logged by local API"}</dd></div>
        </dl>
        {error && <p className="form-error" role="alert">{error}</p>}
        <Link className="button button-green" href="/">Explore Benchmark <span aria-hidden="true">→</span></Link>
      </section>
    </main>
  );
}
