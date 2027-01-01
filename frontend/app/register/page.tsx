import { Suspense } from "react";
import AuthForm from "../components/auth-form";
import AuthShell from "../components/auth-shell";

type RegisterPageProps = {
  searchParams: Promise<{ next?: string | string[] }>;
};

async function RegisterContent({ searchParams }: RegisterPageProps) {
  const params = await searchParams;
  const nextValue = Array.isArray(params.next) ? params.next[0] : params.next;
  return (
    <AuthShell mode="register" nextPath={nextValue}>
      <AuthForm mode="register" nextPath={nextValue} />
    </AuthShell>
  );
}

export default function RegisterPage({ searchParams }: RegisterPageProps) {
  return (
    <Suspense
      fallback={
        <main className="dashboard-page">
          <p className="dashboard-status">Loading registration…</p>
        </main>
      }
    >
      <RegisterContent searchParams={searchParams} />
    </Suspense>
  );
}
