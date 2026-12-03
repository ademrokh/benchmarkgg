"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

type AuthMode = "login" | "register";
type AuthFormProps = { mode: AuthMode };

type ApiError = { detail?: string | Array<{ msg?: string }> };

const apiBaseUrl = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

function getErrorMessage(payload: ApiError | null, fallback: string) {
  const detail = payload?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((item) => item.msg).filter(Boolean).join(" ");
  return fallback;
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

    let response: Response;
    try {
      response = await fetch(`${apiBaseUrl}/auth/${isRegister ? "register" : "login"}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ email, password }),
      });
    } catch {
      setError("Could not reach the local API. Start the FastAPI service and try again.");
      setSubmitting(false);
      return;
    }

    let payload: ApiError | null = null;
    try {
      payload = (await response.json()) as ApiError;
    } catch {
      setError("The API returned an unreadable response. Please try again.");
      setSubmitting(false);
      return;
    }

    if (!response.ok) {
      setError(getErrorMessage(payload, "We couldn’t complete that request. Please try again."));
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
