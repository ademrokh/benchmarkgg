"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { authClient } from "../../lib/auth/client";

type AuthMode = "login" | "register";
type AuthFormProps = { mode: AuthMode };

function getErrorMessage(error: { message?: string } | null, fallback: string) {
  return error?.message ?? fallback;
}

export default function AuthForm({ mode }: AuthFormProps) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const isRegister = mode === "register";

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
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
        setError(getErrorMessage(result.error, "We couldn’t complete that request. Please try again."));
        setSubmitting(false);
        return;
      }

      if (isRegister && result.data?.user && !result.data.user.emailVerified) {
        setError("Account created. Check your email for the verification code or link.");
        setSubmitting(false);
        return;
      }
    } catch {
      setError("Could not reach Neon Auth. Check your authentication configuration and try again.");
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
      {error && <p className="form-error" role="alert">{error}</p>}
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
