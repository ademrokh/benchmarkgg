"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { ApiError, apiFetch } from "../../lib/api";
import { authClient } from "../../lib/auth/client";
import {
  ROLE_LABELS,
  type InvitationAcceptResponse,
  type Organization,
} from "../../lib/organizations";
import BrandMark from "./brand-mark";

type AcceptState = "loading-session" | "signed-out" | "ready" | "accepting" | "accepted";

export default function InvitationAccept({ token }: { token: string }) {
  const [state, setState] = useState<AcceptState>("loading-session");
  const [signedInEmail, setSignedInEmail] = useState("");
  const [error, setError] = useState("");
  const [accepted, setAccepted] = useState<InvitationAcceptResponse | null>(null);
  const [organization, setOrganization] = useState<Organization | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function checkSession() {
      try {
        const result = await authClient.getSession();
        if (cancelled) return;
        if (result.error || !result.data?.session) {
          setState("signed-out");
          return;
        }
        setSignedInEmail(result.data.user.email);
        setState("ready");
      } catch {
        if (!cancelled) setState("signed-out");
      }
    }

    void checkSession();
    return () => {
      cancelled = true;
    };
  }, []);

  async function acceptInvitation() {
    if (!token) {
      setError("This invitation link is missing its token.");
      return;
    }
    setState("accepting");
    setError("");
    try {
      const result = await apiFetch<InvitationAcceptResponse>(
        `/organization-invitations/${encodeURIComponent(token)}/accept`,
        { method: "POST" },
      );
      setAccepted(result);
      setState("accepted");
      try {
        const loadedOrganization = await apiFetch<Organization>(
          `/organizations/${result.organization_id}`,
        );
        setOrganization(loadedOrganization);
      } catch {
        setOrganization(null);
      }
    } catch (caughtError) {
      if (caughtError instanceof ApiError) {
        if (caughtError.status === 403) {
          setError(
            `${caughtError.message} Sign in with the invited email address and try again.`,
          );
        } else if (caughtError.status === 410) {
          setError(`${caughtError.message} Ask an organization owner or manager for a new invitation.`);
        } else if (caughtError.status === 404) {
          setError("This invitation link is invalid or no longer exists.");
        } else {
          setError(caughtError.message);
        }
      } else {
        setError(
          caughtError instanceof Error
            ? caughtError.message
            : "Could not accept the invitation. Check your connection and try again.",
        );
      }
      setState("ready");
    }
  }

  const returnPath = token
    ? `/invitations/accept?token=${encodeURIComponent(token)}`
    : "/invitations/accept";
  const signInHref = `/login?next=${encodeURIComponent(returnPath)}`;
  const registerHref = `/register?next=${encodeURIComponent(returnPath)}`;

  return (
    <main className="auth-page org-accept-page">
      <header className="auth-header">
        <Link className="wordmark" href="/" aria-label="Benchmark home">
          <BrandMark />
          benchmark<span className="wordmark-dot">.gg</span>
        </Link>
        <Link className="auth-back-link" href="/">
          Back to home <span aria-hidden="true">↗</span>
        </Link>
      </header>

      <section className="dashboard-card org-accept-card" aria-labelledby="invitation-heading">
        <p className="panel-kicker">ORGANIZATION INVITATION</p>
        <h1 id="invitation-heading">Accept your team invitation</h1>

        {!token && (
          <p className="form-error" role="alert">
            This invitation link is missing its token. Open the complete invitation URL from the
            organization owner or manager.
          </p>
        )}

        {token && state === "loading-session" && (
          <p className="org-muted">Checking your session…</p>
        )}

        {token && state === "signed-out" && (
          <div className="org-stack">
            <p className="form-info">
              Sign in with the email address that received the invitation, then return to this page
              to accept it.
            </p>
            <div className="org-actions">
              <Link className="button button-purple" href={signInHref}>
                Log in to accept
              </Link>
              <Link className="button button-outline" href={registerHref}>
                Create an account
              </Link>
            </div>
          </div>
        )}

        {token && (state === "ready" || state === "accepting") && (
          <div className="org-stack">
            <p className="dashboard-intro">
              You are signed in as <strong>{signedInEmail}</strong>. Accepting adds you to the
              organization with the role chosen by the inviter. The invitation email must match your
              signed-in email.
            </p>
            {error && (
              <p className="form-error" role="alert">
                {error}
              </p>
            )}
            <div className="org-actions">
              <button
                className="button button-purple"
                disabled={state === "accepting"}
                onClick={() => void acceptInvitation()}
                type="button"
              >
                {state === "accepting" ? "Accepting…" : "Accept invitation"}
              </button>
              <Link className="button button-outline" href="/dashboard">
                Go to dashboard
              </Link>
            </div>
          </div>
        )}

        {state === "accepted" && accepted && (
          <div className="org-stack">
            <p className="form-success" role="status">
              {accepted.already_accepted
                ? "You already belong to this organization."
                : "Invitation accepted. You are now an active member."}
            </p>
            <dl className="profile-details">
              <div>
                <dt>ORGANIZATION</dt>
                <dd>{organization?.name ?? accepted.organization_id}</dd>
              </div>
              <div>
                <dt>YOUR ROLE</dt>
                <dd>{ROLE_LABELS[accepted.membership.role]}</dd>
              </div>
              <div>
                <dt>MEMBER</dt>
                <dd>{accepted.membership.display_name || accepted.membership.email}</dd>
              </div>
            </dl>
            <div className="org-actions">
              <Link
                className="button button-purple"
                href={`/dashboard/organizations/${accepted.organization_id}`}
              >
                Open organization
              </Link>
              <Link className="button button-outline" href="/dashboard">
                Go to dashboard
              </Link>
            </div>
          </div>
        )}
      </section>
    </main>
  );
}
