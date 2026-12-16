import { Suspense } from "react";
import AuthShell from "../components/auth-shell";
import VerifyEmailForm from "../components/verify-email-form";

export default function VerifyEmailPage() {
  return (
    <AuthShell mode="verify">
      <Suspense fallback={<p className="dashboard-status">Loading verification…</p>}>
        <VerifyEmailForm />
      </Suspense>
    </AuthShell>
  );
}
