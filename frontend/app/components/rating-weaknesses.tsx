"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "../../lib/api";

type WeaknessMetric = {
  key: string;
  label: string;
  value: number;
  unit: string;
  percentile: number;
  weight: number;
};

type WeaknessFocusArea = {
  key: string;
  label: string;
  score: number;
  weight: number;
  estimated: boolean;
  metrics: WeaknessMetric[];
};

export type WeaknessResponse = {
  account_id: string;
  game: "league" | "valorant";
  scope: string;
  status: "ready" | "insufficient_data";
  focus_areas: WeaknessFocusArea[];
  message: string | null;
};

type LearningVideo = {
  video_id: string;
  title: string;
  description: string;
  channel_title: string;
  channel_handle: string;
  url: string;
  thumbnail_url: string | null;
  published_at: string | null;
};

type LearningResourceArea = {
  key: string;
  label: string;
  score: number;
  videos: LearningVideo[];
};

type LearningResourcesResponse = {
  account_id: string;
  game: "league" | "valorant";
  scope: string;
  status: "ready" | "insufficient_data" | "partial";
  focus_areas: LearningResourceArea[];
  message: string | null;
};

type LearningResourcesLoadState = {
  key: string;
  data: LearningResourcesResponse | null;
  error: string;
  done: boolean;
};

type Props = {
  data: WeaknessResponse | null;
  error: string;
};

function formatNumber(value: number): string {
  return Number.isFinite(value)
    ? value.toLocaleString(undefined, { maximumFractionDigits: 2 })
    : "—";
}

function formatWeight(value: number): string {
  return `${formatNumber(value * 100)}%`;
}

export default function RatingWeaknessesPanel({ data, error }: Props) {
  const accountId = data?.account_id;
  const game = data?.game;
  const scope = data?.scope;
  const weaknessStatus = data?.status;
  const requestKey =
    accountId && game && scope && weaknessStatus === "ready"
      ? `${game}:${accountId}:${scope}`
      : null;
  const [learningResourcesState, setLearningResourcesState] =
    useState<LearningResourcesLoadState | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    if (!requestKey || !accountId || !game || !scope) return () => controller.abort();

    const params = new URLSearchParams({ scope });
    apiFetch<LearningResourcesResponse>(
      `/learning-resources/${game}/accounts/${accountId}?${params.toString()}`,
      { signal: controller.signal },
    )
      .then((result) => {
        if (!controller.signal.aborted) {
          setLearningResourcesState({ key: requestKey, data: result, error: "", done: true });
        }
      })
      .catch((reason: unknown) => {
        if (!controller.signal.aborted) {
          setLearningResourcesState({
            key: requestKey,
            data: null,
            error: reason instanceof Error ? reason.message : "Could not load learning resources.",
            done: true,
          });
        }
      })

    return () => controller.abort();
  }, [accountId, game, scope, requestKey]);

  const currentResources =
    requestKey && learningResourcesState?.key === requestKey ? learningResourcesState.data : null;
  const currentResourcesError =
    requestKey && learningResourcesState?.key === requestKey ? learningResourcesState.error : "";
  const currentResourcesLoading = Boolean(
    requestKey &&
      (!learningResourcesState ||
        learningResourcesState.key !== requestKey ||
        !learningResourcesState.done),
  );

  return (
    <section className="panel weakness-panel" aria-labelledby="weakness-heading">
      <div className="panel-heading">
        <div>
          <p className="panel-kicker">RATING-BASED · DETERMINISTIC</p>
          <h3 id="weakness-heading">Three areas to build</h3>
        </div>
      </div>
      {error ? (
        <p className="form-error" role="alert">{error}</p>
      ) : data?.status === "ready" ? (
        <>
          <p className="weakness-note">
            Ranked by the lowest category scores. Metric values, personal-history percentiles, and weights come directly from this rating.
          </p>
          <ol className="weakness-grid">
            {data.focus_areas.map((area) => (
              <li className="weakness-card" key={area.key}>
                <div className="weakness-card-head">
                  <h4>{area.label}</h4>
                  <strong>{formatNumber(area.score)}<span> / 100</span></strong>
                </div>
                <p className="weakness-category-weight">Category weight {formatWeight(area.weight)}</p>
                {area.estimated && <span className="estimate-badge">Estimated references</span>}
                <ul className="weakness-metrics">
                  {area.metrics.map((metric) => (
                    <li key={metric.key}>
                      <span className="metric-name">{metric.label}</span>
                      <strong>
                        {formatNumber(metric.value)}
                        {metric.unit === "%" ? "%" : metric.unit ? ` ${metric.unit}` : ""}
                      </strong>
                      <span className="weakness-metric-evidence">
                        Personal P{formatNumber(metric.percentile)} · Metric weight {formatWeight(metric.weight)}
                      </span>
                    </li>
                  ))}
                </ul>
                <div className="learning-resources">
                  <h5>Recommended videos</h5>
                  {currentResourcesLoading ? (
                    <p className="empty-note">Finding videos from approved channels…</p>
                  ) : (
                    <ul className="learning-resource-list">
                      {currentResources?.focus_areas
                        .find((resourceArea) => resourceArea.key === area.key)
                        ?.videos.map((video) => (
                          <li key={video.video_id}>
                            <a href={video.url} target="_blank" rel="noreferrer">
                              {video.title}
                            </a>
                            <span>{video.channel_title}</span>
                          </li>
                        ))}
                    </ul>
                  )}
                </div>
              </li>
            ))}
          </ol>
          {currentResourcesError && (
            <p className="form-error" role="alert">{currentResourcesError}</p>
          )}
          {currentResources?.message && (
            <p className="empty-note">{currentResources.message}</p>
          )}
        </>
      ) : (
        <p className="empty-note">
          {data?.message ?? "Sync matches to generate rating-based focus areas."}
        </p>
      )}
    </section>
  );
}
