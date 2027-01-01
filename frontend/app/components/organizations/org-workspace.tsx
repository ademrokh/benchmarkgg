"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "../../../lib/api";
import {
  ROLE_LABELS,
  isManagementRole,
  memberLabel,
  type Organization,
  type OrganizationMember,
} from "../../../lib/organizations";
import {
  ErrorBanner,
  LoadingState,
  OrgHeader,
  SuccessBanner,
  UnauthenticatedState,
  useAccountShell,
} from "./org-common";
import OrgCalendar from "./org-calendar";
import OrgRoster from "./org-roster";
import OrgVodList from "./org-vod-list";

type WorkspaceTab = "overview" | "roster" | "calendar" | "vod";

const TABS: Array<{ key: WorkspaceTab; label: string }> = [
  { key: "overview", label: "Overview & settings" },
  { key: "roster", label: "Roster & invitations" },
  { key: "calendar", label: "Calendar & availability" },
  { key: "vod", label: "VOD reviews" },
];

function OrgOverview({
  organization,
  members,
  onRefresh,
}: {
  organization: Organization;
  members: OrganizationMember[];
  onRefresh: () => Promise<void>;
}) {
  const router = useRouter();
  const canEdit = isManagementRole(organization.role);
  const isOwner = organization.role === "owner";
  const [name, setName] = useState(organization.name);
  const [slug, setSlug] = useState(organization.slug);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [deleteConfirmed, setDeleteConfirmed] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [transferTarget, setTransferTarget] = useState("");
  const [transferring, setTransferring] = useState(false);
  const [transferError, setTransferError] = useState("");
  const [transferSuccess, setTransferSuccess] = useState("");

  const activeMembers = members.filter((member) => member.status === "active");
  const transferCandidates = activeMembers.filter(
    (member) => member.id !== organization.membership_id,
  );

  async function saveOrganization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedName = name.trim();
    if (!trimmedName) {
      setError("Organization name is required.");
      return;
    }
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const payload: { name: string; slug?: string } = { name: trimmedName };
      if (slug.trim()) payload.slug = slug.trim().toLowerCase();
      const updated = await apiFetch<Organization>(
        `/organizations/${organization.id}`,
        { method: "PATCH", body: JSON.stringify(payload) },
      );
      setName(updated.name);
      setSlug(updated.slug);
      await onRefresh();
      setSuccess("Organization details were saved.");
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Could not update the organization.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function deleteOrganization() {
    if (!deleteConfirmed) return;
    if (
      !window.confirm(
        `Delete "${organization.name}" and all of its private events, availability, VOD reviews, invitations, and roster links?`,
      )
    ) {
      return;
    }
    setDeleting(true);
    setError("");
    try {
      await apiFetch<void>(`/organizations/${organization.id}?confirm=true`, {
        method: "DELETE",
      });
      router.push("/dashboard/organizations");
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Could not delete the organization.",
      );
      setDeleting(false);
    }
  }

  async function transferOwnership(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!transferTarget) {
      setTransferError("Choose an active member to become the new owner.");
      return;
    }
    const targetMember = members.find((member) => member.id === transferTarget);
    if (
      !window.confirm(
        `Transfer ownership to ${memberLabel(targetMember)}? You will become a manager.`,
      )
    ) {
      return;
    }
    setTransferring(true);
    setTransferError("");
    setTransferSuccess("");
    try {
      await apiFetch<OrganizationMember>(
        `/organizations/${organization.id}/transfer-ownership`,
        {
          method: "POST",
          body: JSON.stringify({ new_owner_membership_id: transferTarget }),
        },
      );
      setTransferTarget("");
      await onRefresh();
      setTransferSuccess("Ownership transferred. You are now a manager.");
    } catch (caughtError) {
      setTransferError(
        caughtError instanceof Error
          ? caughtError.message
          : "Could not transfer ownership.",
      );
    } finally {
      setTransferring(false);
    }
  }

  return (
    <div className="org-stack">
      <section className="dashboard-card org-panel" aria-labelledby="org-details-heading">
        <p className="panel-kicker">ORGANIZATION DETAILS</p>
        <h2 id="org-details-heading">Workspace settings</h2>
        <ErrorBanner message={error} />
        <SuccessBanner message={success} />
        {canEdit ? (
          <form className="org-form" onSubmit={saveOrganization}>
            <div className="org-form-grid-two">
              <label className="form-field">
                <span>Organization name</span>
                <input
                  maxLength={120}
                  onChange={(event) => setName(event.target.value)}
                  required
                  type="text"
                  value={name}
                />
              </label>
              <label className="form-field">
                <span>Slug</span>
                <input
                  maxLength={140}
                  onChange={(event) => setSlug(event.target.value)}
                  pattern="[a-z0-9]+(?:-[a-z0-9]+)*"
                  required
                  type="text"
                  value={slug}
                />
                <small>Lowercase letters, numbers, and single hyphens.</small>
              </label>
            </div>
            <button className="button button-purple org-small-button" disabled={saving} type="submit">
              {saving ? "Saving…" : "Save organization details"}
            </button>
          </form>
        ) : (
          <dl className="profile-details org-detail-list">
            <div>
              <dt>NAME</dt>
              <dd>{organization.name}</dd>
            </div>
            <div>
              <dt>SLUG</dt>
              <dd>{organization.slug}</dd>
            </div>
          </dl>
        )}
        <p className="org-muted org-small-text">
          Your role: <strong>{ROLE_LABELS[organization.role]}</strong>. Only active members of this
          organization can access its roster, events, availability, and VOD reviews.
        </p>
      </section>

      <section className="dashboard-card org-panel" aria-labelledby="org-members-summary">
        <p className="panel-kicker">ACCESS SUMMARY</p>
        <h2 id="org-members-summary">Private by default</h2>
        <div className="org-stat-grid">
          <div>
            <strong>{activeMembers.length}</strong>
            <span>Active members</span>
          </div>
          <div>
            <strong>{activeMembers.filter((member) => member.role === "owner").length}</strong>
            <span>Owners</span>
          </div>
          <div>
            <strong>{activeMembers.filter((member) => member.role === "coach").length}</strong>
            <span>Coaches</span>
          </div>
          <div>
            <strong>{activeMembers.filter((member) => member.role === "player").length}</strong>
            <span>Players</span>
          </div>
        </div>
        <p className="org-muted org-small-text">
          Organization permissions come from your membership role, not your account role. Members
          outside this organization receive 404 responses, and active members without the required
          role receive 403 responses.
        </p>
      </section>

      {isOwner && (
        <section className="dashboard-card org-panel" aria-labelledby="transfer-heading">
          <p className="panel-kicker">OWNERSHIP</p>
          <h2 id="transfer-heading">Transfer ownership</h2>
          <p className="org-muted">
            Transferring ownership makes the selected active member the owner and changes your role
            to manager. The last owner can never be removed or demoted.
          </p>
          <ErrorBanner message={transferError} />
          <SuccessBanner message={transferSuccess} />
          {transferCandidates.length === 0 ? (
            <p className="org-muted">
              Invite another member and have them accept before transferring ownership.
            </p>
          ) : (
            <form className="org-inline-form" onSubmit={transferOwnership}>
              <label className="form-field">
                <span>New owner</span>
                <select
                  onChange={(event) => setTransferTarget(event.target.value)}
                  required
                  value={transferTarget}
                >
                  <option value="">Select an active member</option>
                  {transferCandidates.map((member) => (
                    <option key={member.id} value={member.id}>
                      {memberLabel(member)} ({ROLE_LABELS[member.role]})
                    </option>
                  ))}
                </select>
              </label>
              <button
                className="button button-purple org-small-button"
                disabled={transferring || !transferTarget}
                type="submit"
              >
                {transferring ? "Transferring…" : "Transfer ownership"}
              </button>
            </form>
          )}
        </section>
      )}

      {isOwner && (
        <section className="dashboard-card org-danger-zone" aria-labelledby="delete-org-heading">
          <p className="panel-kicker">DANGER ZONE</p>
          <h2 id="delete-org-heading">Delete organization</h2>
          <p className="org-muted">
            Deleting this organization permanently removes its memberships, invitations, roster game
            account links, events, availability blocks, VOD reviews, and comments. User accounts,
            linked game accounts, and shared match records are preserved.
          </p>
          <label className="org-checkbox-row">
            <input
              checked={deleteConfirmed}
              onChange={(event) => setDeleteConfirmed(event.target.checked)}
              type="checkbox"
            />
            <span>
              I understand this permanently deletes all private organization data for{" "}
              <strong>{organization.name}</strong>.
            </span>
          </label>
          <button
            className="button button-danger"
            disabled={!deleteConfirmed || deleting}
            onClick={() => void deleteOrganization()}
            type="button"
          >
            {deleting ? "Deleting…" : "Delete organization"}
          </button>
        </section>
      )}
    </div>
  );
}

