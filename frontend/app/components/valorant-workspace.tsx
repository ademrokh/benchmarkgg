"use client";

import Image from "next/image";
import { useEffect, useMemo, useState } from "react";
import { apiFetch } from "../../lib/api";
import RatingWeaknessesPanel, { type WeaknessResponse } from "./rating-weaknesses";
import ValorantScoreboardImport from "./valorant-scoreboard-import";

type GameAccount = {
  id: string;
  game: "league" | "valorant";
  riot_id: string;
  game_name: string;
  tag_line: string;
  region: string;
  platform: string;
  verified: boolean;
  created_at: string;
};

type Summary = {
  games: number;
  wins: number;
  losses: number;
  draws: number;
  win_rate: number;
  rounds: number;
  acs: number | null;
  adr: number | null;
  kd_ratio: number;
  kda: number;
  headshot_pct: number | null;
  kast_pct: number | null;
  kill_participation: number | null;
  first_kill_death_ratio: number | null;
  first_kill_share: number | null;
  clutch_rate: number | null;
  acs_stddev: number | null;
  kda_stddev: number;
};

type AgentAggregate = {
  agent: string;
  role: string | null;
  games: number;
  wins: number;
  losses: number;
  win_rate: number;
  acs: number | null;
  kd_ratio: number;
  kda: number;
  adr: number | null;
  headshot_pct: number | null;
};

type MapAggregate = {
  map_name: string;
  games: number;
  wins: number;
  losses: number;
  win_rate: number;
  acs: number | null;
  kd_ratio: number;
  adr: number | null;
  attack_rounds_won: number;
  attack_rounds_played: number;
  attack_win_rate: number | null;
  defense_rounds_won: number;
  defense_rounds_played: number;
  defense_win_rate: number | null;
  side_games: number;
};

type MatchSummary = {
  match_id: string;
  provider: string;
  played_at: string;
  queue: string;
  map_name: string | null;
  agent: string;
  result: string;
  kills: number;
  deaths: number;
  assists: number;
  acs: number | null;
  adr: number | null;
  performance_score: number | null;
  source_format: string | null;
  damage: number | null;
  rounds: number;
  headshot_pct: number;
  first_kills: number | null;
  first_deaths: number | null;
  kast_pct: number | null;
};

type MatchDetails = {
  match_id: string;
  map_name: string;
  queue: string;
  played_at: string;
  duration_ms: number | null;
  patch: string | null;
  teams: {
    team_id: string;
    won: boolean | null;
    rounds_won: number;
    rounds_lost: number;
  }[];
  players: {
    player_name: string;
    tag_line: string | null;
    team_id: string | null;
    agent: string;
    kills: number;
    deaths: number;
    assists: number;
    score: number;
    acs: number | null;
    damage: number;
    adr: number | null;
    headshot_pct: number | null;
  }[];
  rounds: {
    number: number;
    winning_team: string | null;
    winning_side: string | null;
    first_blood: string | null;
    plant_by: string | null;
    defuse_by: string | null;
    kills: { killer: string; victim: string; assistants: string[] }[];
  }[];
};

type ValorantStats = {
  account_id: string;
  source: string;
  data_source_label: string;
  fetched_at: string;
  available_queues: string[];
  summary: Summary;
  by_agent: AgentAggregate[];
  by_map: MapAggregate[];
  matches: MatchSummary[];
};

type RatingMetric = {
  key: string;
  label: string;
  value: number;
  unit: string;
  percentile: number;
  weight: number;
  weighted_percentile: number;
  direction: string;
};

type RatingCategory = {
  label: string;
  score: number;
  weight: number;
  weighted_contribution: number;
  estimated: boolean;
  description: string;
  explanation: string;
  metrics: RatingMetric[];
};

type ValorantRating = {
  account_id: string;
  scope: string;
  overall: number;
  categories: Record<string, RatingCategory>;
  explanation: string;
  formula: string;
  version: string;
  source: string;
  data_source_label: string;
  benchmark_note: string;
  generated_at: string;
};

type SyncResponse = {
  matches_fetched: number;
  matches_stored: number;
  matches_existing: number;
  rating_overall: number | null;
  synced_at: string;
};

type ValorantThumbnailKind = "agents" | "maps";

