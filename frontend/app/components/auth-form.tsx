"use client";

import { FormEvent, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { authClient } from "../../lib/auth/client";
import {
  getAuthErrorMessage,
  isAuthApiError,
  isEmailNotVerifiedError,
} from "../../lib/auth/errors";

type AuthMode = "login" | "register";
type AuthFormProps = { mode: AuthMode };

export default function AuthForm({ mode }: AuthFormProps) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [unverifiedEmail, setUnverifiedEmail] = useState("");
  const isRegister = mode === "register";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setUnverifiedEmail("");
    setSubmitting(true);

    try {
      const result = isRegister
        ? await authClient.signUp.email({
            email,
            password,
            name: email.split("@")[0] || email,
          })
        : await authClient.signIn.email({ email, password });

      if (result.error) {
        if (isEmailNotVerifiedError(result.error)) {
          setUnverifiedEmail(email);
        }
        setError(getAuthErrorMessage(result.error, "We couldn’t complete that request. Please try again."));
        setSubmitting(false);
        return;
      }

      if (isRegister && result.data?.user && !result.data.user.emailVerified) {
        router.push(`/verify-email?email=${encodeURIComponent(email)}&sent=1`);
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

    router.push("/dashboard");
    router.refresh();
  }

  return (
    <form className="auth-form" onSubmit={handleSubmit}>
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
