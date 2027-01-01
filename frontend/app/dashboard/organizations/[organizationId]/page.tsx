import { Suspense } from "react";
import OrgWorkspace from "../../../components/organizations/org-workspace";

type OrganizationDetailPageProps = {
  params: Promise<{ organizationId: string }>;
};

async function OrganizationContent({ params }: OrganizationDetailPageProps) {
  const { organizationId } = await params;
  return <OrgWorkspace organizationId={organizationId} />;
}

export default function OrganizationDetailPage({ params }: OrganizationDetailPageProps) {
  return (
    <Suspense
      fallback={
        <main className="dashboard-page">
          <p className="dashboard-status">Loading organization workspace…</p>
        </main>
      }
    >
      <OrganizationContent params={params} />
    </Suspense>
  );
}
