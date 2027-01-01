import { Suspense } from "react";
import VodReviewDetail from "../../../../../components/organizations/vod-review-detail";

type VodReviewPageProps = {
  params: Promise<{ organizationId: string; reviewId: string }>;
};

async function VodReviewContent({ params }: VodReviewPageProps) {
  const { organizationId, reviewId } = await params;
  return <VodReviewDetail organizationId={organizationId} reviewId={reviewId} />;
}

export default function VodReviewPage({ params }: VodReviewPageProps) {
  return (
    <Suspense
      fallback={
        <main className="dashboard-page">
          <p className="dashboard-status">Loading VOD review…</p>
        </main>
      }
    >
      <VodReviewContent params={params} />
    </Suspense>
  );
}