export default function OrgWorkspace({ organizationId }: { organizationId: string }) {
  const { email, profile, error: shellError, loading: shellLoading, logOut } = useAccountShell();
  const [organization, setOrganization] = useState<Organization | null>(null);
  const [members, setMembers] = useState<OrganizationMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<WorkspaceTab>("overview");

  useEffect(() => {
    if (shellLoading || !email) return;
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError("");
      try {
        const [loadedOrganization, loadedMembers] = await Promise.all([
          apiFetch<Organization>(`/organizations/${organizationId}`),
          apiFetch<OrganizationMember[]>(`/organizations/${organizationId}/members`),
        ]);
        if (!cancelled) {
          setOrganization(loadedOrganization);
          setMembers(loadedMembers);
        }
      } catch (caughtError) {
        if (!cancelled) {
          setError(
            caughtError instanceof Error
              ? caughtError.message
              : "Could not load the organization.",
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [email, organizationId, shellLoading]);

  async function refreshWorkspace() {
    try {
      const [loadedOrganization, loadedMembers] = await Promise.all([
        apiFetch<Organization>(`/organizations/${organizationId}`),
        apiFetch<OrganizationMember[]>(`/organizations/${organizationId}/members`),
      ]);
      setOrganization(loadedOrganization);
      setMembers(loadedMembers);
      setError("");
    } catch (caughtError) {
      const message =
        caughtError instanceof Error ? caughtError.message : "Could not refresh the organization.";
      setError(message);
      throw caughtError instanceof Error ? caughtError : new Error(message);
    }
  }

  if (shellLoading) return <LoadingState message="Loading organization…" />;
  if (!email) return <UnauthenticatedState error={shellError} />;

  return (
    <div
      className="dashboard-shell"
      data-theme={profile?.theme ?? "light"}
      data-density={profile?.dashboard_density ?? "comfortable"}
    >
      <OrgHeader
        backHref="/dashboard/organizations"
        backLabel="Organizations"
        links={
          <>
            <Link className="profile-back-link" href="/dashboard">
              Dashboard
            </Link>
            <Link className="profile-back-link" href="/dashboard/profile">
              Profile
            </Link>
          </>
        }
        onLogOut={() => void logOut()}
      />
      <main className="dashboard-page org-page">
        <ErrorBanner message={shellError} />

        {loading ? (
          <p className="dashboard-status">Loading organization workspace…</p>
        ) : !organization ? (
          <section className="dashboard-card org-panel">
            <p className="panel-kicker">ORGANIZATION UNAVAILABLE</p>
            <h1>Could not open this organization</h1>
            <p className="form-error" role="alert">
              {error || "Organization not found."}
            </p>
            <p className="org-muted">
              Organizations are visible only to active members. If you were removed or never joined,
              ask an owner or manager for a new invitation.
            </p>
            <Link className="button button-purple" href="/dashboard/organizations">
              Back to organizations
            </Link>
          </section>
        ) : (
          <>
            <section className="dashboard-card org-page-hero">
              <div>
                <p className="panel-kicker">PRIVATE ORGANIZATION WORKSPACE</p>
                <h1>{organization.name}</h1>
                <p className="org-meta-line">
                  /{organization.slug} · Your role:{" "}
                  <span className={`org-pill org-role-${organization.role}`}>
                    {ROLE_LABELS[organization.role]}
                  </span>
                </p>
              </div>
              <div className="org-hero-note">
                <strong>Members only</strong>
                <span>Roster, calendar, availability, and VOD reviews are scoped to this organization.</span>
              </div>
            </section>

            <ErrorBanner message={error} />

            <nav className="org-tabs" role="tablist" aria-label="Organization workspace">
              {TABS.map((item) => (
                <button
                  aria-selected={tab === item.key}
                  className={tab === item.key ? "active" : ""}
                  key={item.key}
                  onClick={() => setTab(item.key)}
                  role="tab"
                  type="button"
                >
                  {item.label}
                </button>
              ))}
            </nav>

            <div role="tabpanel">
              {tab === "overview" && (
                <OrgOverview
                  members={members}
                  onRefresh={refreshWorkspace}
                  organization={organization}
                />
              )}
              {tab === "roster" && (
                <OrgRoster
                  members={members}
                  onRefresh={refreshWorkspace}
                  organization={organization}
                />
              )}
              {tab === "calendar" && (
                <OrgCalendar members={members} organization={organization} />
              )}
              {tab === "vod" && <OrgVodList members={members} organization={organization} />}
            </div>
          </>
        )}
      </main>
    </div>
  );
}
