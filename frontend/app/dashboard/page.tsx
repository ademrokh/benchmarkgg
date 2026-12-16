"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { authClient } from "../../lib/auth/client";

type User = { email: string; emailVerified: boolean; role?: string };

const apiBaseUrl = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

export default function DashboardPage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    authClient
      .getSession()
      .then(async (result) => {
        if (result.error || !result.data?.session) {
          router.replace("/login");
          return;
        }

        const sessionUser = result.data.user;
        const session = result.data.session as typeof result.data.session & { access_token?: string };

        if (session.access_token) {
          const apiResponse = await fetch(`${apiBaseUrl}/auth/me`, {
            headers: { Authorization: `Bearer ${session.access_token}` },
            cache: "no-store",
          });

          if (apiResponse.ok) {
            const apiUser = (await apiResponse.json()) as { role?: string };
            setUser({
              email: sessionUser.email,
              emailVerified: sessionUser.emailVerified,
              role: apiUser.role,
            });
            return;
          }
        }

        setUser({
          email: sessionUser.email,
          emailVerified: sessionUser.emailVerified,
        });
      })
      .catch(() => setError("Could not connect to Neon Auth. Check the authentication configuration."))
      .finally(() => setLoading(false));
  }, [router]);

  async function logOut() {
    setError("");
    try {
      await authClient.signOut();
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
          <div><dt>ACCOUNT TYPE</dt><dd>{user.role ?? "Neon Auth account"}</dd></div>
          <div><dt>EMAIL STATUS</dt><dd>{user.emailVerified ? "Verified" : "Verification required"}</dd></div>
        </dl>
        {error && <p className="form-error" role="alert">{error}</p>}
        <Link className="button button-green" href="/">Explore Benchmark <span aria-hidden="true">→</span></Link>
      </section>
    </main>
  );
}
