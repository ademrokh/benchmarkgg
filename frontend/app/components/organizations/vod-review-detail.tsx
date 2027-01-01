"use client";

import Link from "next/link";
import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "../../../lib/api";
import {
  GAME_LABELS,
  VOD_STATUS_LABELS,
  VOD_TAGS,
  VOD_TAG_LABELS,
  embedUrlForVideo,
  formatDateTime,
  formatDuration,
  formatTimestamp,
  isStaffRole,
  parseDurationSeconds,
  parseTimestampInput,
  type Organization,
  type VODComment,
  type VODCommentTag,
  type VODReviewDetail,
  type VODReviewStatus,
} from "../../../lib/organizations";
import {
  ErrorBanner,
  LoadingState,
  OrgHeader,
  SuccessBanner,
  UnauthenticatedState,
  useAccountShell,
} from "./org-common";

type EditReviewState = {
  title: string;
  videoUrl: string;
  duration: string;
};

const WORKFLOW_STEPS: VODReviewStatus[] = ["pending", "in_review", "completed"];

function workflowAction(status: VODReviewStatus): { label: string; next: VODReviewStatus } | null {
  if (status === "pending") return { label: "Start review", next: "in_review" };
  if (status === "in_review") return { label: "Mark completed", next: "completed" };
  if (status === "completed") return { label: "Reopen review", next: "in_review" };
  return null;
}