function thumbnailSlug(name: string): string {
  return name
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

function ValorantThumbnail({ kind, name }: { kind: ValorantThumbnailKind; name: string }) {
  const [unavailable, setUnavailable] = useState(false);
  const dimensions = kind === "maps" ? { width: 48, height: 32 } : { width: 40, height: 40 };
  const src = `/valorant/${kind}/${thumbnailSlug(name)}.png`;

  return (
    <span className={`valorant-thumbnail valorant-thumbnail-${kind}`} aria-hidden="true">
      {unavailable ? (
        <span className="valorant-thumbnail-fallback">{name.trim().charAt(0).toUpperCase() || "?"}</span>
      ) : (
        <Image
          src={src}
          alt=""
          width={dimensions.width}
          height={dimensions.height}
          unoptimized
          onError={() => setUnavailable(true)}
        />
      )}
    </span>
  );
}

function formatNumber(value: number | null | undefined, digits = 1): string {
  return value !== null && value !== undefined && Number.isFinite(value) ? value.toFixed(digits) : "—";
}

function formatDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function formatQueueLabel(queue: string): string {
  const normalized = queue.trim().toLowerCase();
  const knownLabels: Record<string, string> = {
    competitive: "Competitive",
    deathmatch: "Deathmatch",
    ggteam: "Team Deathmatch",
    premier: "Premier",
    spikerush: "Spike Rush",
    swiftplay: "Swiftplay",
    teamdeathmatch: "Team Deathmatch",
    unrated: "Unrated",
  };
  return (
    knownLabels[normalized] ??
    normalized
      .split(/[_-]/)
      .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
      .join(" ")
  );
}

function RadarChart({ categories }: { categories: Record<string, RatingCategory> }) {
  const entries = Object.entries(categories);
  const size = 320;
  const center = 160;
  const radius = 96;
  const angleFor = (index: number) => (Math.PI * 2 * index) / entries.length - Math.PI / 2;
  const point = (index: number, ratio: number) => {
    const angle = angleFor(index);
    return [center + Math.cos(angle) * radius * ratio, center + Math.sin(angle) * radius * ratio];
  };
  const ringPolygon = (ratio: number) =>
    entries.map((_, index) => point(index, ratio).join(",")).join(" ");
  const dataPolygon = entries
    .map(([, category], index) => point(index, Math.max(0, Math.min(100, category.score)) / 100).join(","))
    .join(" ");

  if (entries.length < 3) return null;

  return (
    <svg
      className="radar-svg"
      viewBox={`0 0 ${size} ${size}`}
      role="img"
      aria-label={`Rating radar: ${entries
        .map(([, category]) => `${category.label} ${category.score}`)
        .join(", ")}`}
    >
      {[0.25, 0.5, 0.75, 1].map((ratio) => (
        <polygon
          key={ratio}
          points={ringPolygon(ratio)}
          fill="none"
          stroke="rgba(0, 0, 0, 0.14)"
          strokeWidth="1"
        />
      ))}
      {entries.map(([key], index) => {
        const [x, y] = point(index, 1);
        return <line key={key} x1={center} y1={center} x2={x} y2={y} stroke="rgba(0, 0, 0, 0.12)" strokeWidth="1" />;
      })}
      <polygon points={dataPolygon} fill="rgba(84, 43, 120, 0.24)" stroke="#4d2173" strokeWidth="2" />
      {entries.map(([key, category], index) => {
        const [x, y] = point(index, 1.17);
        const anchor = Math.abs(x - center) < 12 ? "middle" : x > center ? "start" : "end";
        return (
          <g key={key}>
            <circle
              cx={point(index, Math.max(0, Math.min(100, category.score)) / 100)[0]}
              cy={point(index, Math.max(0, Math.min(100, category.score)) / 100)[1]}
              r="3.5"
              fill="#4d2173"
            />
            <text x={x} y={y - 2} textAnchor={anchor} className="radar-label">
              {category.label}
            </text>
            <text x={x} y={y + 12} textAnchor={anchor} className="radar-score">
              {formatNumber(category.score, 0)}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

function ValorantReport({ accountId, refreshKey }: { accountId: string; refreshKey: number }) {
  const [queue, setQueue] = useState("all");
  const [agent, setAgent] = useState("");
  const [mapName, setMapName] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [stats, setStats] = useState<ValorantStats | null>(null);
  const [rating, setRating] = useState<ValorantRating | null>(null);
  const [weaknesses, setWeaknesses] = useState<WeaknessResponse | null>(null);
  const [weaknessError, setWeaknessError] = useState("");
  const [ratingError, setRatingError] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedMatchId, setSelectedMatchId] = useState("");
  const [matchDetails, setMatchDetails] = useState<MatchDetails | null>(null);
  const [matchDetailsLoading, setMatchDetailsLoading] = useState(false);
  const [matchDetailsError, setMatchDetailsError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams();
    params.set("queue", queue);
    if (agent) params.set("agent", agent);
    if (mapName) params.set("map", mapName);
    if (startDate) params.set("start_date", startDate);
    if (endDate) params.set("end_date", endDate);
    const ratingParams = new URLSearchParams();
    ratingParams.set("queue", queue);
    if (startDate) ratingParams.set("start_date", startDate);
    if (endDate) ratingParams.set("end_date", endDate);
    const ratingRequest = apiFetch<ValorantRating>(
      `/valorant/accounts/${accountId}/rating?${ratingParams.toString()}`,
      { signal: controller.signal },
    );
    const weaknessRequest = ratingRequest.then(
      () =>
        apiFetch<WeaknessResponse>(
          `/valorant/accounts/${accountId}/weaknesses?${ratingParams.toString()}`,
          { signal: controller.signal },
        ),
      () =>
        apiFetch<WeaknessResponse>(
          `/valorant/accounts/${accountId}/weaknesses?${ratingParams.toString()}`,
          { signal: controller.signal },
        ),
    );

    Promise.allSettled([
      apiFetch<ValorantStats>(`/valorant/accounts/${accountId}/stats?${params.toString()}`, {
        signal: controller.signal,
      }),
      ratingRequest,
      weaknessRequest,
    ])
      .then(([statsResult, ratingResult, weaknessResult]) => {
        if (controller.signal.aborted) return;
        if (statsResult.status === "fulfilled") {
          setStats(statsResult.value);
          setError("");
        } else {
          setStats(null);
          setError(
            statsResult.reason instanceof Error
              ? statsResult.reason.message
              : "Could not load Valorant statistics.",
          );
        }
        setRating(ratingResult.status === "fulfilled" ? ratingResult.value : null);
        setRatingError(
          ratingResult.status === "rejected" && ratingResult.reason instanceof Error
            ? ratingResult.reason.message
            : "",
        );
        setWeaknesses(weaknessResult.status === "fulfilled" ? weaknessResult.value : null);
        setWeaknessError(
          weaknessResult.status === "rejected" && weaknessResult.reason instanceof Error
            ? weaknessResult.reason.message
            : "",
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [accountId, refreshKey, queue, agent, mapName, startDate, endDate]);

  useEffect(() => {
    if (!selectedMatchId) return;

    const controller = new AbortController();
    apiFetch<MatchDetails>(
      `/valorant/accounts/${accountId}/matches/${encodeURIComponent(selectedMatchId)}/details`,
      { signal: controller.signal },
    )
      .then((details) => {
        if (!controller.signal.aborted) setMatchDetails(details);
      })
      .catch((reason: unknown) => {
        if (controller.signal.aborted) return;
        setMatchDetailsError(
          reason instanceof Error ? reason.message : "Could not load match details.",
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) setMatchDetailsLoading(false);
      });

    return () => controller.abort();
  }, [accountId, selectedMatchId]);

  if (loading) return <p className="workspace-status">Loading Valorant analysis…</p>;
  if (error) {
    return (
      <div className="valorant-report">
        <p className="form-error" role="alert">{error}</p>
        <RatingWeaknessesPanel data={weaknesses} error={weaknessError} />
      </div>
    );
  }
  if (!stats) return <RatingWeaknessesPanel data={weaknesses} error={weaknessError} />;

  const summary = stats.summary;
  const categoryEntries = rating ? Object.entries(rating.categories) : [];
  const maxAgentGames = Math.max(...stats.by_agent.map((item) => item.games), 1);
  const ingameScreenshotsOnly =
    stats.source === "screenshot" &&
    stats.matches.length > 0 &&
    stats.matches.every((match) => match.source_format === "ingame");

  return (
    <div className="valorant-report">
      <div className="report-toolbar">
        <div>
          <p className="eyebrow"><span className="status-dot" /> VALORANT PERFORMANCE</p>
          <h2>Your read on the game.</h2>
        </div>
        <div className="filter-row">
          <label className="filter-field">
            <span>QUEUE</span>
            <select value={queue} onChange={(event) => setQueue(event.target.value)}>
              <option value="all">All queues</option>
              {stats.available_queues.map((availableQueue) => (
                <option key={availableQueue} value={availableQueue}>
                  {formatQueueLabel(availableQueue)}
                </option>
              ))}
            </select>
          </label>
          <label className="filter-field">
            <span>AGENT</span>
            <select
              value={agent}
              onChange={(event) => {
                setAgent(event.target.value);
                setMapName("");
              }}
            >
              <option value="">All agents</option>
              {stats.by_agent.map((item) => (
                <option key={item.agent} value={item.agent}>
                  {item.agent}
                </option>
              ))}
            </select>
          </label>
          <label className="filter-field">
            <span>MAP</span>
            <select value={mapName} onChange={(event) => setMapName(event.target.value)}>
              <option value="">All maps</option>
              {stats.by_map.map((item) => (
                <option key={item.map_name} value={item.map_name}>
                  {item.map_name}
                </option>
              ))}
            </select>
          </label>
          <label className="filter-field">
            <span>FROM</span>
            <input
              type="date"
              value={startDate}
              max={endDate || undefined}
              onChange={(event) => setStartDate(event.target.value)}
            />
          </label>
          <label className="filter-field">
            <span>TO</span>
            <input
              type="date"
              value={endDate}
              min={startDate || undefined}
              onChange={(event) => setEndDate(event.target.value)}
            />
          </label>
        </div>
      </div>

      <p className="source-note">
        <strong>Data source:</strong> {stats.data_source_label}
        {rating ? `. Personal baseline: ${rating.benchmark_note}` : ""}
      </p>

      <div className="report-grid">
        {rating ? <section className="panel rating-panel" aria-labelledby="rating-heading">
          <div className="panel-heading">
            <div>
              <p className="panel-kicker">EXPLAINABLE RATING · {rating.version.toUpperCase()}</p>
              <h3 id="rating-heading">Performance profile</h3>
            </div>
            <div className="overall-score">
              <span>{formatNumber(rating.overall, 0)}</span>
              <small>/ 100</small>
            </div>
          </div>
          <RadarChart categories={rating.categories} />
          <p className="rating-explanation">{rating.explanation}</p>
          <p className="rating-formula">{rating.formula}</p>
        </section> : (
          <section className="panel rating-panel" aria-label="Rating unavailable">
            <p className="panel-kicker">RATING UNAVAILABLE</p>
            <p>
              {ratingError.includes("No provider-backed Valorant metrics")
                ? "Screenshot-imported matches do not contain enough measured metrics to calculate a fair rating."
                : ratingError || "A rating is not available for this account yet."}
            </p>
          </section>
        )}

        <section className="panel summary-panel" aria-labelledby="summary-heading">
          <div className="panel-heading">
            <div>
              <p className="panel-kicker">RECENT FORM</p>
              <h3 id="summary-heading">Summary</h3>
            </div>
            <span className="sample-pill">{summary.games} matches</span>
          </div>
          <div className="metric-grid">
            <div><span>ACS</span><strong>{ingameScreenshotsOnly ? "—" : formatNumber(summary.acs, 0)}</strong></div>
            <div><span>ADR</span><strong>{ingameScreenshotsOnly ? "—" : formatNumber(summary.adr, 0)}</strong></div>
            <div><span>K/D</span><strong>{formatNumber(summary.kd_ratio, 2)}</strong></div>
            <div><span>WIN RATE</span><strong>{formatNumber(summary.win_rate, 0)}%</strong></div>
            <div><span>KAST</span><strong>{summary.kast_pct === null ? "—" : `${formatNumber(summary.kast_pct, 0)}%`}</strong></div>
            <div><span>HEADSHOT</span><strong>{summary.headshot_pct === null ? "—" : `${formatNumber(summary.headshot_pct, 0)}%`}</strong></div>
            <div><span>FIRST K/D</span><strong>{summary.first_kill_death_ratio === null ? "—" : formatNumber(summary.first_kill_death_ratio, 2)}</strong></div>
            <div><span>KILL PART.</span><strong>{summary.kill_participation === null ? "—" : `${formatNumber(summary.kill_participation, 0)}%`}</strong></div>
          </div>
          <p className="panel-footnote">
            {summary.wins}W · {summary.losses}L{summary.draws ? ` · ${summary.draws}D` : ""} across {summary.rounds} rounds
          </p>
        </section>
      </div>

      <RatingWeaknessesPanel data={weaknesses} error={weaknessError} />

      {rating && <section className="panel" aria-labelledby="categories-heading">
        <div className="panel-heading">
          <div>
            <p className="panel-kicker">TRANSPARENT WEIGHTS</p>
            <h3 id="categories-heading">What drives each score</h3>
          </div>
        </div>
        <div className="category-grid">
          {categoryEntries.map(([key, category]) => (
            <article className="category-card" key={key}>
              <div className="category-head">
                <h4>{category.label}</h4>
                <div className="category-score">
                  <strong>{formatNumber(category.score, 0)}</strong>
                  <span>weight {Math.round(category.weight * 100)}%</span>
                </div>
              </div>
              <p className="category-description">{category.description}</p>
              {category.estimated && <span className="estimate-badge">Estimated category</span>}
              <ul className="metric-list">
                {category.metrics.map((metric) => (
                  <li key={metric.key}>
                    <span className="metric-name">{metric.label}</span>
                    <span className="metric-value">
                      {formatNumber(metric.value, 2)}
                      {metric.unit === "%" ? "%" : metric.unit === "ACS" || metric.unit === "ADR" ? ` ${metric.unit}` : ""}
                    </span>
                    <span className="metric-percentile">Personal P{formatNumber(metric.percentile, 0)}</span>
                  </li>
                ))}
              </ul>
              <p className="category-explanation">{category.explanation}</p>
            </article>
          ))}
        </div>
      </section>}

      <div className="report-grid">
        <section className="panel" aria-labelledby="maps-heading">
          <div className="panel-heading">
            <div>
              <p className="panel-kicker">MAP POOL</p>
              <h3 id="maps-heading">Map statistics</h3>
            </div>
          </div>
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Map</th>
                  <th>Games</th>
                  <th>W–L</th>
                  <th>Win %</th>
                  <th>Attack W/R · %</th>
                  <th>Defense W/R · %</th>
                  <th>Side data</th>
                  <th>ACS</th>
                  <th>K/D</th>
                  <th>ADR</th>
                </tr>
              </thead>
              <tbody>
                {stats.by_map.map((item) => (
                  <tr key={item.map_name}>
                    <td>
                      <span className="valorant-item-identity">
                        <ValorantThumbnail kind="maps" name={item.map_name} />
                        <strong>{item.map_name}</strong>
                      </span>
                    </td>
                    <td>{item.games}</td>
                    <td>{item.wins}–{item.losses}</td>
                    <td>{formatNumber(item.win_rate, 0)}%</td>
                    <td>
                      {item.attack_win_rate === null
                        ? "—"
                        : `${item.attack_rounds_won}/${item.attack_rounds_played} · ${formatNumber(item.attack_win_rate, 0)}%`}
                    </td>
                    <td>
                      {item.defense_win_rate === null
                        ? "—"
                        : `${item.defense_rounds_won}/${item.defense_rounds_played} · ${formatNumber(item.defense_win_rate, 0)}%`}
                    </td>
                    <td>{item.side_games}/{item.games} matches</td>
                    <td>{formatNumber(item.acs, 0)}</td>
                    <td>{formatNumber(item.kd_ratio, 2)}</td>
                    <td>{formatNumber(item.adr, 0)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <section className="panel" aria-labelledby="agents-heading">
          <div className="panel-heading">
            <div>
              <p className="panel-kicker">AGENT POOL</p>
              <h3 id="agents-heading">Agent statistics</h3>
            </div>
          </div>
          <div className="agent-list">
            {stats.by_agent.slice(0, 8).map((item) => (
              <div className="agent-row" key={item.agent}>
                <ValorantThumbnail kind="agents" name={item.agent} />
                <div className="agent-identity">
                  <strong>{item.agent}</strong>
                  <span>{item.role ?? "Unknown role"} · {item.games} games</span>
                </div>
                <div className="agent-bar" aria-hidden="true">
                  <span style={{ width: `${Math.round((item.games / maxAgentGames) * 100)}%` }} />
                </div>
                <div className="agent-stats">
                  <span>{formatNumber(item.win_rate, 0)}% WR</span>
                  <span>{formatNumber(item.acs, 0)} ACS</span>
                  <span>{formatNumber(item.kd_ratio, 2)} K/D</span>
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>

      <section className="panel" aria-labelledby="matches-heading">
        <div className="panel-heading">
          <div>
            <p className="panel-kicker">MATCH LOG</p>
            <h3 id="matches-heading">Recent matches</h3>
          </div>
          <span className="sample-pill">{stats.matches.length} shown</span>
        </div>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Map</th>
                <th>Agent</th>
                <th>Result</th>
                <th>K / D / A</th>
                <th>ACS</th>
                <th>Perf. score</th>
                <th>ADR</th>
                <th>KAST</th>
                <th>HS %</th>
                <th>FK / FD</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {stats.matches.slice(0, 15).map((match) => (
                <tr key={match.match_id}>
                  <td>{formatDate(match.played_at)}</td>
                  <td>
                    <span className="valorant-item-identity">
                      <ValorantThumbnail kind="maps" name={match.map_name ?? "Unknown"} />
                      {match.map_name ?? "Unknown"}
                    </span>
                  </td>
                  <td>
                    <span className="valorant-item-identity">
                      <ValorantThumbnail kind="agents" name={match.agent} />
                      {match.agent}
                    </span>
                  </td>
                  <td>
                    <span className={`result-pill result-${match.result}`}>{match.result}</span>
                  </td>
                  <td>{match.kills} / {match.deaths} / {match.assists}</td>
                  <td>{formatNumber(match.acs, 0)}</td>
                  <td>{formatNumber(match.performance_score, 0)}</td>
                  <td>{formatNumber(match.adr, 0)}</td>
                  <td>{match.kast_pct === null ? "—" : `${formatNumber(match.kast_pct, 0)}%`}</td>
                  <td>{match.headshot_pct === null ? "—" : `${formatNumber(match.headshot_pct, 0)}%`}</td>
                  <td>{formatNumber(match.first_kills, 0)} / {formatNumber(match.first_deaths, 0)}</td>
                  <td>
                    {match.provider === "henrik" ? (
                      <button
                        className="button button-secondary match-details-button"
                        type="button"
                        onClick={() => {
                          if (selectedMatchId === match.match_id) {
                            setSelectedMatchId("");
                            setMatchDetailsLoading(false);
                            return;
                          }
                          setMatchDetails(null);
                          setMatchDetailsError("");
                          setMatchDetailsLoading(true);
                          setSelectedMatchId(match.match_id);
                        }}
                      >
                        {selectedMatchId === match.match_id ? "Hide" : "Details"}
                      </button>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {selectedMatchId && (
          <div className="valorant-match-details" aria-live="polite">
            <div className="match-details-heading">
              <div>
                <p className="panel-kicker">MATCH DETAILS</p>
                <h4>
                  {matchDetails?.map_name ??
                    stats.matches.find((match) => match.match_id === selectedMatchId)?.map_name ??
                    "Match"}
                  {" · "}
                  {matchDetails?.queue ??
                    stats.matches.find((match) => match.match_id === selectedMatchId)?.queue}
                </h4>
              </div>
              <button
                className="button button-secondary match-details-button"
                type="button"
                onClick={() => {
                  setSelectedMatchId("");
                  setMatchDetailsLoading(false);
                }}
              >
                Close
              </button>
            </div>
            {matchDetailsLoading && <p className="workspace-status">Loading match details…</p>}
            {matchDetailsError && <p className="form-error" role="alert">{matchDetailsError}</p>}
            {matchDetails && (
              <>
                <div className="match-team-scores">
                  {matchDetails.teams.map((team) => (
                    <div className="match-team-score" key={team.team_id}>
                      <span>
                        {team.team_id}
                        {team.won === null ? "" : team.won ? " · Win" : " · Loss"}
                      </span>
                      <strong>{team.rounds_won} rounds</strong>
                    </div>
                  ))}
                  <span className="match-details-meta">
                    {formatDate(matchDetails.played_at)}
                    {matchDetails.patch ? ` · Patch ${matchDetails.patch}` : ""}
                  </span>
                </div>
                <div className="table-scroll">
                  <table className="data-table match-player-table">
                    <thead>
                      <tr>
                        <th>Player</th>
                        <th>Team</th>
                        <th>Agent</th>
                        <th>K / D / A</th>
                        <th>ACS</th>
                        <th>ADR</th>
                        <th>HS %</th>
                      </tr>
                    </thead>
                    <tbody>
                      {matchDetails.players.map((player, index) => (
                        <tr key={`${player.player_name}-${player.tag_line ?? ""}-${index}`}>
                          <td>{player.tag_line ? `${player.player_name}#${player.tag_line}` : player.player_name}</td>
                          <td>{player.team_id ?? "—"}</td>
                          <td>{player.agent}</td>
                          <td>{player.kills} / {player.deaths} / {player.assists}</td>
                          <td>{formatNumber(player.acs, 0)}</td>
                          <td>{formatNumber(player.adr, 0)}</td>
                          <td>{player.headshot_pct === null ? "—" : `${formatNumber(player.headshot_pct, 0)}%`}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <div className="match-round-list">
                  <h5>Round timeline</h5>
                  {matchDetails.rounds.length === 0 ? (
                    <p className="match-details-meta">Round-by-round details are unavailable.</p>
                  ) : (
                    <ol>
                      {matchDetails.rounds.map((round) => (
                        <li key={round.number}>
                          <strong>Round {round.number}</strong>
                          <span>
                            {round.winning_team
                              ? `${round.winning_team} won${round.winning_side ? ` · ${round.winning_side}` : ""}`
                              : "Result unavailable"}
                          </span>
                          {round.first_blood && <span>First blood: {round.first_blood}</span>}
                          {round.plant_by && <span>Spike planted by {round.plant_by}</span>}
                          {round.defuse_by && <span>Spike defused by {round.defuse_by}</span>}
                          {round.kills.map((kill, index) => (
                            <span key={`${kill.killer}-${kill.victim}-${index}`}>
                              {kill.killer} eliminated {kill.victim}
                              {kill.assistants.length > 0
                                ? ` (assisted by ${kill.assistants.join(", ")})`
                                : ""}
                            </span>
                          ))}
                        </li>
                      ))}
                    </ol>
                  )}
                </div>
              </>
            )}
          </div>
        )}
      </section>
    </div>
  );
}

export default function ValorantWorkspace() {
  const [accounts, setAccounts] = useState<GameAccount[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [loadingAccounts, setLoadingAccounts] = useState(true);
  const [riotId, setRiotId] = useState("");
  const [region, setRegion] = useState("eu");
  const [platform, setPlatform] = useState("pc");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [syncMessage, setSyncMessage] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  function loadAccounts(preferredId?: string) {
    return apiFetch<GameAccount[]>("/accounts?game=valorant")
      .then((data) => {
        setAccounts(data);
        setSelectedId((current) => {
          if (preferredId && data.some((item) => item.id === preferredId)) return preferredId;
          if (current && data.some((item) => item.id === current)) return current;
          return data[0]?.id ?? "";
        });
        setError("");
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Could not load linked accounts.");
      })
      .finally(() => setLoadingAccounts(false));
  }

  useEffect(() => {
    void loadAccounts();
  }, []);

  const selectedAccount = useMemo(
    () => accounts.find((item) => item.id === selectedId) ?? null,
    [accounts, selectedId],
  );

  async function linkAccount(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setSyncMessage("");
    try {
      const created = await apiFetch<GameAccount>("/accounts", {
        method: "POST",
        body: JSON.stringify({ game: "valorant", riot_id: riotId, region, platform }),
      });
      setRiotId("");
      await loadAccounts(created.id);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not link that Riot ID.");
    } finally {
      setBusy(false);
    }
  }

  async function removeAccount(accountId: string) {
    setBusy(true);
    setError("");
    setSyncMessage("");
    try {
      await apiFetch<void>(`/accounts/${accountId}`, { method: "DELETE" });
      await loadAccounts();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not remove that linked account.");
    } finally {
      setBusy(false);
    }
  }

  async function syncAccount(accountId: string) {
    setBusy(true);
    setError("");
    setSyncMessage("");
    try {
      const result = await apiFetch<SyncResponse>(`/valorant/accounts/${accountId}/sync`, {
        method: "POST",
        body: JSON.stringify({ queue: "all", limit: 20 }),
      });
      setSyncMessage(
        result.matches_fetched === 0
          ? "Sync completed, but HenrikDev returned no recent matches for this account."
          : `Synced ${result.matches_fetched} matches (${result.matches_stored} new, ${result.matches_existing} already stored).`,
      );
      setRefreshKey((value) => value + 1);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not sync this Riot ID right now.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="workspace">
      <section className="panel accounts-panel" aria-labelledby="accounts-heading">
        <div className="panel-heading">
          <div>
            <p className="panel-kicker">LINKED ACCOUNTS</p>
            <h3 id="accounts-heading">Riot ID linking</h3>
          </div>
        </div>
        <form className="link-form" onSubmit={linkAccount}>
          <label className="form-field">
            <span>Riot ID</span>
            <input
              value={riotId}
              onChange={(event) => setRiotId(event.target.value)}
              placeholder="PlayerName#TAG"
              required
              minLength={3}
              maxLength={64}
            />
          </label>
          <label className="form-field">
            <span>Region</span>
            <select value={region} onChange={(event) => setRegion(event.target.value)}>
              <option value="eu">EU</option>
              <option value="na">NA</option>
              <option value="ap">AP</option>
              <option value="kr">KR</option>
              <option value="br">BR</option>
              <option value="latam">LATAM</option>
            </select>
          </label>
          <label className="form-field">
            <span>Platform</span>
            <select value={platform} onChange={(event) => setPlatform(event.target.value)}>
              <option value="pc">PC</option>
              <option value="console">Console</option>
            </select>
          </label>
          <button className="button button-purple" type="submit" disabled={busy}>
            Link Valorant account
          </button>
        </form>
        <p className="panel-footnote">
          Valorant match history is read from HenrikDev. Sync collects the 20 most recent matches across all game
          modes available from the provider.
        </p>

        {error && <p className="form-error" role="alert">{error}</p>}
        {syncMessage && <p className="sync-note" role="status">{syncMessage}</p>}

        {loadingAccounts ? (
          <p className="workspace-status">Loading linked accounts…</p>
        ) : accounts.length === 0 ? (
          <p className="empty-note">No Valorant Riot ID linked yet. Add one above to start.</p>
        ) : (
          <ul className="account-list">
            {accounts.map((account) => (
              <li key={account.id} className={account.id === selectedId ? "account-item active" : "account-item"}>
                <button className="account-select" type="button" onClick={() => setSelectedId(account.id)}>
                  <strong>{account.riot_id}</strong>
                  <span>
                    {account.region.toUpperCase()} · {account.platform.toUpperCase()} ·{" "}
                    {account.verified ? "Verified" : "Public profile"}
                  </span>
                </button>
                <div className="account-actions">
                  <button
                    className="button button-green small-button"
                    type="button"
                    disabled={busy}
                    onClick={() => syncAccount(account.id)}
                  >
                    {busy ? "Working…" : "Sync"}
                  </button>
                  <button
                    className="text-button danger-button"
                    type="button"
                    disabled={busy}
                    onClick={() => removeAccount(account.id)}
                  >
                    Remove
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {selectedAccount && (
        <ValorantScoreboardImport
          key={selectedAccount.id}
          accountId={selectedAccount.id}
          onImported={() => setRefreshKey((value) => value + 1)}
        />
      )}

      {selectedAccount ? (
        <ValorantReport accountId={selectedAccount.id} refreshKey={refreshKey} />
      ) : (
        <section className="panel empty-state">
          <p className="panel-kicker">START HERE</p>
          <h2>Link a Riot ID to see your Valorant profile.</h2>
          <p>
            We read public match history through HenrikDev and explain each rating category with the metrics behind it.
          </p>
        </section>
      )}
    </div>
  );
}
