import { Suspense } from "react";
import AuthForm from "../components/auth-form";
import AuthShell from "../components/auth-shell";

type LoginPageProps = {
  searchParams: Promise<{
    "account-deleted"?: string | string[];
    next?: string | string[];
  }>;
};

async function LoginContent({ searchParams }: LoginPageProps) {
  const params = await searchParams;
  const nextValue = Array.isArray(params.next) ? params.next[0] : params.next;
  return (
    <AuthShell mode="login" nextPath={nextValue}>
      <AuthForm
        mode="login"
        accountDeleted={params["account-deleted"] === "1"}
        nextPath={nextValue}
      />
    </AuthShell>
  );
}

export default function LoginPage({ searchParams }: LoginPageProps) {
  return (
    <Suspense
      fallback={
        <main className="dashboard-page">
          <p className="dashboard-status">Loading login…</p>
        </main>
      }
    >
      <LoginContent searchParams={searchParams} />
    </Suspense>
  );
}
