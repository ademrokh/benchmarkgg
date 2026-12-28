import { Suspense } from "react";
import AuthForm from "../components/auth-form";
import AuthShell from "../components/auth-shell";

type LoginPageProps = {
  searchParams: Promise<{ "account-deleted"?: string | string[] }>;
};

async function LoginForm({ searchParams }: LoginPageProps) {
  const params = await searchParams;
  return <AuthForm mode="login" accountDeleted={params["account-deleted"] === "1"} />;
}

export default function LoginPage({ searchParams }: LoginPageProps) {
  return (
    <AuthShell mode="login">
      <Suspense fallback={null}>
        <LoginForm searchParams={searchParams} />
      </Suspense>
    </AuthShell>
  );
}
