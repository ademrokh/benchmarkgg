"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { authClient } from "../../lib/auth/client";
import { getAuthErrorMessage, isAuthApiError } from "../../lib/auth/errors";

const NETWORK_FALLBACK = "Could not reach Neon Auth. Check your authentication configuration and try again.";

type Status = "idle" | "working" | "verified";

export default function VerifyEmailForm() {
  const searchParams = useSearchParams();
  const initialEmail = searchParams.get("email") ?? "";
  const token = searchParams.get("token") ?? "";
  const justSent = searchParams.get("sent") === "1";
  const justVerified = searchParams.get("verified") === "1";
  const callbackError = searchParams.get("error") ?? "";

  const [email, setEmail] = useState(initialEmail);
  const [code, setCode] = useState("");
  const [status, setStatus] = useState<Status>(token ? "working" : justVerified ? "verified" : "idle");
  const [error, setError] = useState(callbackError ? "The verification link could not be used. Request a new code and try again." : "");
  const [info, setInfo] = useState(
    justVerified
      ? "Your email address is verified."
      : justSent
        ? "Account created. Enter the verification code from your email (or open the verification link) to activate it."
        : "",
  );
  const [hasSession, setHasSession] = useState(false);
  const tokenAttempted = useRef(false);

  useEffect(() => {
    if (!token || tokenAttempted.current) return;
    tokenAttempted.current = true;

    (async () => {
      try {
        const result = await authClient.verifyEmail({ query: { token } });
        if (result.error) {
          setError(getAuthErrorMessage(result.error, "That verification link is invalid or has expired. Request a new code."));
          setStatus("idle");
          return;
        }
        setStatus("verified");
        setInfo("Your email address is verified.");
        try {
          const session = await authClient.getSession();
          setHasSession(Boolean(session.data?.session));
        } catch {
          setHasSession(false);
        }
      } catch (caughtError) {
        setError(
          getAuthErrorMessage(
            caughtError,
            isAuthApiError(caughtError)
              ? "That verification link is invalid or has expired. Request a new code."
              : NETWORK_FALLBACK,
          ),
        );
        setStatus("idle");
      }
    })();
  }, [token]);

  async function verifyCode(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedEmail = email.trim();
    const trimmedCode = code.trim();
    if (!trimmedEmail || !trimmedCode) {
      setError("Enter your email address and the verification code from the email.");
      return;
    }

    setError("");
    setInfo("");
    setStatus("working");

    try {
      if (/^\d{6}$/.test(trimmedCode)) {
        const result = await authClient.emailOtp.verifyEmail({ email: trimmedEmail, otp: trimmedCode });
        if (result.error) {
          setError(getAuthErrorMessage(result.error, "That code is invalid or has expired. Request a new code."));
          setStatus("idle");
          return;
        }
      } else {
        const result = await authClient.verifyEmail({ query: { token: trimmedCode } });
        if (result.error) {
          setError(getAuthErrorMessage(result.error, "That verification code is invalid or has expired. Request a new code."));
          setStatus("idle");
          return;
        }
      }

      setStatus("verified");
      setInfo("Your email address is verified. You can now continue to your dashboard.");
      try {
        const session = await authClient.getSession();
        setHasSession(Boolean(session.data?.session));
      } catch {
        setHasSession(false);
      }
    } catch (caughtError) {
      setError(
        getAuthErrorMessage(
          caughtError,
          isAuthApiError(caughtError)
            ? "That verification code is invalid or has expired. Request a new code."
            : NETWORK_FALLBACK,
        ),
      );
      setStatus("idle");
    }
  }

  async function resendCode() {
    const trimmedEmail = email.trim();
    if (!trimmedEmail) {
      setError("Enter your email address first so we know where to send a new code.");
      return;
    }
    setError("");
    setInfo("");
    setStatus("working");
    try {
      const result = await authClient.emailOtp.sendVerificationOtp({ email: trimmedEmail, type: "email-verification" });
      if (result.error) {
        setError(getAuthErrorMessage(result.error, "We couldn’t send a new code. Please try again."));
      } else {
        setInfo("A new verification code was sent to your email. It may take a minute to arrive.");
      }
    } catch (caughtError) {
      setError(
        getAuthErrorMessage(
          caughtError,
          isAuthApiError(caughtError) ? "We couldn’t send a new code. Please try again." : NETWORK_FALLBACK,
        ),
      );
    } finally {
      setStatus("idle");
    }
  }

  async function resendLink() {
    const trimmedEmail = email.trim();
    if (!trimmedEmail) {
      setError("Enter your email address first so we know where to send a new link.");
      return;
    }
    setError("");
    setInfo("");
    setStatus("working");
    try {
      const result = await authClient.sendVerificationEmail({
        email: trimmedEmail,
        callbackURL: `${window.location.origin}/verify-email?verified=1`,
      });
      if (result.error) {
        setError(getAuthErrorMessage(result.error, "We couldn’t send a new verification email. Please try again."));
      } else {
        setInfo("A new verification link was sent to your email. It may take a minute to arrive.");
      }
    } catch (caughtError) {
      setError(
        getAuthErrorMessage(
          caughtError,
          isAuthApiError(caughtError) ? "We couldn’t send a new verification email. Please try again." : NETWORK_FALLBACK,
        ),
      );
    } finally {
      setStatus("idle");
    }
  }

  if (status === "verified") {
    return (
      <div className="auth-form">
        <p className="form-success" role="status">✓ {info || "Your email address is verified."}</p>
        <Link className="button button-green form-submit" href={hasSession ? "/dashboard" : "/login"}>
          {hasSession ? "Continue to your dashboard" : "Continue to log in"} <span aria-hidden="true">→</span>
        </Link>
        <p className="form-privacy">
          {hasSession
            ? "Your session is active."
            : "Sign in with your email and password to open your dashboard."}
        </p>
      </div>
    );
  }

  return (
    <form className="auth-form" onSubmit={verifyCode}>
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
        <span>Verification code</span>
        <input
          autoComplete="one-time-code"
          inputMode="numeric"
          name="code"
          onChange={(event) => setCode(event.target.value)}
          placeholder="Enter the code or token from the email"
          required
          type="text"
          value={code}
        />
        <small>Use the verification code or the link from the email we sent you.</small>
      </label>
      {info && <p className="form-info" role="status">{info}</p>}
      {error && <p className="form-error" role="alert">{error}</p>}
      <button className="button button-purple form-submit" disabled={status === "working"} type="submit">
        {status === "working" ? "Please wait…" : "Verify my email"}
        {status !== "working" && <span aria-hidden="true">→</span>}
      </button>
      <div className="auth-resend-row">
        <button className="text-button" disabled={status === "working"} onClick={resendCode} type="button">
          Send a new code
        </button>
        <button className="text-button" disabled={status === "working"} onClick={resendLink} type="button">
          Send a new link
        </button>
      </div>
      <p className="form-privacy">
        Already verified? <Link className="text-link" href="/login">Log in</Link>
      </p>
    </form>
  );
}
