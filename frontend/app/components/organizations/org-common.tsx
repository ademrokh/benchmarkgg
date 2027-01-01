"use client";

import Link from "next/link";
import { ReactNode, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { authClient } from "../../../lib/auth/client";
import { apiFetch, clearBearerToken } from "../../../lib/api";
import type { AccountProfile } from "../../../lib/account-profile";
import BrandMark from "../brand-mark";

export function useAccountShell() {
  const router = useRouter();
  const [email, setEmail] = useState<string | null>(null);
  const [profile, setProfile] = useState<AccountProfile | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      try {
        const result = await authClient.getSession();
        if (cancelled) return;
        if (result.error || !result.data?.session) {
          router.replace("/login");
          return;
        }
        const sessionEmail = result.data.user.email;
        let loadedProfile: AccountProfile | null = null;
        try {
          loadedProfile = await apiFetch<AccountProfile>("/auth/me");
        } catch (caughtError) {
          if (!cancelled) {
            setError(
              caughtError instanceof Error
                ? caughtError.message
                : "Could not load your account profile.",
            );
          }
        }
        if (!cancelled) {
          setEmail(sessionEmail);
          setProfile(loadedProfile);
        }
      } catch (caughtError) {
        if (!cancelled) {
          setError(
            caughtError instanceof Error
              ? caughtError.message
              : "Could not verify your session.",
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
  }, [router]);

  async function logOut() {
    try {
      await authClient.signOut();
    } finally {
      clearBearerToken();
      router.replace("/login");
    }
  }

  return { email, profile, error, loading, logOut };
}

export function OrgHeader({
  backHref = "/dashboard",
  backLabel = "Dashboard",
  links,
  onLogOut,
}: {
  backHref?: string;
  backLabel?: string;
  links?: ReactNode;
  onLogOut?: () => void;
}) {
  return (
    <header className="site-header dashboard-header app-header">
      <div className="app-header-inner">
        <Link className="wordmark" href="/">
          <BrandMark />
          benchmark<span className="wordmark-dot">.gg</span>
        </Link>
        <div className="org-header-links">
          {links}
          <Link className="profile-back-link" href={backHref}>
            <span aria-hidden="true">←</span> {backLabel}
          </Link>
          {onLogOut && (
            <button className="text-button org-logout-button" onClick={onLogOut} type="button">
              Log out
            </button>
          )}
        </div>
      </div>
    </header>
  );
}

export function LoadingState({ message }: { message: string }) {
  return (
    <main className="dashboard-page">
      <p className="dashboard-status">{message}</p>
    </main>
  );
}

export function UnauthenticatedState({ error }: { error?: string }) {
  return (
    <main className="dashboard-page">
      {error && (
        <p className="form-error" role="alert">
          {error}
        </p>
      )}
      <p>
        <Link className="text-link" href="/login">
          Return to log in
        </Link>
      </p>
    </main>
  );
}

export function ErrorBanner({ message }: { message: string }) {
  if (!message) return null;
  return (
    <p className="form-error org-error-banner" role="alert">
      {message}
    </p>
  );
}

export function SuccessBanner({ message }: { message: string }) {
  if (!message) return null;
  return (
    <p className="form-success org-success-banner" role="status">
      {message}
    </p>
  );
}

export function CopyButton({ value, label = "Copy link" }: { value: string; label?: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(value);
      } else {
        const input = document.createElement("textarea");
        input.value = value;
        input.style.position = "fixed";
        input.style.opacity = "0";
        document.body.appendChild(input);
        input.select();
        document.execCommand("copy");
        document.body.removeChild(input);
      }
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  return (
    <button className="button button-outline org-small-button" onClick={() => void copy()} type="button">
      {copied ? "Copied" : label}
    </button>
  );
}
