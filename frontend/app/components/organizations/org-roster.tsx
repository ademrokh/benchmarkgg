"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiFetch } from "../../../lib/api";
import {
  GAME_LABELS,
  ROLE_LABELS,
  formatDate,
  isManagementRole,
  memberLabel,
  type GameKey,
  type InvitableRole,
  type Organization,
  type OrganizationInvitation,
  type OrganizationMember,
  type OrganizationRole,
  type OwnGameAccount,
} from "../../../lib/organizations";
import { CopyButton, ErrorBanner, SuccessBanner } from "./org-common";

export default function OrgRoster({
  organization,
  members,
  onRefresh,
}: {
  organization: Organization;
  members: OrganizationMember[];
  onRefresh: () => Promise<void>;
}) {
  const currentRole = organization.role;
  const canManage = isManagementRole(currentRole);
  const [query, setQuery] = useState("");
  const [roleFilter, setRoleFilter] = useState<"all" | OrganizationRole>("all");
  const [statusFilter, setStatusFilter] = useState<"all" | "active" | "removed">("active");
  const [gameFilter, setGameFilter] = useState<"all" | GameKey>("all");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [busyMemberId, setBusyMemberId] = useState<string | null>(null);

  const [showAccounts, setShowAccounts] = useState(false);
  const [ownAccounts, setOwnAccounts] = useState<OwnGameAccount[]>([]);
  const [selectedAccountIds, setSelectedAccountIds] = useState<string[]>([]);
  const [accountsLoading, setAccountsLoading] = useState(false);
  const [accountsError, setAccountsError] = useState("");

  const [invitations, setInvitations] = useState<OrganizationInvitation[]>([]);
  const [invitationsLoading, setInvitationsLoading] = useState(false);
  const [inviteLinks, setInviteLinks] = useState<Record<string, string>>({});
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<InvitableRole>("player");
  const [inviteBusy, setInviteBusy] = useState(false);
  const [inviteError, setInviteError] = useState("");
  const [inviteSuccess, setInviteSuccess] = useState("");

  const myMembership = members.find((member) => member.id === organization.membership_id) ?? null;

  async function loadInvitations() {
    if (!canManage) return;
    setInvitationsLoading(true);
    try {
      const result = await apiFetch<OrganizationInvitation[]>(
        `/organizations/${organization.id}/invitations`,
      );
      setInvitations(result);
    } catch (caughtError) {
      setInviteError(
        caughtError instanceof Error ? caughtError.message : "Could not load invitations.",
      );
    } finally {
      setInvitationsLoading(false);
    }
  }

  useEffect(() => {
    if (!canManage) return;
    let cancelled = false;
    async function load() {
      setInvitationsLoading(true);
      try {
        const result = await apiFetch<OrganizationInvitation[]>(
          `/organizations/${organization.id}/invitations`,
        );
        if (!cancelled) setInvitations(result);
      } catch (caughtError) {
        if (!cancelled) {
          setInviteError(
            caughtError instanceof Error ? caughtError.message : "Could not load invitations.",
          );
        }
      } finally {
        if (!cancelled) setInvitationsLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [canManage, organization.id]);

  const filteredMembers = members.filter((member) => {
    if (roleFilter !== "all" && member.role !== roleFilter) return false;
    if (statusFilter !== "all" && member.status !== statusFilter) return false;
    if (gameFilter !== "all" && !member.game_accounts.some((account) => account.game === gameFilter)) {
      return false;
    }
    const needle = query.trim().toLowerCase();
    if (needle) {
      const haystack = `${member.display_name ?? ""} ${member.email}`.toLowerCase();
      if (!haystack.includes(needle)) return false;
    }
    return true;
  });

  function canModifyMember(member: OrganizationMember): boolean {
    if (!canManage) return false;
    if (currentRole === "manager" && member.role === "owner") return false;
    return true;
  }

  async function updateMember(
    member: OrganizationMember,
    payload: { role?: OrganizationRole; status?: "active" | "removed" },
  ) {
    setBusyMemberId(member.id);
    setError("");
    setSuccess("");
    try {
      await apiFetch<OrganizationMember>(
        `/organizations/${organization.id}/members/${member.id}`,
        { method: "PATCH", body: JSON.stringify(payload) },
      );
      await onRefresh();
      setSuccess(`Updated ${memberLabel(member)}.`);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error ? caughtError.message : "Could not update the member.",
      );
    } finally {
      setBusyMemberId(null);
    }
  }

  async function removeMember(member: OrganizationMember) {
    if (!window.confirm(`Remove ${memberLabel(member)} from the organization roster?`)) return;
    setBusyMemberId(member.id);
    setError("");
    setSuccess("");
    try {
      await apiFetch<void>(`/organizations/${organization.id}/members/${member.id}`, {
        method: "DELETE",
      });
      await onRefresh();
      setSuccess(`Removed ${memberLabel(member)} from the roster.`);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error ? caughtError.message : "Could not remove the member.",
      );
    } finally {
      setBusyMemberId(null);
    }
  }

  async function openAccountManager() {
    if (!myMembership) return;
    setShowAccounts(true);
    setAccountsLoading(true);
    setAccountsError("");
    try {
      const accounts = await apiFetch<OwnGameAccount[]>("/accounts");
      setOwnAccounts(accounts);
      setSelectedAccountIds(myMembership.game_accounts.map((account) => account.id));
    } catch (caughtError) {
      setAccountsError(
        caughtError instanceof Error ? caughtError.message : "Could not load your linked accounts.",
      );
    } finally {
      setAccountsLoading(false);
    }
  }

  async function saveOwnAccounts(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!myMembership) return;
    setAccountsLoading(true);
    setAccountsError("");
    setSuccess("");
    try {
      await apiFetch<OrganizationMember>(
        `/organizations/${organization.id}/members/${myMembership.id}/game-accounts`,
        {
          method: "PUT",
          body: JSON.stringify({ game_account_ids: selectedAccountIds }),
        },
      );
      await onRefresh();
      setShowAccounts(false);
      setSuccess("Your roster game accounts were updated.");
    } catch (caughtError) {
      setAccountsError(
        caughtError instanceof Error
          ? caughtError.message
          : "Could not update your roster game accounts.",
      );
    } finally {
      setAccountsLoading(false);
    }
  }

  async function createInvitation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setInviteBusy(true);
    setInviteError("");
    setInviteSuccess("");
    try {
      const created = await apiFetch<OrganizationInvitation>(
        `/organizations/${organization.id}/invitations`,
        {
          method: "POST",
          body: JSON.stringify({ email: inviteEmail.trim(), role: inviteRole }),
        },
      );
      if (created.accept_url) {
        setInviteLinks((current) => ({ ...current, [created.id]: created.accept_url as string }));
      }
      setInviteEmail("");
      setInviteSuccess(
        "Invitation created. No email was sent — copy the one-time link below and share it with the invitee.",
      );
      await loadInvitations();
    } catch (caughtError) {
      setInviteError(
        caughtError instanceof Error ? caughtError.message : "Could not create the invitation.",
      );
    } finally {
      setInviteBusy(false);
    }
  }

  async function revokeInvitation(invitation: OrganizationInvitation) {
    setInviteBusy(true);
    setInviteError("");
    setInviteSuccess("");
    try {
      await apiFetch<void>(
        `/organizations/${organization.id}/invitations/${invitation.id}`,
        { method: "DELETE" },
      );
      setInviteLinks((current) => {
        const next = { ...current };
        delete next[invitation.id];
        return next;
      });
      await loadInvitations();
      setInviteSuccess(`Revoked the invitation for ${invitation.email}.`);
    } catch (caughtError) {
      setInviteError(
        caughtError instanceof Error ? caughtError.message : "Could not revoke the invitation.",
      );
    } finally {
      setInviteBusy(false);
    }
  }

  async function resendInvitation(invitation: OrganizationInvitation) {
    setInviteBusy(true);
    setInviteError("");
    setInviteSuccess("");
    try {
      const replacement = await apiFetch<OrganizationInvitation>(
        `/organizations/${organization.id}/invitations/${invitation.id}/resend`,
        { method: "POST" },
      );
      if (replacement.accept_url) {
        setInviteLinks((current) => {
          const next = { ...current };
          delete next[invitation.id];
          next[replacement.id] = replacement.accept_url as string;
          return next;
        });
      }
      await loadInvitations();
      setInviteSuccess(
        "A new invitation link was created and the previous link was revoked. No email was sent — share the new one-time link.",
      );
    } catch (caughtError) {
      setInviteError(
        caughtError instanceof Error ? caughtError.message : "Could not resend the invitation.",
      );
    } finally {
      setInviteBusy(false);
    }
  }

  return (
    <div className="org-stack">
      <section className="dashboard-card org-panel" aria-labelledby="roster-heading">
        <div className="org-panel-heading">
          <div>
            <p className="panel-kicker">ROSTER</p>
            <h2 id="roster-heading">Members &amp; linked accounts</h2>
            <p className="org-muted">
              {currentRole === "owner" || currentRole === "manager"
                ? "Owners and managers can update roles, remove members, and manage invitations."
                : "Your organization role is shown on each member. Contact an owner or manager for roster changes."}
            </p>
          </div>
        </div>

        <ErrorBanner message={error} />
        <SuccessBanner message={success} />

        <div className="org-filter-grid">
          <label className="form-field">
            <span>Search members</span>
            <input
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Name or email"
              type="search"
              value={query}
            />
          </label>
          <label className="form-field">
            <span>Role</span>
            <select
              onChange={(event) => setRoleFilter(event.target.value as "all" | OrganizationRole)}
              value={roleFilter}
            >
              <option value="all">All roles</option>
              <option value="owner">Owner</option>
              <option value="manager">Manager</option>
              <option value="coach">Coach</option>
              <option value="player">Player</option>
            </select>
          </label>
          <label className="form-field">
            <span>Membership status</span>
            <select
              onChange={(event) =>
                setStatusFilter(event.target.value as "all" | "active" | "removed")
              }
              value={statusFilter}
            >
              <option value="active">Active</option>
              <option value="removed">Removed</option>
              <option value="all">All statuses</option>
            </select>
          </label>
          <label className="form-field">
            <span>Linked game</span>
            <select
              onChange={(event) => setGameFilter(event.target.value as "all" | GameKey)}
              value={gameFilter}
            >
              <option value="all">All games</option>
              <option value="valorant">Valorant</option>
              <option value="league">League of Legends</option>
            </select>
          </label>
        </div>

        {filteredMembers.length === 0 ? (
          <p className="org-muted">No roster members match these filters.</p>
        ) : (
          <ul className="org-member-list">
            {filteredMembers.map((member) => {
              const editable = canModifyMember(member);
              const isSelf = member.id === organization.membership_id;
              const visibleAccounts =
                gameFilter === "all"
                  ? member.game_accounts
                  : member.game_accounts.filter((account) => account.game === gameFilter);
              return (
                <li className="org-member-card" key={member.id}>
                  <div className="org-member-main">
                    <div>
                      <strong>{memberLabel(member)}</strong>
                      <span className="org-member-email">{member.email}</span>
                      {isSelf && <span className="org-pill org-pill-soft">You</span>}
                    </div>
                    <div className="org-badges">
                      <span className={`org-pill org-role-${member.role}`}>
                        {ROLE_LABELS[member.role]}
                      </span>
                      <span
                        className={`org-pill ${
                          member.status === "active" ? "org-pill-good" : "org-pill-muted"
                        }`}
                      >
                        {member.status === "active" ? "Active" : "Removed"}
                      </span>
                    </div>
                  </div>
                  <p className="org-meta-line">
                    Joined {formatDate(member.joined_at)}
                  </p>
                  {visibleAccounts.length > 0 ? (
                    <ul className="org-account-list">
                      {visibleAccounts.map((account) => (
                        <li key={account.id}>
                          <span className="org-pill org-pill-soft">
                            {GAME_LABELS[account.game]}
                          </span>
                          <span>
                            {account.game_name}#{account.tag_line}
                          </span>
                          <small>
                            {account.region.toUpperCase()} · {account.platform}
                            {account.verified ? " · Verified" : ""}
                          </small>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="org-muted org-small-text">No linked game accounts shown.</p>
                  )}

                  {editable && (
                    <div className="org-member-controls">
                      <label className="form-field org-inline-field">
                        <span>Role</span>
                        <select
                          disabled={busyMemberId === member.id}
                          onChange={(event) =>
                            void updateMember(member, {
                              role: event.target.value as OrganizationRole,
                            })
                          }
                          value={member.role}
                        >
                          {currentRole === "owner" && <option value="owner">Owner</option>}
                          <option value="manager">Manager</option>
                          <option value="coach">Coach</option>
                          <option value="player">Player</option>
                        </select>
                      </label>
                      {member.status === "active" ? (
                        <button
                          className="button button-danger org-small-button"
                          disabled={busyMemberId === member.id}
                          onClick={() => void removeMember(member)}
                          type="button"
                        >
                          Remove member
                        </button>
                      ) : (
                        <button
                          className="button button-outline org-small-button"
                          disabled={busyMemberId === member.id}
                          onClick={() => void updateMember(member, { status: "active" })}
                          type="button"
                        >
                          Reactivate
                        </button>
                      )}
                    </div>
                  )}
                  {editable && member.role === "owner" && (
                    <p className="org-muted org-small-text">
                      Transfer ownership separately before removing or demoting the last owner.
                    </p>
                  )}
                </li>
              );
            })}
          </ul>
        )}

        {myMembership && currentRole !== "coach" && (
          <div className="org-subsection">
            <h3>Your roster game accounts</h3>
            <p className="org-muted org-small-text">
              Link accounts that belong to you so teammates can see your roster identities.
            </p>
            {!showAccounts ? (
              <button
                className="button button-outline org-small-button"
                onClick={() => void openAccountManager()}
                type="button"
              >
                Manage my linked accounts
              </button>
            ) : (
              <form className="org-form" onSubmit={saveOwnAccounts}>
                {accountsLoading ? (
                  <p className="org-muted">Loading your linked accounts…</p>
                ) : ownAccounts.length === 0 ? (
                  <p className="form-info">
                    You have no linked game accounts yet. Add one from your dashboard first.
                  </p>
                ) : (
                  <div className="org-checkbox-list">
                    {ownAccounts.map((account) => (
                      <label className="org-checkbox-row" key={account.id}>
                        <input
                          checked={selectedAccountIds.includes(account.id)}
                          onChange={(event) => {
                            setSelectedAccountIds((current) =>
                              event.target.checked
                                ? [...current, account.id]
                                : current.filter((id) => id !== account.id),
                            );
                          }}
                          type="checkbox"
                        />
                        <span>
                          <strong>{GAME_LABELS[account.game]}</strong>{" "}
                          {account.game_name}#{account.tag_line}{" "}
                          <small>
                            {account.region.toUpperCase()} · {account.platform}
                          </small>
                        </span>
                      </label>
                    ))}
                  </div>
                )}
                <ErrorBanner message={accountsError} />
                <div className="org-actions">
                  <button
                    className="button button-purple org-small-button"
                    disabled={accountsLoading}
                    type="submit"
                  >
                    Save linked accounts
                  </button>
                  <button
                    className="button button-outline org-small-button"
                    onClick={() => setShowAccounts(false)}
                    type="button"
                  >
                    Cancel
                  </button>
                </div>
              </form>
            )}
          </div>
        )}
      </section>

      {canManage && (
        <section className="dashboard-card org-panel" aria-labelledby="invitations-heading">
          <p className="panel-kicker">INVITATIONS</p>
          <h2 id="invitations-heading">Invite members</h2>
          <p className="org-muted">
            Invitations expire after 7 days and can be accepted only by a signed-in user whose email
            matches the invitation. This app does not send email — copy the one-time link and share
            it directly.
          </p>

          <ErrorBanner message={inviteError} />
          <SuccessBanner message={inviteSuccess} />

          <form className="org-inline-form" onSubmit={createInvitation}>
            <label className="form-field">
              <span>Invitee email</span>
              <input
                onChange={(event) => setInviteEmail(event.target.value)}
                placeholder="player@example.com"
                required
                type="email"
                value={inviteEmail}
              />
            </label>
            <label className="form-field">
              <span>Role</span>
              <select
                onChange={(event) => setInviteRole(event.target.value as InvitableRole)}
                value={inviteRole}
              >
                <option value="player">Player</option>
                <option value="coach">Coach</option>
                <option value="manager">Manager</option>
              </select>
            </label>
            <button className="button button-purple" disabled={inviteBusy} type="submit">
              {inviteBusy ? "Working…" : "Create invitation"}
            </button>
          </form>

          <div className="org-subsection">
            <h3>Outstanding invitations</h3>
            {invitationsLoading ? (
              <p className="org-muted">Loading invitations…</p>
            ) : invitations.length === 0 ? (
              <p className="org-muted">No outstanding invitations.</p>
            ) : (
              <ul className="org-invitation-list">
                {invitations.map((invitation) => {
                  const link = inviteLinks[invitation.id];
                  return (
                    <li className="org-invitation-card" key={invitation.id}>
                      <div className="org-member-main">
                        <div>
                          <strong>{invitation.email}</strong>
                          <span className="org-member-email">
                            Expires {formatDate(invitation.expires_at)}
                          </span>
                        </div>
                        <div className="org-badges">
                          <span className="org-pill org-pill-soft">
                            {ROLE_LABELS[invitation.role]}
                          </span>
                          <span
                            className={`org-pill ${
                              invitation.status === "pending"
                                ? "org-pill-good"
                                : "org-pill-muted"
                            }`}
                          >
                            {invitation.status}
                          </span>
                        </div>
                      </div>
                      {link && (
                        <div className="org-invite-link">
                          <code>{link}</code>
                          <CopyButton value={link} />
                        </div>
                      )}
                      <div className="org-actions">
                        <button
                          className="button button-outline org-small-button"
                          disabled={inviteBusy || invitation.status === "revoked"}
                          onClick={() => void resendInvitation(invitation)}
                          type="button"
                        >
                          {link ? "Resend (new link)" : "Generate link / resend"}
                        </button>
                        <button
                          className="button button-danger org-small-button"
                          disabled={inviteBusy || invitation.status === "revoked"}
                          onClick={() => void revokeInvitation(invitation)}
                          type="button"
                        >
                          Revoke
                        </button>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </section>
      )}
    </div>
  );
}
