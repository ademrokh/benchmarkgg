"use client";

import { useEffect, useRef, useState } from "react";
import { apiFetch } from "../../lib/api";

type ScoreboardAnalysis = {
  match_id: string;
  summary: string;
  strengths: string[];
  focus_areas: string[];
  next_steps: string[];
};

type SavedScoreboardMatch = {
  match_id: string;
  played_at: string;
  queue: string;
  map_name: string;
  agent: string;
  result: "win" | "loss" | "draw";
  source_format: "ingame" | "tracker_gg";
  kills: number | null;
  deaths: number | null;
  assists: number | null;
};

type AnalysisProps = {
  accountId: string;
  matchId: string;
};

type SavedScoreboardsProps = {
  accountId: string;
  onEdit: (matchId: string) => void;
  disabled: boolean;
};

function formatPlayedAt(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Unknown date" : date.toLocaleString();
}

function ScoreboardAnalysisPanel({ accountId, matchId }: AnalysisProps) {
  const controller = useRef<AbortController | null>(null);
  const [analysis, setAnalysis] = useState<ScoreboardAnalysis | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => () => controller.current?.abort(), []);

  async function generateAnalysis() {
    controller.current?.abort();
    const requestController = new AbortController();
    controller.current = requestController;
    setLoading(true);
    setError("");
    setAnalysis(null);
    try {
      const result = await apiFetch<ScoreboardAnalysis>(
        `/valorant/accounts/${accountId}/scoreboard/${matchId}/analysis`,
        { method: "POST", signal: requestController.signal },
      );
      if (!requestController.signal.aborted) setAnalysis(result);
    } catch (reason) {
      if (!requestController.signal.aborted) {
        setError(reason instanceof Error ? reason.message : "Could not generate the scoreboard analysis.");
      }
    } finally {
      if (controller.current === requestController) {
        controller.current = null;
        setLoading(false);
      }
    }
  }

  return (
    <div className="scoreboard-analysis-control">
      <button
        className="button button-purple small-button"
        type="button"
        disabled={loading}
        aria-label="Analyze this saved scoreboard"
        onClick={generateAnalysis}
      >
        {loading ? "Analyzing…" : analysis ? "Analyze again" : "Analyze"}
      </button>
      {error && <p className="form-error" role="alert">{error}</p>}
      {analysis && (
        <section className="scoreboard-analysis-result" aria-live="polite">
          <p>{analysis.summary}</p>
          <div className="scoreboard-analysis-grid">
            {analysis.strengths.length > 0 && (
              <div>
                <h5>Strengths</h5>
                <ul>
                  {analysis.strengths.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}
                </ul>
              </div>
            )}
            <div>
              <h5>Focus areas</h5>
              <ul>
                {analysis.focus_areas.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}
              </ul>
            </div>
            <div>
              <h5>Next steps</h5>
              <ul>
                {analysis.next_steps.map((item, index) => <li key={`${index}-${item}`}>{item}</li>)}
              </ul>
            </div>
          </div>
        </section>
      )}
    </div>
  );
}

export function SavedScoreboardsPanel({
  accountId,
  onEdit,
  disabled,
}: SavedScoreboardsProps) {
  const [matches, setMatches] = useState<SavedScoreboardMatch[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const requestController = new AbortController();
    apiFetch<SavedScoreboardMatch[]>(
      `/valorant/accounts/${accountId}/scoreboards`,
      { signal: requestController.signal },
    )
      .then((result) => {
        if (!requestController.signal.aborted) setMatches(result);
      })
      .catch((reason: unknown) => {
        if (!requestController.signal.aborted) {
          setError(reason instanceof Error ? reason.message : "Could not load saved scoreboards.");
        }
      })
      .finally(() => {
        if (!requestController.signal.aborted) setLoading(false);
      });

    return () => requestController.abort();
  }, [accountId]);

  return (
    <section className="panel saved-scoreboards-panel" aria-labelledby="saved-scoreboards-heading">
      <div className="panel-heading">
        <div>
          <p className="panel-kicker">YOUR MANUAL IMPORTS</p>
          <h3 id="saved-scoreboards-heading">Saved scoreboard matches</h3>
        </div>
        <span className="sample-pill">{matches.length} saved</span>
      </div>
      {loading ? (
        <p className="empty-note">Loading saved scoreboards…</p>
      ) : error ? (
        <p className="form-error" role="alert">{error}</p>
      ) : matches.length === 0 ? (
        <p className="empty-note">Confirmed screenshot matches will appear here so you can analyze them later.</p>
      ) : (
        <ul className="saved-scoreboard-list">
          {matches.map((match) => (
            <li className="saved-scoreboard-card" key={match.match_id}>
              <div className="saved-scoreboard-details">
                <strong>{match.map_name} · {match.agent}</strong>
                <span>{formatPlayedAt(match.played_at)} · {match.queue} · {match.source_format === "ingame" ? "In-game" : "Tracker.gg"}</span>
                <span>
                  <span className={`result-pill result-${match.result}`}>{match.result}</span>
                  {" · "}
                  {match.kills ?? "—"} / {match.deaths ?? "—"} / {match.assists ?? "—"} K / D / A
                </span>
              </div>
              <div className="saved-scoreboard-actions">
                <button
                  className="button small-button"
                  type="button"
                  disabled={disabled}
                  onClick={() => onEdit(match.match_id)}
                >
                  Edit
                </button>
                <ScoreboardAnalysisPanel accountId={accountId} matchId={match.match_id} />
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
