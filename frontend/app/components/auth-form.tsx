"use client";

import { FormEvent, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { authClient } from "../../lib/auth/client";
import { savePendingSignupRole, type SelfSelectableRole } from "../../lib/account-profile";
import {
  getAuthErrorMessage,
  isAuthApiError,
  isEmailNotVerifiedError,
} from "../../lib/auth/errors";

type AuthMode = "login" | "register";
type AuthFormProps = { mode: AuthMode; accountDeleted?: boolean; nextPath?: string };

function safeNextPath(value: string | undefined): string | null {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) {
    return null;
  }
  return value;
}

export default function AuthForm({ mode, accountDeleted = false, nextPath }: AuthFormProps) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<SelfSelectableRole>("casual");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [unverifiedEmail, setUnverifiedEmail] = useState("");
  const isRegister = mode === "register";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setUnverifiedEmail("");
    if (isRegister && !displayName.trim()) {
      setError("Enter a display name.");
      setSubmitting(false);
      return;
    }
    setSubmitting(true);

    try {
      const result = isRegister
        ? await authClient.signUp.email({
            email: email.trim(),
            password,
            name: displayName.trim(),
          })
        : await authClient.signIn.email({ email: email.trim(), password });

      if (result.error) {
        if (isEmailNotVerifiedError(result.error)) {
          setUnverifiedEmail(email);
        }
        setError(getAuthErrorMessage(result.error, "We couldn’t complete that request. Please try again."));
        setSubmitting(false);
        return;
      }

      if (isRegister) {
        savePendingSignupRole(email, role);
      }

      if (isRegister && result.data?.user && !result.data.user.emailVerified) {
        router.push(`/verify-email?email=${encodeURIComponent(email.trim())}&sent=1`);
        return;
      }
    } catch (caughtError) {
      if (isEmailNotVerifiedError(caughtError)) {
        setUnverifiedEmail(email);
      }
      setError(
        getAuthErrorMessage(
          caughtError,
          isAuthApiError(caughtError)
            ? "We couldn’t complete that request. Please try again."
            : "Could not reach Neon Auth. Check your authentication configuration and try again.",
        ),
      );
      setSubmitting(false);
      return;
    }

    router.push(safeNextPath(nextPath) ?? "/dashboard");
    router.refresh();
  }

  return (
    <form className="auth-form" onSubmit={handleSubmit}>
      {accountDeleted && (
        <p className="form-success" role="status">
          Your Benchmark.gg profile and sign-in account have been deleted.
        </p>
      )}
      {isRegister && (
        <>
          <label className="form-field">
            <span>Display name</span>
            <input
              autoComplete="nickname"
              maxLength={80}
              name="name"
              onChange={(event) => setDisplayName(event.target.value)}
              placeholder="How should we call you?"
              required
              type="text"
              value={displayName}
            />
          </label>
          <label className="form-field">
            <span>Account role</span>
            <select
              name="role"
              onChange={(event) => {
                if (event.target.value === "casual" || event.target.value === "pro") {
                  setRole(event.target.value);
                }
              }}
              value={role}
            >
              <option value="casual">Player</option>
              <option value="pro">Pro</option>
            </select>
            <small>Coach and organization roles require approval and aren’t available at signup.</small>
          </label>
        </>
      )}
      <label className="form-field">
        <span>Email address</span>
        <input
          autoComplete="email"
          name="email"
          onChange={(event) => setEmail(event.target.value)}
          placeholder="you@example.com"
          required
          type="email"
          value={email}
        />
      </label>
      <label className="form-field">
        <span>Password</span>
        <input
          autoComplete={isRegister ? "new-password" : "current-password"}
          minLength={isRegister ? 12 : undefined}
          name="password"
          onChange={(event) => setPassword(event.target.value)}
          placeholder={isRegister ? "At least 12 characters" : "Enter your password"}
          required
          type="password"
          value={password}
        />
        {isRegister && <small>Use at least 12 characters.</small>}
      </label>
      {error && (
        <p className="form-error" role="alert">
          {error}
          {unverifiedEmail && (
            <>
              {" "}
              <Link className="text-link" href={`/verify-email?email=${encodeURIComponent(unverifiedEmail)}`}>
                Enter your verification code
              </Link>
            </>
          )}
        </p>
      )}
      <button className="button button-purple form-submit" disabled={submitting} type="submit">
        {submitting ? "Please wait…" : isRegister ? "Create account" : "Log in"}
        {!submitting && <span aria-hidden="true">→</span>}
      </button>
      <p className="form-privacy">
        Your account stays yours. We’ll never ask you to share your game password.
      </p>
    </form>
  );
}
