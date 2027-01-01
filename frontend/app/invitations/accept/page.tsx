import { Suspense } from "react";
import InvitationAccept from "../../components/invitation-accept";

type InvitationAcceptPageProps = {
  searchParams: Promise<{ token?: string | string[] }>;
};

async function InvitationAcceptContent({ searchParams }: InvitationAcceptPageProps) {
  const params = await searchParams;
  const token = Array.isArray(params.token) ? params.token[0] ?? "" : params.token ?? "";
  return <InvitationAccept token={token} />;
}

export default function InvitationAcceptPage({ searchParams }: InvitationAcceptPageProps) {
  return (
    <Suspense fallback={null}>
      <InvitationAcceptContent searchParams={searchParams} />
    </Suspense>
  );
}