export default function VodReviewDetail({
  organizationId,
  reviewId,
}: {
  organizationId: string;
  reviewId: string;
}) {
  const router = useRouter();
  const { email, profile, error: shellError, loading: shellLoading, logOut } = useAccountShell();
  const [organization, setOrganization] = useState<Organization | null>(null);
  const [review, setReview] = useState<VODReviewDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [actionError, setActionError] = useState("");
  const [actionBusy, setActionBusy] = useState(false);

  const [parentHost, setParentHost] = useState<string | undefined>(undefined);
  const [playbackStartSeconds, setPlaybackStartSeconds] = useState(0);
  const playerRef = useRef<HTMLDivElement>(null);

  const [showEdit, setShowEdit] = useState(false);
  const [editReview, setEditReview] = useState<EditReviewState>({
    title: "",
    videoUrl: "",
    duration: "",
  });

  const [commentTimestamp, setCommentTimestamp] = useState("0:00");
  const [commentTag, setCommentTag] = useState<VODCommentTag>("mechanics");
  const [commentBody, setCommentBody] = useState("");
  const [commentError, setCommentError] = useState("");

  const [editingCommentId, setEditingCommentId] = useState<string | null>(null);
  const [editTimestamp, setEditTimestamp] = useState("");
  const [editTag, setEditTag] = useState<VODCommentTag>("mechanics");
  const [editBody, setEditBody] = useState("");
  const [editCommentError, setEditCommentError] = useState("");

  useEffect(() => {
    queueMicrotask(() => setParentHost(window.location.hostname));
  }, []);

  useEffect(() => {
    if (shellLoading || !email) return;
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError("");
      try {
        const loadedOrganization = await apiFetch<Organization>(
          `/organizations/${organizationId}`,
        );
        if (cancelled) return;
        setOrganization(loadedOrganization);
        const loadedReview = await apiFetch<VODReviewDetail>(
          `/organizations/${organizationId}/vod-reviews/${reviewId}`,
        );
        if (!cancelled) setReview(loadedReview);
      } catch (caughtError) {
        if (!cancelled) {
          setError(
            caughtError instanceof Error
              ? caughtError.message
              : "Could not load the VOD review.",
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [email, organizationId, reviewId, shellLoading]);

  const isStaff = isStaffRole(organization?.role);
  const myMembershipId = organization?.membership_id;
  const embed = useMemo(() => {
    if (!review) return null;
    return embedUrlForVideo(review.video_url, parentHost, playbackStartSeconds);
  }, [parentHost, playbackStartSeconds, review]);

  function jumpToTimestamp(timestampMs: number) {
    setPlaybackStartSeconds(Math.max(0, Math.floor(timestampMs / 1000)));
    if (playerRef.current) {
      playerRef.current.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  function openEditReview() {
    if (!review) return;
    setEditReview({
      title: review.title ?? "",
      videoUrl: review.video_url,
      duration: review.duration_ms === null ? "" : formatDuration(review.duration_ms),
    });
    setShowEdit(true);
    setActionError("");
  }

  async function saveReview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!review) return;
    let durationMs: number | null = null;
    try {
      durationMs = parseDurationSeconds(editReview.duration);
    } catch (caughtError) {
      setActionError(
        caughtError instanceof Error ? caughtError.message : "Enter a valid duration.",
      );
      return;
    }
    setActionBusy(true);
    setActionError("");
    setSuccess("");
    try {
      const updated = await apiFetch<VODReviewDetail>(
        `/organizations/${organizationId}/vod-reviews/${review.id}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            title: editReview.title.trim() || null,
            video_url: editReview.videoUrl.trim(),
            duration_ms: durationMs,
          }),
        },
      );
      setReview(updated);
      setShowEdit(false);
      setSuccess("Review details were updated.");
    } catch (caughtError) {
      setActionError(
        caughtError instanceof Error ? caughtError.message : "Could not update the review.",
      );
    } finally {
      setActionBusy(false);
    }
  }

  async function changeStatus(next: VODReviewStatus) {
    if (!review) return;
    setActionBusy(true);
    setActionError("");
    setSuccess("");
    try {
      const updated = await apiFetch<VODReviewDetail>(
        `/organizations/${organizationId}/vod-reviews/${review.id}`,
        {
          method: "PATCH",
          body: JSON.stringify({ status: next }),
        },
      );
      setReview(updated);
      setSuccess(`Review status changed to ${VOD_STATUS_LABELS[updated.status].toLowerCase()}.`);
    } catch (caughtError) {
      setActionError(
        caughtError instanceof Error ? caughtError.message : "Could not change the review status.",
      );
    } finally {
      setActionBusy(false);
    }
  }

  async function deleteReview() {
    if (!review) return;
    if (
      !window.confirm(
        "Delete this VOD review and all of its timestamped comments? This cannot be undone.",
      )
    ) {
      return;
    }
    setActionBusy(true);
    setActionError("");
    try {
      await apiFetch<void>(
        `/organizations/${organizationId}/vod-reviews/${review.id}`,
        { method: "DELETE" },
      );
      router.push(`/dashboard/organizations/${organizationId}`);
    } catch (caughtError) {
      setActionError(
        caughtError instanceof Error ? caughtError.message : "Could not delete the review.",
      );
      setActionBusy(false);
    }
  }

  async function addComment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!review) return;
    setCommentError("");
    setActionError("");
    setSuccess("");
    const body = commentBody.trim();
    if (!body) {
      setCommentError("Write a comment before submitting.");
      return;
    }
    if (body.length > 2000) {
      setCommentError("Comment body must be at most 2000 characters.");
      return;
    }
    let timestampMs: number;
    try {
      timestampMs = parseTimestampInput(commentTimestamp);
    } catch (caughtError) {
      setCommentError(
        caughtError instanceof Error ? caughtError.message : "Enter a valid timestamp.",
      );
      return;
    }
    if (timestampMs < 0) {
      setCommentError("Timestamp cannot be negative.");
      return;
    }
    if (review.duration_ms !== null && timestampMs > review.duration_ms) {
      setCommentError(
        `Timestamp must not exceed the video duration (${formatDuration(review.duration_ms)}).`,
      );
      return;
    }
    setActionBusy(true);
    try {
      const created = await apiFetch<VODComment>(
        `/organizations/${organizationId}/vod-reviews/${review.id}/comments`,
        {
          method: "POST",
          body: JSON.stringify({
            timestamp_ms: timestampMs,
            tag: commentTag,
            body,
          }),
        },
      );
      setReview((current) => {
        if (!current) return current;
        const comments = [...current.comments, created].sort((a, b) => {
          if (a.timestamp_ms !== b.timestamp_ms) return a.timestamp_ms - b.timestamp_ms;
          return a.created_at.localeCompare(b.created_at);
        });
        return { ...current, comments };
      });
      setCommentBody("");
      setSuccess("Comment added.");
    } catch (caughtError) {
      setCommentError(
        caughtError instanceof Error ? caughtError.message : "Could not add the comment.",
      );
    } finally {
      setActionBusy(false);
    }
  }

  function beginEditComment(comment: VODComment) {
    setEditingCommentId(comment.id);
    setEditTimestamp(formatTimestamp(comment.timestamp_ms));
    setEditTag(comment.tag);
    setEditBody(comment.body);
    setEditCommentError("");
    setActionError("");
  }

  async function saveCommentEdit(event: FormEvent<HTMLFormElement>, comment: VODComment) {
    event.preventDefault();
    if (!review) return;
    setEditCommentError("");
    const body = editBody.trim();
    if (!body) {
      setEditCommentError("Write a comment before saving.");
      return;
    }
    let timestampMs: number;
    try {
      timestampMs = parseTimestampInput(editTimestamp);
    } catch (caughtError) {
      setEditCommentError(
        caughtError instanceof Error ? caughtError.message : "Enter a valid timestamp.",
      );
      return;
    }
    if (review.duration_ms !== null && timestampMs > review.duration_ms) {
      setEditCommentError(
        `Timestamp must not exceed the video duration (${formatDuration(review.duration_ms)}).`,
      );
      return;
    }
    setActionBusy(true);
    try {
      const updated = await apiFetch<VODComment>(
        `/organizations/${organizationId}/vod-reviews/${review.id}/comments/${comment.id}`,
        {
          method: "PATCH",
          body: JSON.stringify({
            timestamp_ms: timestampMs,
            tag: editTag,
            body,
          }),
        },
      );
      setReview((current) => {
        if (!current) return current;
        const comments = current.comments
          .map((item) => (item.id === updated.id ? updated : item))
          .sort((a, b) => {
            if (a.timestamp_ms !== b.timestamp_ms) return a.timestamp_ms - b.timestamp_ms;
            return a.created_at.localeCompare(b.created_at);
          });
        return { ...current, comments };
      });
      setEditingCommentId(null);
      setSuccess("Comment updated.");
    } catch (caughtError) {
      setEditCommentError(
        caughtError instanceof Error ? caughtError.message : "Could not update the comment.",
      );
    } finally {
      setActionBusy(false);
    }
  }

  async function deleteComment(comment: VODComment) {
    if (!review) return;
    if (!window.confirm("Delete this comment?")) return;
    setActionBusy(true);
    setActionError("");
    setSuccess("");
    try {
      await apiFetch<void>(
        `/organizations/${organizationId}/vod-reviews/${review.id}/comments/${comment.id}`,
        { method: "DELETE" },
      );
      setReview((current) =>
        current
          ? { ...current, comments: current.comments.filter((item) => item.id !== comment.id) }
          : current,
      );
      if (editingCommentId === comment.id) setEditingCommentId(null);
      setSuccess("Comment deleted.");
    } catch (caughtError) {
      setActionError(
        caughtError instanceof Error ? caughtError.message : "Could not delete the comment.",
      );
    } finally {
      setActionBusy(false);
    }
  }

  if (shellLoading) return <LoadingState message="Loading VOD review…" />;
  if (!email) return <UnauthenticatedState error={shellError} />;

  const nextAction = review ? workflowAction(review.status) : null;

  return (
    <div
      className="dashboard-shell"
      data-theme={profile?.theme ?? "light"}
      data-density={profile?.dashboard_density ?? "comfortable"}
    >
      <OrgHeader
        backHref={`/dashboard/organizations/${organizationId}`}
        backLabel="Organization"
        links={
          <Link className="profile-back-link" href="/dashboard/organizations">
            All organizations
          </Link>
        }
        onLogOut={() => void logOut()}
      />
      <main className="dashboard-page org-page">
        <ErrorBanner message={shellError} />

        {loading ? (
          <p className="dashboard-status">Loading VOD review…</p>
        ) : error || !review || !organization ? (
          <section className="dashboard-card org-panel">
            <p className="panel-kicker">VOD REVIEW UNAVAILABLE</p>
            <h1>Could not open this review</h1>
            <p className="form-error" role="alert">
              {error || "The VOD review could not be loaded."}
            </p>
            <p className="org-muted">
              Reviews are private to their organization. Organization staff and the assigned player
              can open a review; other members may receive an authorization error.
            </p>
            <Link className="button button-purple" href={`/dashboard/organizations/${organizationId}`}>
              Back to organization
            </Link>
          </section>
        ) : (
          <>
            <section className="dashboard-card org-page-hero">
              <div>
                <p className="panel-kicker">
                  {organization.name.toUpperCase()} · VOD REVIEW
                </p>
                <h1>{review.title || "Untitled VOD review"}</h1>
                <div className="org-badges">
                  <span className={`org-pill vod-status-${review.status}`}>
                    {VOD_STATUS_LABELS[review.status]}
                  </span>
                  <span className="org-pill org-pill-soft">{GAME_LABELS[review.game]}</span>
                  <span className="org-pill org-pill-muted">
                    {formatDuration(review.duration_ms)}
                  </span>
                </div>
                <p className="org-meta-line">
                  Assigned player: {review.subject_display_name || "Unknown"} · Created by{" "}
                  {review.created_by_display_name || "Unknown"} ·{" "}
                  {formatDateTime(review.created_at)}
                </p>
              </div>
              <div className="org-actions">
                <Link
                  className="button button-outline org-small-button"
                  href={`/dashboard/organizations/${organizationId}`}
                >
                  Organization workspace
                </Link>
              </div>
            </section>

            <ErrorBanner message={actionError} />
            <SuccessBanner message={success} />

            <div className="org-vod-layout">
              <section className="dashboard-card org-panel" aria-labelledby="video-heading">
                <div className="org-panel-heading">
                  <div>
                    <p className="panel-kicker">VIDEO</p>
                    <h2 id="video-heading">Approved provider embed</h2>
                  </div>
                  {isStaff && (
                    <button
                      className="button button-outline org-small-button"
                      onClick={() => (showEdit ? setShowEdit(false) : openEditReview())}
                      type="button"
                    >
                      {showEdit ? "Close edit" : "Edit review"}
                    </button>
                  )}
                </div>
                <div className="org-video-frame" ref={playerRef}>
                  {embed ? (
                    <iframe
                      allow="autoplay; fullscreen; picture-in-picture"
                      allowFullScreen
                      key={embed.src}
                      src={embed.src}
                      title={review.title || "VOD video player"}
                    />
                  ) : (
                    <div className="org-video-fallback">
                      <p>
                        This approved link cannot be embedded as a player. Open it directly on the
                        provider instead.
                      </p>
                      <a
                        className="button button-purple org-small-button"
                        href={review.video_url}
                        rel="noreferrer noopener"
                        target="_blank"
                      >
                        Open video on provider
                      </a>
                    </div>
                  )}
                </div>
                <p className="org-muted org-small-text org-video-url">
                  Source:{" "}
                  <a href={review.video_url} rel="noreferrer noopener" target="_blank">
                    {review.video_url}
                  </a>
                </p>

                {isStaff && showEdit && (
                  <form className="org-form org-form-card" onSubmit={saveReview}>
                    <h3>Edit review</h3>
                    <div className="org-form-grid-two">
                      <label className="form-field">
                        <span>Title (optional)</span>
                        <input
                          maxLength={160}
                          onChange={(event) =>
                            setEditReview((current) => ({ ...current, title: event.target.value }))
                          }
                          type="text"
                          value={editReview.title}
                        />
                      </label>
                      <label className="form-field">
                        <span>Duration (optional)</span>
                        <input
                          onChange={(event) =>
                            setEditReview((current) => ({
                              ...current,
                              duration: event.target.value,
                            }))
                          }
                          placeholder="e.g. 12:30"
                          type="text"
                          value={editReview.duration}
                        />
                      </label>
                      <label className="form-field org-span-two">
                        <span>Video URL (HTTPS YouTube or Twitch)</span>
                        <input
                          onChange={(event) =>
                            setEditReview((current) => ({
                              ...current,
                              videoUrl: event.target.value,
                            }))
                          }
                          required
                          type="url"
                          value={editReview.videoUrl}
                        />
                      </label>
                    </div>
                    <div className="org-actions">
                      <button className="button button-purple" disabled={actionBusy} type="submit">
                        {actionBusy ? "Saving…" : "Save review details"}
                      </button>
                      <button
                        className="button button-outline"
                        onClick={() => setShowEdit(false)}
                        type="button"
                      >
                        Cancel
                      </button>
                      <button
                        className="button button-danger"
                        disabled={actionBusy}
                        onClick={() => void deleteReview()}
                        type="button"
                      >
                        Delete review
                      </button>
                    </div>
                  </form>
                )}

                {isStaff && !showEdit && (
                  <div className="org-actions org-review-danger-row">
                    <button
                      className="button button-danger org-small-button"
                      disabled={actionBusy}
                      onClick={() => void deleteReview()}
                      type="button"
                    >
                      Delete review
                    </button>
                  </div>
                )}
              </section>

              <section className="dashboard-card org-panel" aria-labelledby="workflow-heading">
                <p className="panel-kicker">WORKFLOW</p>
                <h2 id="workflow-heading">Review status</h2>
                <ol className="org-workflow-steps">
                  {WORKFLOW_STEPS.map((step) => {
                    const stepIndex = WORKFLOW_STEPS.indexOf(step);
                    const currentIndex = WORKFLOW_STEPS.indexOf(review.status);
                    const state =
                      step === review.status
                        ? "current"
                        : stepIndex < currentIndex
                          ? "complete"
                          : "upcoming";
                    return (
                      <li className={state} key={step}>
                        <span>{VOD_STATUS_LABELS[step]}</span>
                        {step === review.status && <small>Current status</small>}
                      </li>
                    );
                  })}
                </ol>
                {isStaff ? (
                  <div className="org-stack">
                    {nextAction ? (
                      <button
                        className="button button-purple org-small-button"
                        disabled={actionBusy}
                        onClick={() => void changeStatus(nextAction.next)}
                        type="button"
                      >
                        {actionBusy ? "Working…" : nextAction.label}
                      </button>
                    ) : (
                      <p className="org-muted org-small-text">No workflow action available.</p>
                    )}
                    {review.status === "pending" && (
                      <p className="org-muted org-small-text">
                        Pending reviews move to in review first, then completed. Completed reviews
                        can be reopened to in review.
                      </p>
                    )}
                  </div>
                ) : (
                  <p className="form-info">
                    Only organization staff can change the review workflow status or edit coach
                    feedback. You can watch the review and add replies.
                  </p>
                )}
              </section>
            </div>

            <section className="dashboard-card org-panel" aria-labelledby="comments-heading">
              <div className="org-panel-heading">
                <div>
                  <p className="panel-kicker">TIMESTAMPED FEEDBACK</p>
                  <h2 id="comments-heading">Comments &amp; replies</h2>
                  <p className="org-muted">
                    Jump to any timestamp in the player. Players can reply and edit or delete their
                    own replies; coach feedback is read-only for players.
                  </p>
                </div>
              </div>

              {review.comments.length === 0 ? (
                <p className="org-muted">No feedback has been added to this review yet.</p>
              ) : (
                <ul className="org-comment-list">
                  {review.comments.map((comment) => {
                    const canModify = isStaff || comment.created_by_membership_id === myMembershipId;
                    const editing = editingCommentId === comment.id;
                    return (
                      <li className="org-comment-card" key={comment.id}>
                        {editing ? (
                          <form
                            className="org-form"
                            onSubmit={(event) => void saveCommentEdit(event, comment)}
                          >
                            <div className="org-form-grid-three">
                              <label className="form-field">
                                <span>Timestamp (seconds or mm:ss)</span>
                                <input
                                  onChange={(event) => setEditTimestamp(event.target.value)}
                                  required
                                  type="text"
                                  value={editTimestamp}
                                />
                              </label>
                              <label className="form-field">
                                <span>Tag</span>
                                <select
                                  onChange={(event) =>
                                    setEditTag(event.target.value as VODCommentTag)
                                  }
                                  value={editTag}
                                >
                                  {VOD_TAGS.map((tag) => (
                                    <option key={tag} value={tag}>
                                      {VOD_TAG_LABELS[tag]}
                                    </option>
                                  ))}
                                </select>
                              </label>
                              <label className="form-field org-span-two">
                                <span>Comment body</span>
                                <textarea
                                  maxLength={2000}
                                  onChange={(event) => setEditBody(event.target.value)}
                                  required
                                  rows={3}
                                  value={editBody}
                                />
                                <small>{editBody.trim().length}/2000 characters</small>
                              </label>
                            </div>
                            <ErrorBanner message={editCommentError} />
                            <div className="org-actions">
                              <button
                                className="button button-purple org-small-button"
                                disabled={actionBusy}
                                type="submit"
                              >
                                Save comment
                              </button>
                              <button
                                className="button button-outline org-small-button"
                                onClick={() => setEditingCommentId(null)}
                                type="button"
                              >
                                Cancel
                              </button>
                            </div>
                          </form>
                        ) : (
                          <>
                            <div className="org-comment-head">
                              <button
                                className="org-timestamp-button"
                                onClick={() => jumpToTimestamp(comment.timestamp_ms)}
                                title="Jump to timestamp"
                                type="button"
                              >
                                ▶ {formatTimestamp(comment.timestamp_ms)}
                              </button>
                              <span className="org-pill org-pill-soft">
                                {VOD_TAG_LABELS[comment.tag]}
                              </span>
                              <strong>
                                {comment.created_by_display_name || "Member"}
                                {comment.created_by_membership_id === myMembershipId ? " (you)" : ""}
                              </strong>
                              <small className="org-muted">
                                {formatDateTime(comment.created_at)}
                                {comment.updated_at !== comment.created_at ? " · edited" : ""}
                              </small>
                            </div>
                            <p className="org-comment-body">{comment.body}</p>
                            {canModify && (
                              <div className="org-actions">
                                <button
                                  className="button button-outline org-small-button"
                                  onClick={() => beginEditComment(comment)}
                                  type="button"
                                >
                                  Edit
                                </button>
                                <button
                                  className="button button-danger org-small-button"
                                  disabled={actionBusy}
                                  onClick={() => void deleteComment(comment)}
                                  type="button"
                                >
                                  Delete
                                </button>
                              </div>
                            )}
                          </>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}

              <form className="org-form org-form-card" onSubmit={addComment}>
                <h3>Add {isStaff ? "coach feedback" : "reply"}</h3>
                <div className="org-form-grid-three">
                  <label className="form-field">
                    <span>Timestamp (seconds or mm:ss)</span>
                    <input
                      onChange={(event) => setCommentTimestamp(event.target.value)}
                      required
                      type="text"
                      value={commentTimestamp}
                    />
                    <small>
                      {review.duration_ms !== null
                        ? `Video duration: ${formatDuration(review.duration_ms)}`
                        : "Set a review duration to enforce an upper timestamp bound."}
                    </small>
                  </label>
                  <label className="form-field">
                    <span>Tag</span>
                    <select
                      onChange={(event) => setCommentTag(event.target.value as VODCommentTag)}
                      value={commentTag}
                    >
                      {VOD_TAGS.map((tag) => (
                        <option key={tag} value={tag}>
                          {VOD_TAG_LABELS[tag]}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="form-field org-span-two">
                    <span>Comment body</span>
                    <textarea
                      maxLength={2000}
                      onChange={(event) => setCommentBody(event.target.value)}
                      placeholder="Describe what happened, why it matters, and what to try next."
                      required
                      rows={4}
                      value={commentBody}
                    />
                    <small>{commentBody.trim().length}/2000 characters</small>
                  </label>
                </div>
                <ErrorBanner message={commentError} />
                <button className="button button-purple" disabled={actionBusy} type="submit">
                  {actionBusy ? "Saving…" : isStaff ? "Add feedback" : "Add reply"}
                </button>
              </form>
            </section>
          </>
        )}
      </main>
    </div>
  );
}
