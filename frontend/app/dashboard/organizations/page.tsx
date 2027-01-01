"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "../../../lib/api";
import {
  ROLE_LABELS,
  type Organization,
} from "../../../lib/organizations";
import {
  ErrorBanner,
  LoadingState,
  OrgHeader,
  UnauthenticatedState,
  useAccountShell,
} from "../../components/organizations/org-common";

export default function OrganizationsPage() {
  const router = useRouter();
  const { email, profile, error: shellError, loading: shellLoading, logOut } = useAccountShell();
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [creating, setCreating] = useState(false);

  useEffect(() => {
    if (shellLoading || !email) return;
    let cancelled = false;

    async function loadOrganizations() {
      try {
        const result = await apiFetch<Organization[]>("/organizations");
        if (!cancelled) setOrganizations(result);
      } catch (caughtError) {
        if (!cancelled) {
          setError(
            caughtError instanceof Error
              ? caughtError.message
              : "Could not load your organizations.",
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void loadOrganizations();
    return () => {
      cancelled = true;
    };
  }, [email, shellLoading]);

  async function createOrganization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedName = name.trim();
    if (!trimmedName) {
      setError("Enter an organization name.");
      return;
    }
    setCreating(true);
    setError("");
    try {
      const payload: { name: string; slug?: string } = { name: trimmedName };
      if (slug.trim()) payload.slug = slug.trim().toLowerCase();
      const created = await apiFetch<Organization>("/organizations", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      router.push(`/dashboard/organizations/${created.id}`);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Could not create the organization.",
      );
    } finally {
      setCreating(false);
    }
  }

  if (shellLoading) return <LoadingState message="Loading organizations…" />;
  if (!email) return <UnauthenticatedState error={shellError} />;

  return (
    <div
      className="dashboard-shell"
      data-theme={profile?.theme ?? "light"}
      data-density={profile?.dashboard_density ?? "comfortable"}
    >
      <OrgHeader
        backHref="/dashboard"
        backLabel="Dashboard"
        links={
          <Link className="profile-back-link" href="/dashboard/profile">
            Profile
          </Link>
        }
        onLogOut={() => void logOut()}
      />
      <main className="dashboard-page org-page">
        <section className="dashboard-card org-page-hero">
          <div>
            <p className="panel-kicker">PRIVATE TEAM WORKSPACE</p>
            <h1>Organizations</h1>
            <p className="dashboard-intro">
              Create a private workspace for your team, invite members, and manage roster access.
              Organizations are visible only to active members.
            </p>
          </div>
        </section>

        <ErrorBanner message={shellError || error} />

        <div className="org-grid-two">
          <section className="dashboard-card org-panel" aria-labelledby="org-create-heading">
            <p className="panel-kicker">NEW ORGANIZATION</p>
            <h2 id="org-create-heading">Create an organization</h2>
            <form className="org-form" onSubmit={createOrganization}>
              <label className="form-field">
                <span>Organization name</span>
                <input
                  maxLength={120}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="e.g. Northside Esports"
                  required
                  type="text"
                  value={name}
                />
              </label>
              <label className="form-field">
                <span>Slug (optional)</span>
                <input
                  maxLength={140}
                  onChange={(event) => setSlug(event.target.value)}
                  pattern="[a-z0-9]+(?:-[a-z0-9]+)*"
                  placeholder="northside-esports"
                  type="text"
                  value={slug}
                />
                <small>Lowercase letters, numbers, and single hyphens. Generated from the name if left blank.</small>
              </label>
              <button className="button button-purple" disabled={creating} type="submit">
                {creating ? "Creating…" : "Create organization"}
              </button>
            </form>
          </section>

          <section className="dashboard-card org-panel" aria-labelledby="org-list-heading">
            <p className="panel-kicker">YOUR MEMBERSHIPS</p>
            <h2 id="org-list-heading">Active organizations</h2>
            {loading ? (
              <p className="org-muted">Loading your organizations…</p>
            ) : organizations.length === 0 ? (
              <p className="org-muted">
                You are not an active member of any organization yet. Create one to get started, or
                open an invitation link you received from an owner or manager.
              </p>
            ) : (
              <ul className="org-card-list">
                {organizations.map((organization) => (
                  <li key={organization.id}>
                    <Link
                      className="org-list-card"
                      href={`/dashboard/organizations/${organization.id}`}
                    >
                      <span>
                        <strong>{organization.name}</strong>
                        <small>/{organization.slug}</small>
                      </span>
                      <span className="org-pill">{ROLE_LABELS[organization.role]}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}
