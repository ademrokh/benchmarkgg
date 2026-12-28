"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { authClient } from "../../../lib/auth/client";
import { apiBaseUrl, apiFetch, clearBearerToken, getBearerToken } from "../../../lib/api";
import { accountRoleLabel, type AccountProfile } from "../../../lib/account-profile";
import BrandMark from "../../components/brand-mark";
import ProfileSettings from "../../components/profile-settings";

type User = { email: string; emailVerified: boolean };

export default function ProfilePage() {
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [profile, setProfile] = useState<AccountProfile | null>(null);
  const [error, setError] = useState("");
  const [deleteError, setDeleteError] = useState("");
  const [deletingAccount, setDeletingAccount] = useState(false);
  const [applicationDataDeleted, setApplicationDataDeleted] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;

    async function loadProfile() {
      try {
        const sessionResult = await authClient.getSession();
        if (cancelled) return;
        if (sessionResult.error || !sessionResult.data?.session) {
          router.replace("/login");
          return;
        }

        const sessionUser = sessionResult.data.user;
        setUser({ email: sessionUser.email, emailVerified: sessionUser.emailVerified });
        const accountProfile = await apiFetch<AccountProfile>("/auth/me");
        if (!cancelled) setProfile(accountProfile);
      } catch (caughtError) {
        if (!cancelled) {
          setError(
            caughtError instanceof Error
              ? caughtError.message
              : "Could not load your account settings. Check the API connection and try again.",
          );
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

  async function deleteAccount() {
    if (!window.confirm("Permanently delete your Benchmark.gg profile and all linked game data?")) return;

    setDeletingAccount(true);
    setDeleteError("");
    try {
      const bearerToken = await getBearerToken();
      if (!bearerToken) throw new Error("Your session expired. Log in again before deleting your account.");

      if (!applicationDataDeleted) {
        const response = await fetch(`${apiBaseUrl}/auth/me`, {
          method: "DELETE",
          headers: { Authorization: `Bearer ${bearerToken}` },
          credentials: "include",
          cache: "no-store",
        });
        if (response.status !== 204 && response.status !== 410) {
          let message = `Could not delete your Benchmark.gg data (HTTP ${response.status}).`;
          try {
            const body = (await response.json()) as { detail?: unknown };
            if (typeof body.detail === "string") message = body.detail;
          } catch {
            message = `Could not delete your Benchmark.gg data (HTTP ${response.status}; invalid error response).`;
          }
          throw new Error(message);
        }
        setApplicationDataDeleted(true);
      }

      const deletion = await authClient.deleteUser({});
      if (deletion.error) {
        throw new Error(
          `Your Benchmark.gg data was deleted, but the sign-in account could not be deleted: ${deletion.error.message}`,
        );
      }

      await authClient.signOut();
      clearBearerToken();
      router.replace("/login");
    } catch (caughtError) {
      setDeleteError(
        caughtError instanceof Error ? caughtError.message : "Could not complete account deletion.",
      );
    } finally {
      setDeletingAccount(false);
    }
  }

  if (loading) {
    return <main className="dashboard-page"><p className="dashboard-status">Loading your profile…</p></main>;
  }

  if (!user) {
    return (
      <main className="dashboard-page">
        {error && <p className="form-error" role="alert">{error}</p>}
        <Link className="text-link" href="/login">Return to log in</Link>
      </main>
    );
  }

  return (
    <div
      className="dashboard-shell"
      data-density={profile?.dashboard_density ?? "comfortable"}
      data-theme={profile?.theme ?? "light"}
    >
      <header className="site-header dashboard-header app-header profile-page-header">
        <div className="app-header-inner">
          <Link className="wordmark" href="/">
            <BrandMark />
            benchmark<span className="wordmark-dot">.gg</span>
          </Link>
          <Link className="profile-back-link" href="/dashboard">
            <span aria-hidden="true">←</span> Dashboard
          </Link>
        </div>
      </header>

      <main className="dashboard-page profile-page">
        <section className="dashboard-card dashboard-profile-card">
          <div className="dashboard-profile-copy">
            <p className="eyebrow"><span className="status-dot" /> ACCOUNT PROFILE</p>
            <h1>{profile?.display_name ? `Welcome, ${profile.display_name}.` : "Your account"}</h1>
            <p className="dashboard-intro">Manage your profile, preferences, and account privacy.</p>
          </div>
          <div className="dashboard-profile-meta">
            <dl className="profile-details">
              <div><dt>EMAIL</dt><dd>{user.email}</dd></div>
              <div><dt>ACCOUNT TYPE</dt><dd>{profile ? accountRoleLabel(profile.role) : "Unavailable"}</dd></div>
              <div><dt>EMAIL STATUS</dt><dd>{user.emailVerified ? "Verified" : "Verification required"}</dd></div>
            </dl>
          </div>
        </section>

        {error && <p className="form-error dashboard-notice" role="alert">{error}</p>}

        {profile ? (
          <ProfileSettings profile={profile} onSaved={setProfile} />
        ) : (
          <section className="dashboard-card profile-settings" aria-labelledby="profile-settings-heading">
            <h2 id="profile-settings-heading">Profile &amp; preferences</h2>
            <p className="form-error" role="alert">
              {error || "Account settings could not be loaded. Check the API connection and try again."}
            </p>
          </section>
        )}

        <section className="dashboard-card account-controls" aria-labelledby="account-controls-heading">
          <div className="account-controls-copy">
            <p className="panel-kicker">PRIVACY &amp; ACCOUNT</p>
            <h2 id="account-controls-heading">Your profile is private</h2>
            <p>
              Only you can access your Benchmark.gg profile. Organization sharing is unavailable until
              organization features exist.
            </p>
          </div>
          <div className="account-controls-actions">
            {deleteError && <p className="form-error" role="alert">{deleteError}</p>}
            <button
              className="button account-delete-button"
              type="button"
              disabled={deletingAccount}
              onClick={() => void deleteAccount()}
            >
              {deletingAccount ? "Deleting account…" : "Delete account"}
            </button>
          </div>
        </section>
      </main>
    </div>
  );
}
