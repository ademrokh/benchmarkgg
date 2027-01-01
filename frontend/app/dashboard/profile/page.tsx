"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { authClient } from "../../../lib/auth/client";
import { apiBaseUrl, apiFetch, clearBearerToken, getBearerToken } from "../../../lib/api";
import {
  accountRoleLabel,
  type AccountProfile,
} from "../../../lib/account-profile";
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
  const [deletePassword, setDeletePassword] = useState("");
  const [showDeleteConfirmation, setShowDeleteConfirmation] = useState(false);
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

  function beginAccountDeletion() {
    if (!window.confirm("Permanently delete your Benchmark.gg profile and all linked game data?")) return;
    setDeleteError("");
    setDeletePassword("");
    setShowDeleteConfirmation(true);
  }

  async function deleteAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setDeletingAccount(true);
    setDeleteError("");
    try {
      if (!user || !deletePassword) {
        throw new Error("Enter your current password to confirm account deletion.");
      }

      const reauthentication = await authClient.signIn.email({
        email: user.email,
        password: deletePassword,
      });
      if (reauthentication.error || !reauthentication.data?.user) {
        throw new Error(
          `Password verification failed: ${reauthentication.error?.message ?? "No user was returned."}`,
        );
      }
      clearBearerToken();

      const bearerToken = await getBearerToken();
      if (!bearerToken) throw new Error("Your session expired. Log in again before deleting your account.");

      if (!applicationDataDeleted) {
        const response = await fetch(`${apiBaseUrl}/auth/me`, {
          method: "DELETE",
          headers: { Authorization: `Bearer ${bearerToken}` },
          credentials: "include",
          cache: "no-store",
        });
        if (response.status !== 204) {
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

      const signOut = await authClient.signOut();
      clearBearerToken();
      if (signOut.error) {
        throw new Error(`Your account was deleted, but sign-out failed: ${signOut.error.message}`);
      }
      setShowDeleteConfirmation(false);
      router.replace("/login?account-deleted=1");
    } catch (caughtError) {
      setDeleteError(
        caughtError instanceof Error ? caughtError.message : "Could not complete account deletion.",
      );
    } finally {
      setDeletingAccount(false);
      setDeletePassword("");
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
              Only you can access your personal profile data. Organization sharing is scoped to the
              organizations where you have an active membership.
            </p>
          </div>
          <div className="account-controls-actions">
            {deleteError && <p className="form-error" role="alert">{deleteError}</p>}
            {showDeleteConfirmation ? (
              <form className="account-delete-confirmation" onSubmit={(event) => void deleteAccount(event)}>
                <p className="form-info">
                  Confirm your current password before any Benchmark.gg data is removed.
                </p>
                <label className="form-field">
                  <span>Current password</span>
                  <input
                    autoComplete="current-password"
                    onChange={(event) => setDeletePassword(event.target.value)}
                    required
                    type="password"
                    value={deletePassword}
                  />
                </label>
                <div className="account-delete-confirm-actions">
                  <button className="button button-purple" type="button" disabled={deletingAccount}
                    onClick={() => setShowDeleteConfirmation(false)}>
                    Cancel
                  </button>
                  <button className="button account-delete-button" type="submit" disabled={deletingAccount}>
                    {deletingAccount ? "Verifying and deleting…" : "Confirm deletion"}
                  </button>
                </div>
              </form>
            ) : (
              <button
                className="button account-delete-button"
                type="button"
                disabled={deletingAccount}
                onClick={beginAccountDeletion}
              >
                Delete account
              </button>
            )}
          </div>
        </section>
      </main>
    </div>
  );
}
