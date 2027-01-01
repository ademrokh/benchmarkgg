"use client";

import Link from "next/link";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "../../../lib/api";
import {
  GAME_LABELS,
  VOD_STATUS_LABELS,
  browserTimezone,
  formatDate,
  formatDuration,
  isStaffRole,
  localInputToUtcIso,
  memberLabel,
  parseDurationSeconds,
  type GameKey,
  type Organization,
  type OrganizationMember,
  type VODReview,
  type VODReviewList,
  type VODReviewStatus,
} from "../../../lib/organizations";
import { ErrorBanner, SuccessBanner } from "./org-common";

const PAGE_SIZE = 10;

function dateBoundary(dateValue: string, endOfDay: boolean): string | null {
  if (!dateValue) return null;
  try {
    return localInputToUtcIso(
      `${dateValue}T${endOfDay ? "23:59:59" : "00:00:00"}`,
      browserTimezone(),
    );
  } catch {
    return null;
  }
}

export default function OrgVodList({
  organization,
  members,
}: {
  organization: Organization;
  members: OrganizationMember[];
}) {
  const router = useRouter();
  const isStaff = isStaffRole(organization.role);
  const [reviews, setReviews] = useState<VODReview[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [refreshVersion, setRefreshVersion] = useState(0);

  const [statusFilter, setStatusFilter] = useState<"all" | VODReviewStatus>("all");
  const [gameFilter, setGameFilter] = useState<"all" | GameKey>("all");
  const [playerFilter, setPlayerFilter] = useState("all");
  const [creatorFilter, setCreatorFilter] = useState("all");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [showCreate, setShowCreate] = useState(false);
  const [reviewPlayerId, setReviewPlayerId] = useState("");
  const [reviewGame, setReviewGame] = useState<GameKey>("valorant");
  const [reviewUrl, setReviewUrl] = useState("");
  const [reviewTitle, setReviewTitle] = useState("");
  const [reviewDuration, setReviewDuration] = useState("");
  const [createError, setCreateError] = useState("");
  const [creating, setCreating] = useState(false);

  const memberById = new Map(members.map((member) => [member.id, member]));
  const playerMembers = members.filter(
    (member) => member.status === "active" && member.role === "player",
  );
  const dateFromIso = dateBoundary(dateFrom, false);
  const dateToIso = dateBoundary(dateTo, true);

  useEffect(() => {
    let cancelled = false;
    async function loadReviews() {
      setLoading(true);
      setError("");
      const params = new URLSearchParams({
        page: String(page),
        page_size: String(PAGE_SIZE),
      });
      if (statusFilter !== "all") params.set("status", statusFilter);
      if (gameFilter !== "all") params.set("game", gameFilter);
      if (playerFilter !== "all") params.set("subject_membership_id", playerFilter);
      if (creatorFilter !== "all") params.set("creator_membership_id", creatorFilter);
      if (dateFromIso) params.set("created_from", dateFromIso);
      if (dateToIso) params.set("created_to", dateToIso);
      try {
        const result = await apiFetch<VODReviewList>(
          `/organizations/${organization.id}/vod-reviews?${params.toString()}`,
        );
        if (!cancelled) {
          setReviews(result.items);
          setTotal(result.total);
        }
      } catch (caughtError) {
        if (!cancelled) {
          setError(
            caughtError instanceof Error ? caughtError.message : "Could not load VOD reviews.",
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void loadReviews();
    return () => {
      cancelled = true;
    };
  }, [
    organization.id,
    page,
    statusFilter,
    gameFilter,
    playerFilter,
    creatorFilter,
    dateFromIso,
    dateToIso,
    refreshVersion,
  ]);

  async function createReview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!reviewPlayerId) {
      setCreateError("Select the active organization player assigned to this review.");
      return;
    }
    let parsedUrl: URL;
    try {
      parsedUrl = new URL(reviewUrl.trim());
    } catch {
      setCreateError("Enter a valid HTTPS video URL.");
      return;
    }
    if (parsedUrl.protocol !== "https:") {
      setCreateError("Video URL must use HTTPS.");
      return;
    }
    let durationMs: number | null = null;
    try {
      durationMs = parseDurationSeconds(reviewDuration);
    } catch (caughtError) {
      setCreateError(
        caughtError instanceof Error ? caughtError.message : "Enter a valid duration.",
      );
      return;
    }
    setCreating(true);
    setCreateError("");
    setError("");
    setSuccess("");
    try {
      const created = await apiFetch<VODReview>(
        `/organizations/${organization.id}/vod-reviews`,
        {
          method: "POST",
          body: JSON.stringify({
            subject_membership_id: reviewPlayerId,
            game: reviewGame,
            video_url: reviewUrl.trim(),
            title: reviewTitle.trim() || null,
            duration_ms: durationMs,
          }),
        },
      );
      setShowCreate(false);
      setReviewUrl("");
      setReviewTitle("");
      setReviewDuration("");
      setRefreshVersion((value) => value + 1);
      router.push(`/dashboard/organizations/${organization.id}/vod-reviews/${created.id}`);
    } catch (caughtError) {
      setCreateError(
        caughtError instanceof Error ? caughtError.message : "Could not create the VOD review.",
      );
    } finally {
      setCreating(false);
    }
  }

  const hasNextPage = page * PAGE_SIZE < total;

  return (
    <div className="org-stack">
      <section className="dashboard-card org-panel" aria-labelledby="vod-heading">
        <div className="org-panel-heading">
          <div>
            <p className="panel-kicker">PRIVATE VOD REVIEW</p>
            <h2 id="vod-heading">VOD reviews &amp; timestamped feedback</h2>
            <p className="org-muted">
              {isStaff
                ? "Create reviews for active organization players, leave tagged feedback at video timestamps, and manage the review workflow."
                : "You can view and reply to the reviews assigned to you. Coach feedback and workflow controls are managed by organization staff."}
            </p>
          </div>
          {isStaff && (
            <button
              className="button button-purple org-small-button"
              onClick={() => {
                setShowCreate((current) => !current);
                setCreateError("");
              }}
              type="button"
            >
              {showCreate ? "Close form" : "New review"}
            </button>
          )}
        </div>

        <ErrorBanner message={error} />
        <SuccessBanner message={success} />

        {isStaff && showCreate && (
          <form className="org-form org-form-card" onSubmit={createReview}>
            <h3>Create VOD review</h3>
            <p className="form-info">
              Only HTTPS YouTube or Twitch links are accepted. The API validates the URL without
              fetching it, and the video embeds only from approved providers.
            </p>
            <div className="org-form-grid-two">
              <label className="form-field">
                <span>Assigned player</span>
                <select
                  onChange={(event) => setReviewPlayerId(event.target.value)}
                  required
                  value={reviewPlayerId}
                >
                  <option value="">Select an active player</option>
                  {playerMembers.map((member) => (
                    <option key={member.id} value={member.id}>
                      {memberLabel(member)}
                    </option>
                  ))}
                </select>
                {playerMembers.length === 0 && (
                  <small>No active members currently have the player role.</small>
                )}
              </label>
              <label className="form-field">
                <span>Game</span>
                <select
                  onChange={(event) => setReviewGame(event.target.value as GameKey)}
                  value={reviewGame}
                >
                  <option value="valorant">Valorant</option>
                  <option value="league">League of Legends</option>
                </select>
              </label>
              <label className="form-field org-span-two">
                <span>Video URL (HTTPS)</span>
                <input
                  onChange={(event) => setReviewUrl(event.target.value)}
                  placeholder="https://www.youtube.com/watch?v=..."
                  required
                  type="url"
                  value={reviewUrl}
                />
              </label>
              <label className="form-field">
                <span>Title (optional)</span>
                <input
                  maxLength={160}
                  onChange={(event) => setReviewTitle(event.target.value)}
                  type="text"
                  value={reviewTitle}
                />
              </label>
              <label className="form-field">
                <span>Duration (optional)</span>
                <input
                  onChange={(event) => setReviewDuration(event.target.value)}
                  placeholder="e.g. 12:30 or 750"
                  type="text"
                  value={reviewDuration}
                />
                <small>Seconds, mm:ss, or h:mm:ss. Comment timestamps cannot exceed this duration.</small>
              </label>
            </div>
            <ErrorBanner message={createError} />
            <div className="org-actions">
              <button className="button button-purple" disabled={creating} type="submit">
                {creating ? "Creating…" : "Create review"}
              </button>
              <button
                className="button button-outline"
                onClick={() => setShowCreate(false)}
                type="button"
              >
                Cancel
              </button>
            </div>
          </form>
        )}

        <div className="org-filter-grid">
          <label className="form-field">
            <span>Status</span>
            <select
              onChange={(event) => {
                setStatusFilter(event.target.value as "all" | VODReviewStatus);
                setPage(1);
              }}
              value={statusFilter}
            >
              <option value="all">All statuses</option>
              <option value="pending">Pending</option>
              <option value="in_review">In review</option>
              <option value="completed">Completed</option>
            </select>
          </label>
          <label className="form-field">
            <span>Game</span>
            <select
              onChange={(event) => {
                setGameFilter(event.target.value as "all" | GameKey);
                setPage(1);
              }}
              value={gameFilter}
            >
              <option value="all">All games</option>
              <option value="valorant">Valorant</option>
              <option value="league">League of Legends</option>
            </select>
          </label>
          <label className="form-field">
            <span>Assigned player</span>
            <select
              onChange={(event) => {
                setPlayerFilter(event.target.value);
                setPage(1);
              }}
              value={playerFilter}
            >
              <option value="all">All players</option>
              {members
                .filter((member) => member.role === "player")
                .map((member) => (
                  <option key={member.id} value={member.id}>
                    {memberLabel(member)}
                  </option>
                ))}
            </select>
          </label>
          {isStaff && (
            <label className="form-field">
              <span>Creator</span>
              <select
                onChange={(event) => {
                  setCreatorFilter(event.target.value);
                  setPage(1);
                }}
                value={creatorFilter}
              >
                <option value="all">All creators</option>
                {members.map((member) => (
                  <option key={member.id} value={member.id}>
                    {memberLabel(member)}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label className="form-field">
            <span>Created from</span>
            <input
              onChange={(event) => {
                setDateFrom(event.target.value);
                setPage(1);
              }}
              type="date"
              value={dateFrom}
            />
          </label>
          <label className="form-field">
            <span>Created to</span>
            <input
              onChange={(event) => {
                setDateTo(event.target.value);
                setPage(1);
              }}
              type="date"
              value={dateTo}
            />
          </label>
        </div>

        {loading ? (
          <p className="org-muted">Loading VOD reviews…</p>
        ) : reviews.length === 0 ? (
          <p className="org-muted">
            No VOD reviews match these filters.{" "}
            {!isStaff && "Reviews assigned to you will appear here."}
          </p>
        ) : (
          <ul className="org-review-list">
            {reviews.map((review) => {
              const subject = memberById.get(review.subject_membership_id);
              return (
                <li className="org-review-card" key={review.id}>
                  <div className="org-review-card-main">
                    <div>
                      <div className="org-badges">
                        <span className={`org-pill vod-status-${review.status}`}>
                          {VOD_STATUS_LABELS[review.status]}
                        </span>
                        <span className="org-pill org-pill-soft">{GAME_LABELS[review.game]}</span>
                        {review.duration_ms !== null && (
                          <span className="org-pill org-pill-muted">
                            {formatDuration(review.duration_ms)}
                          </span>
                        )}
                      </div>
                      <strong>{review.title || "Untitled VOD review"}</strong>
                      <p className="org-meta-line">
                        Player: {subject ? memberLabel(subject) : review.subject_display_name || "Unknown"}
                        {" · "}Created by {review.created_by_display_name || "Unknown"}
                        {" · "}
                        {formatDate(review.created_at)}
                      </p>
                    </div>
                    <Link
                      className="button button-purple org-small-button"
                      href={`/dashboard/organizations/${organization.id}/vod-reviews/${review.id}`}
                    >
                      Open review
                    </Link>
                  </div>
                </li>
              );
            })}
          </ul>
        )}

        <div className="org-pagination">
          <button
            className="button button-outline org-small-button"
            disabled={page <= 1 || loading}
            onClick={() => setPage((current) => Math.max(1, current - 1))}
            type="button"
          >
            ← Previous
          </button>
          <span className="org-muted org-small-text">
            Page {page} · {total} total review{total === 1 ? "" : "s"}
          </span>
          <button
            className="button button-outline org-small-button"
            disabled={!hasNextPage || loading}
            onClick={() => setPage((current) => current + 1)}
            type="button"
          >
            Next →
          </button>
        </div>
      </section>
    </div>
  );
}
