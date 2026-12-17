"use client";

import Image from "next/image";
import { useEffect, useMemo, useState } from "react";
import { apiFetch } from "../../lib/api";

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

type RankedEntry = {
  queue_type: string;
  tier: string;
  rank: string;
  league_points: number;
  wins: number;
  losses: number;
};

type LeagueProfile = {
  game_name: string;
  tag_line: string;
  region: string | null;
  summoner_level: number | null;
  profile_icon_id: number | null;
  profile_icon_url: string | null;
  ranked: Record<string, RankedEntry>;
  ddragon_version: string | null;
};

type LeagueSummary = {
  games: number;
  wins: number;
  losses: number;
  win_rate: number;
  kills: number;
  deaths: number;
  assists: number;
  avg_kills: number;
  avg_deaths: number;
  avg_assists: number;
  kda: number;
  kd_ratio: number;
  total_damage: number;
  damage_per_game: number;
  damage_per_min: number;
  damage_share: number;
  cs_total: number;
  cs_per_game: number;
  cs_per_min: number;
  vision_score: number;
  vision_score_per_min: number;
  gold_per_game: number;
  gold_per_min: number;
  kill_participation: number;
  avg_game_minutes: number;
  damage_per_min_stddev: number;
  kda_stddev: number;
};

type ChampionAggregate = {
  champion: string;
  champion_id: string | null;
  champion_key: string | null;
  champion_icon: string | null;
  games: number;
  wins: number;
  losses: number;
  win_rate: number;
  kills: number;
  deaths: number;
  assists: number;
  kda: number;
  kd_ratio: number;
  cs_per_min: number;
  cs_per_game: number;
  damage_per_min: number;
  damage_per_game: number;
  vision_score: number;
  vision_score_per_min: number;
  kill_participation: number;
  gold_per_min: number;
  primary_role: string | null;
};

type RoleAggregate = {
  role: string;
  label: string;
  games: number;
  wins: number;
  losses: number;
  win_rate: number;
  kills: number;
  deaths: number;
  assists: number;
  kda: number;
  cs_per_min: number;
  damage_per_min: number;
  vision_score: number;
  vision_score_per_min: number;
  kill_participation: number;
  gold_per_min: number;
};

type MatchupAggregate = {
  opponent: string;
  opponent_id: string | null;
  opponent_key: string | null;
  opponent_icon: string | null;
  role: string;
  role_label: string;
  games: number;
  wins: number;
  losses: number;
  win_rate: number;
  kda: number;
};

type Insight = {
  key: string;
  label: string;
  status: string;
  value: number;
  unit: string;
  target: number;
  progress: number;
  message: string;
  advice: string;
};

type Goal = {
  key: string;
  label: string;
  current: number;
  target: number;
  unit: string;
  action: string;
};

type LeagueMatchSummary = {
  match_id: string;
  played_at: string;
  queue: string;
  queue_label: string;
  champion: string;
  champion_id: string | null;
  champion_key: string | null;
  champion_icon: string | null;
  role: string;
  role_label: string;
  opponent: string | null;
  opponent_id: string | null;
  opponent_key: string | null;
  opponent_icon: string | null;
  result: string;
  kills: number;
  deaths: number;
  assists: number;
  kda: number;
  cs: number;
  cs_per_min: number;
  damage: number;
  damage_per_min: number;
  damage_share: number;
  vision_score: number;
  vision_score_per_min: number;
  kill_participation: number;
  gold_earned: number;
  gold_per_min: number;
  duration_seconds: number;
};

type LeagueStats = {
  account_id: string;
  source: string;
  data_source_label: string;
  fetched_at: string;
  profile: LeagueProfile | null;
  summary: LeagueSummary;
  by_champion: ChampionAggregate[];
  most_played_champions: ChampionAggregate[];
  highest_winrate_champions: ChampionAggregate[];
  lowest_winrate_champions: ChampionAggregate[];
  by_role: RoleAggregate[];
  matchups: MatchupAggregate[];
  matchups_by_role: Record<string, MatchupAggregate[]>;
  best_matchup_by_role: Record<string, MatchupAggregate | undefined>;
  worst_matchup_by_role: Record<string, MatchupAggregate | undefined>;
  insights: Insight[];
  strengths: Insight[];
  focus_areas: Insight[];
  improvement_plan: Goal[];
  matches: LeagueMatchSummary[];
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

type LeagueRating = {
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
  account_id: string;
  source: string;
  profile_game_name: string;
  profile_tag_line: string;
  queue: string;
  matches_fetched: number;
  matches_stored: number;
  matches_existing: number;
  rating_overall: number | null;
  summoner_level: number | null;
  profile_icon_id: number | null;
  ranked: Record<string, RankedEntry>;
  synced_at: string;
};

const ROLE_LABELS: Record<string, string> = {
  TOP: "Top",
  JUNGLE: "Jungle",
  MIDDLE: "Mid",
  BOTTOM: "ADC",
  UTILITY: "Support",
  OTHER: "Other",
};

const QUEUE_LABELS: Record<string, string> = {
  all: "All queues",
  ranked_solo: "Ranked Solo/Duo",
  ranked_flex: "Ranked Flex",
  normal: "Normal",
  aram: "ARAM",
  clash: "Clash",
  arena: "Arena",
  urf: "URF",
  other: "Other",
};

const SYNC_QUEUES: Array<{ value: string; label: string }> = [
  { value: "all", label: "All queues" },
  { value: "ranked_solo", label: "Ranked Solo/Duo" },
  { value: "ranked_flex", label: "Ranked Flex" },
  { value: "normal", label: "Normal" },
  { value: "aram", label: "ARAM" },
];

const FILTER_QUEUES: Array<{ value: string; label: string }> = [
  { value: "all", label: "All stored queues" },
  { value: "ranked_solo", label: "Ranked Solo/Duo" },
  { value: "ranked_flex", label: "Ranked Flex" },
  { value: "normal", label: "Normal" },
  { value: "aram", label: "ARAM" },
  { value: "arena", label: "Arena" },
  { value: "clash", label: "Clash" },
];

const LEAGUE_REGIONS: Array<{ value: string; label: string }> = [
  { value: "euw", label: "EU West" },
  { value: "eune", label: "EU Nordic & East" },
  { value: "na", label: "North America" },
  { value: "kr", label: "Korea" },
  { value: "br", label: "Brazil" },
  { value: "lan", label: "Latin America North" },
  { value: "las", label: "Latin America South" },
  { value: "tr", label: "Turkey" },
  { value: "ru", label: "Russia" },
  { value: "jp", label: "Japan" },
  { value: "oc", label: "Oceania" },
  { value: "me", label: "Middle East" },
];

function formatNumber(value: number, digits = 1): string {
  return Number.isFinite(value) ? value.toFixed(digits) : "—";
}

function formatDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
}

function roleLabel(role: string | null | undefined): string {
  if (!role) return "Other";
  return ROLE_LABELS[role.toUpperCase()] ?? role;
}

function queueLabel(queue: string): string {
  return QUEUE_LABELS[queue] ?? queue.replace(/_/g, " ").replace(/^\w/, (char) => char.toUpperCase());
}

function formatInsightValue(value: number, unit: string): string {
  if (unit === "%") return `${formatNumber(value, 0)}%`;
  if (unit === "KDA" || unit === "ratio") return formatNumber(value, 2);
  if (unit === "CS/M" || unit === "VS/M") return `${formatNumber(value, 2)} ${unit}`;
  if (unit === "deaths") return `${formatNumber(value, 1)} / game`;
  if (unit === "DPM") return `${formatNumber(value, 0)} DPM`;
  return `${formatNumber(value, 1)} ${unit}`.trim();
}

function Avatar({
  src,
  name,
  size = 36,
}: {
  src: string | null | undefined;
  name: string;
  size?: number;
}) {
  const [failed, setFailed] = useState(false);
  const dimension = { width: size, height: size };

  if (!src || failed) {
    return (
      <span className="avatar avatar-fallback" style={dimension} aria-hidden="true">
        {name.slice(0, 1).toUpperCase() || "?"}
      </span>
    );
  }

  return (
    <Image
      className="avatar avatar-image"
      src={src}
      alt=""
      width={size}
      height={size}
      unoptimized
      style={dimension}
      onError={() => setFailed(true)}
    />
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
      aria-label={`League rating radar: ${entries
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
        const [dotX, dotY] = point(index, Math.max(0, Math.min(100, category.score)) / 100);
        return (
          <g key={key}>
            <circle cx={dotX} cy={dotY} r="3.5" fill="#4d2173" />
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

function ChampionRankList({ items }: { items: ChampionAggregate[] }) {
  if (items.length === 0) {
    return <p className="empty-note">Not enough champion data yet.</p>;
  }

  return (
    <div className="champion-rank-list">
      {items.map((item, index) => (
        <div className="champion-rank-row" key={item.champion}>
          <span className="rank-index">{index + 1}</span>
          <Avatar src={item.champion_icon} name={item.champion} size={34} />
          <div className="champion-rank-copy">
            <strong>{item.champion}</strong>
            <span>
              {item.games} games · {item.wins}W–{item.losses}L · {formatNumber(item.kda, 2)} KDA
            </span>
          </div>
          <div className="champion-rank-rate">
            <strong>{formatNumber(item.win_rate, 0)}%</strong>
            <span>win rate</span>
          </div>
        </div>
      ))}
    </div>
  );
}

function InsightCard({ insight }: { insight: Insight }) {
  return (
    <article className={`insight-card insight-${insight.status}`}>
      <div className="insight-head">
        <strong>{insight.label}</strong>
        <span>{formatInsightValue(insight.value, insight.unit)}</span>
      </div>
      <p>{insight.message}</p>
      <p className="insight-advice">{insight.advice}</p>
    </article>
  );
}

function LeagueReport({ accountId, refreshKey }: { accountId: string; refreshKey: number }) {
  const [queue, setQueue] = useState("all");
  const [role, setRole] = useState("");
  const [champion, setChampion] = useState("");
  const [stats, setStats] = useState<LeagueStats | null>(null);
  const [rating, setRating] = useState<LeagueRating | null>(null);
  const [championOptions, setChampionOptions] = useState<ChampionAggregate[]>([]);
  const [roleOptions, setRoleOptions] = useState<RoleAggregate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams();
    params.set("queue", queue);
    if (role) params.set("role", role);
    if (champion) params.set("champion", champion);
    const ratingParams = new URLSearchParams();
    ratingParams.set("queue", queue);

    Promise.all([
      apiFetch<LeagueStats>(`/league/accounts/${accountId}/stats?${params.toString()}`, {
        signal: controller.signal,
      }),
      apiFetch<LeagueRating>(`/league/accounts/${accountId}/rating?${ratingParams.toString()}`, {
        signal: controller.signal,
      }),
    ])
      .then(([statsData, ratingData]) => {
        setStats(statsData);
        setRating(ratingData);
        setError("");
        if (!role && !champion) {
          setChampionOptions(statsData.by_champion);
          setRoleOptions(statsData.by_role);
        }
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setStats(null);
        setRating(null);
        setError(err instanceof Error ? err.message : "Could not load League of Legends analysis.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [accountId, refreshKey, queue, role, champion]);

  function prepareFilterChange() {
    setLoading(true);
    setError("");
  }

  function clearFilters() {
    prepareFilterChange();
    setQueue("all");
    setRole("");
    setChampion("");
  }

  function changeQueue(nextQueue: string) {
    prepareFilterChange();
    setQueue(nextQueue);
    setRole("");
    setChampion("");
  }

  function changeRole(nextRole: string) {
    prepareFilterChange();
    setRole(nextRole);
  }

  function changeChampion(nextChampion: string) {
    prepareFilterChange();
    setChampion(nextChampion);
  }

  const summary = stats?.summary;
  const categoryEntries = rating ? Object.entries(rating.categories) : [];
  const maxChampionGames = stats
    ? Math.max(...stats.most_played_champions.map((item) => item.games), 1)
    : 1;
  const focusItems = stats
    ? stats.focus_areas.length > 0
      ? stats.focus_areas
      : stats.insights.filter((item) => item.status === "watch")
    : [];
  const matchupRoles = stats ? Object.entries(stats.matchups_by_role) : [];
  const hasActiveFilters = queue !== "all" || Boolean(role) || Boolean(champion);

  return (
    <div className="league-report">
      <div className="report-toolbar league-toolbar">
        <div>
          <p className="eyebrow"><span className="status-dot" /> LEAGUE OF LEGENDS PERFORMANCE</p>
          <h2>Your read on the Rift.</h2>
        </div>
        <div className="filter-row">
          <label className="filter-field">
            <span>QUEUE</span>
            <select value={queue} onChange={(event) => changeQueue(event.target.value)}>
              {FILTER_QUEUES.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <label className="filter-field">
            <span>ROLE</span>
            <select value={role} onChange={(event) => changeRole(event.target.value)}>
              <option value="">All roles</option>
              {roleOptions.map((item) => (
                <option key={item.role} value={item.role}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="filter-field">
            <span>CHAMPION</span>
            <select value={champion} onChange={(event) => changeChampion(event.target.value)}>
              <option value="">All champions</option>
              {championOptions.map((item) => (
                <option key={item.champion} value={item.champion}>
                  {item.champion}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      {error && (
        <section className="panel report-error">
          <p className="panel-kicker">ANALYSIS UNAVAILABLE</p>
          <p className="form-error" role="alert">{error}</p>
          {hasActiveFilters && (
            <button className="button button-purple small-button" type="button" onClick={clearFilters}>
              Clear filters
            </button>
          )}
        </section>
      )}

      {loading && <p className="workspace-status">Loading League of Legends analysis…</p>}

      {!loading && !error && stats && rating && summary && (
        <>
          <p className="source-note">
            <strong>Data source:</strong> {stats.data_source_label}. Benchmark reference: {rating.benchmark_note}
          </p>

          {stats.profile && (
            <section className="summoner-strip" aria-label="Riot profile">
              <div className="summoner-identity">
                <Avatar src={stats.profile.profile_icon_url} name={stats.profile.game_name} size={54} />
                <div>
                  <p className="panel-kicker">RIOT PROFILE</p>
                  <strong>
                    {stats.profile.game_name}
                    <span>#{stats.profile.tag_line}</span>
                  </strong>
                  <small>
                    {(stats.profile.region ?? "—").toUpperCase()}
                    {stats.profile.summoner_level ? ` · Level ${stats.profile.summoner_level}` : ""}
                  </small>
                </div>
              </div>
              <div className="rank-badges">
                {Object.entries(stats.profile.ranked).length === 0 ? (
                  <span className="rank-badge muted">Unranked</span>
                ) : (
                  Object.entries(stats.profile.ranked).map(([key, entry]) => (
                    <div className="rank-badge" key={key}>
                      <span>{key === "ranked_solo" ? "SOLO/DUO" : key === "ranked_flex" ? "FLEX" : key.toUpperCase()}</span>
                      <strong>
                        {entry.tier} {entry.rank}
                      </strong>
                      <small>
                        {entry.league_points} LP · {entry.wins}W–{entry.losses}L
                      </small>
                    </div>
                  ))
                )}
              </div>
            </section>
          )}

          <div className="report-grid">
            <section className="panel rating-panel" aria-labelledby="league-rating-heading">
              <div className="panel-heading">
                <div>
                  <p className="panel-kicker">EXPLAINABLE RATING · {rating.version.toUpperCase()}</p>
                  <h3 id="league-rating-heading">Performance profile</h3>
                </div>
                <div className="overall-score">
                  <span>{formatNumber(rating.overall, 0)}</span>
                  <small>/ 100</small>
                </div>
              </div>
              <RadarChart categories={rating.categories} />
              <p className="rating-explanation">{rating.explanation}</p>
              <p className="rating-formula">{rating.formula}</p>
            </section>

            <section className="panel summary-panel" aria-labelledby="league-summary-heading">
              <div className="panel-heading">
                <div>
                  <p className="panel-kicker">RECENT FORM</p>
                  <h3 id="league-summary-heading">Summary</h3>
                </div>
                <span className="sample-pill">{summary.games} games</span>
              </div>
              <div className="metric-grid">
                <div><span>DAMAGE / GAME</span><strong>{formatNumber(summary.damage_per_game, 0)}</strong></div>
                <div><span>DAMAGE / MIN</span><strong>{formatNumber(summary.damage_per_min, 0)}</strong></div>
                <div><span>CS / MIN</span><strong>{formatNumber(summary.cs_per_min, 1)}</strong></div>
                <div><span>VISION SCORE</span><strong>{formatNumber(summary.vision_score, 0)}</strong></div>
                <div><span>KDA</span><strong>{formatNumber(summary.kda, 2)}</strong></div>
                <div><span>KILL PARTICIPATION</span><strong>{formatNumber(summary.kill_participation, 0)}%</strong></div>
                <div><span>WIN RATE</span><strong>{formatNumber(summary.win_rate, 0)}%</strong></div>
                <div><span>DAMAGE SHARE</span><strong>{formatNumber(summary.damage_share, 0)}%</strong></div>
              </div>
              <p className="panel-footnote">
                {summary.wins}W · {summary.losses}L · {Math.round(summary.total_damage).toLocaleString()} total damage ·{" "}
                {formatNumber(summary.gold_per_min, 0)} gold/min · avg game {formatNumber(summary.avg_game_minutes, 1)} min
              </p>
            </section>
          </div>

          <section className="panel" aria-labelledby="league-categories-heading">
            <div className="panel-heading">
              <div>
                <p className="panel-kicker">TRANSPARENT WEIGHTS</p>
                <h3 id="league-categories-heading">What drives each score</h3>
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
                          {metric.unit === "%"
                            ? "%"
                            : metric.unit === "DPM" || metric.unit === "CS/M" || metric.unit === "VS/M" || metric.unit === "GPM" || metric.unit === "deaths"
                              ? ` ${metric.unit}`
                              : ""}
                        </span>
                        <span className="metric-percentile">P{formatNumber(metric.percentile, 0)}</span>
                      </li>
                    ))}
                  </ul>
                  <p className="category-explanation">{category.explanation}</p>
                </article>
              ))}
            </div>
          </section>

          <section className="panel" aria-labelledby="league-coaching-heading">
            <div className="panel-heading">
              <div>
                <p className="panel-kicker">COACHING CORNER</p>
                <h3 id="league-coaching-heading">Strengths, focus areas & next steps</h3>
              </div>
            </div>
            <div className="coaching-grid">
              <div className="coaching-column">
                <div className="coaching-title">
                  <span className="coach-dot coach-dot-strength" aria-hidden="true" />
                  <strong>Strengths</strong>
                </div>
                {stats.strengths.length > 0 ? (
                  stats.strengths.map((item) => <InsightCard insight={item} key={item.key} />)
                ) : (
                  <p className="empty-note">
                    No tracked metric is above the strength benchmark yet. Keep syncing games — your best habits will
                    show up here.
                  </p>
                )}
              </div>
              <div className="coaching-column">
                <div className="coaching-title">
                  <span className="coach-dot coach-dot-focus" aria-hidden="true" />
                  <strong>Focus areas</strong>
                </div>
                {focusItems.length > 0 ? (
                  focusItems.slice(0, 3).map((item) => <InsightCard insight={item} key={item.key} />)
                ) : (
                  <p className="empty-note">
                    You are meeting every tracked benchmark right now. Keep protecting these habits as you climb.
                  </p>
                )}
              </div>
            </div>
            {stats.improvement_plan.length > 0 && (
              <div className="plan-section">
                <p className="panel-kicker">YOUR NEXT {stats.improvement_plan.length} GOALS</p>
                <div className="plan-grid">
                  {stats.improvement_plan.map((goal, index) => (
                    <article className="plan-card" key={goal.key}>
                      <span className="plan-index">{String(index + 1).padStart(2, "0")}</span>
                      <strong>{goal.label}</strong>
                      <div className="plan-target">
                        <span>{formatInsightValue(goal.current, goal.unit)}</span>
                        <span aria-hidden="true">→</span>
                        <span>{formatInsightValue(goal.target, goal.unit)}</span>
                      </div>
                      <p>{goal.action}</p>
                    </article>
                  ))}
                </div>
              </div>
            )}
          </section>

          <div className="report-grid">
            <section className="panel" aria-labelledby="league-roles-heading">
              <div className="panel-heading">
                <div>
                  <p className="panel-kicker">ROLE BREAKDOWN</p>
                  <h3 id="league-roles-heading">Roles played</h3>
                </div>
              </div>
              <div className="role-grid">
                {stats.by_role.map((item) => (
                  <article className="role-card" key={item.role}>
                    <div className="role-card-head">
                      <span className="role-badge">{item.label}</span>
                      <strong>{formatNumber(item.win_rate, 0)}%</strong>
                    </div>
                    <span className="role-games">
                      {item.games} games · {item.wins}W–{item.losses}L
                    </span>
                    <dl className="role-metrics">
                      <div><dt>KDA</dt><dd>{formatNumber(item.kda, 2)}</dd></div>
                      <div><dt>CS/M</dt><dd>{formatNumber(item.cs_per_min, 1)}</dd></div>
                      <div><dt>DPM</dt><dd>{formatNumber(item.damage_per_min, 0)}</dd></div>
                      <div><dt>Vision</dt><dd>{formatNumber(item.vision_score, 0)}</dd></div>
                    </dl>
                  </article>
                ))}
              </div>
            </section>

            <section className="panel" aria-labelledby="league-champions-heading">
              <div className="panel-heading">
                <div>
                  <p className="panel-kicker">CHAMPION POOL</p>
                  <h3 id="league-champions-heading">Most played champions</h3>
                </div>
              </div>
              <div className="champion-pool">
                {stats.most_played_champions.map((item) => (
                  <div className="champion-row" key={item.champion}>
                    <div className="champion-identity">
                      <Avatar src={item.champion_icon} name={item.champion} size={38} />
                      <div>
                        <strong>{item.champion}</strong>
                        <span>
                          {roleLabel(item.primary_role)} · {item.games} games
                        </span>
                      </div>
                    </div>
                    <div className="champion-bar" aria-hidden="true">
                      <span style={{ width: `${Math.round((item.games / maxChampionGames) * 100)}%` }} />
                    </div>
                    <div className="champion-row-stats">
                      <span>{formatNumber(item.win_rate, 0)}% WR</span>
                      <span>{formatNumber(item.kda, 2)} KDA</span>
                      <span>{formatNumber(item.cs_per_min, 1)} CS/M</span>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </div>

          <div className="report-grid">
            <section className="panel" aria-labelledby="league-highest-heading">
              <div className="panel-heading">
                <div>
                  <p className="panel-kicker">BEST PERFORMERS</p>
                  <h3 id="league-highest-heading">Highest win rate champions</h3>
                </div>
              </div>
              <ChampionRankList items={stats.highest_winrate_champions} />
            </section>

            <section className="panel" aria-labelledby="league-lowest-heading">
              <div className="panel-heading">
                <div>
                  <p className="panel-kicker">REVIEW THESE FIRST</p>
                  <h3 id="league-lowest-heading">Lowest win rate champions</h3>
                </div>
              </div>
              <ChampionRankList items={stats.lowest_winrate_champions} />
            </section>
          </div>

          <section className="panel" aria-labelledby="league-matchups-heading">
            <div className="panel-heading">
              <div>
                <p className="panel-kicker">LANE MATCHUPS</p>
                <h3 id="league-matchups-heading">Best and worst matchups by lane</h3>
              </div>
              <span className="sample-pill">{stats.matchups.reduce((total, item) => total + item.games, 0)} lane games</span>
            </div>
            <p className="empty-note">
              Best and worst matchups require at least 5 games against the same opponent in a lane.
            </p>
            {matchupRoles.length === 0 ? (
              <p className="empty-note">
                No lane opponents were detected for these matches. Lane matchups are built from Summoner&apos;s Rift
                games with assigned roles.
              </p>
            ) : (
              <div className="matchup-role-list">
                {matchupRoles.map(([roleKey, items]) => {
                  const best = stats.best_matchup_by_role[roleKey];
                  const worst = stats.worst_matchup_by_role[roleKey];
                  const worstCard = worst && (!best || worst.opponent !== best.opponent) ? worst : null;
                  const totalGames = items.reduce((total, item) => total + item.games, 0);
                  return (
                    <article className="matchup-role" key={roleKey}>
                      <div className="matchup-role-head">
                        <h4>{items[0]?.role_label ?? roleLabel(roleKey)}</h4>
                        <span>{totalGames} games tracked</span>
                      </div>
                      <div className="matchup-highlights">
                        {!best && !worstCard && (
                          <p className="empty-note">
                            Play at least 5 games against one opponent in this lane to rank best and worst matchups.
                          </p>
                        )}
                        {best && (
                          <div className="matchup-card matchup-best">
                            <span className="matchup-tag">BEST VS</span>
                            <div className="matchup-main">
                              <Avatar src={best.opponent_icon} name={best.opponent} size={40} />
                              <div>
                                <strong>vs {best.opponent}</strong>
                                <span>{best.wins}W–{best.losses}L · {formatNumber(best.kda, 2)} KDA</span>
                              </div>
                            </div>
                            <span className="matchup-rate">{formatNumber(best.win_rate, 0)}%</span>
                          </div>
                        )}
                        {worstCard && (
                          <div className="matchup-card matchup-worst">
                            <span className="matchup-tag">WORST VS</span>
                            <div className="matchup-main">
                              <Avatar src={worstCard.opponent_icon} name={worstCard.opponent} size={40} />
                              <div>
                                <strong>vs {worstCard.opponent}</strong>
                                <span>{worstCard.wins}W–{worstCard.losses}L · {formatNumber(worstCard.kda, 2)} KDA</span>
                              </div>
                            </div>
                            <span className="matchup-rate">{formatNumber(worstCard.win_rate, 0)}%</span>
                          </div>
                        )}
                      </div>
                      <div className="matchup-chips">
                        {items.map((item) => (
                          <span className="matchup-chip" key={`${roleKey}-${item.opponent}`}>
                            <Avatar src={item.opponent_icon} name={item.opponent} size={20} />
                            <span>vs {item.opponent}</span>
                            <strong>{formatNumber(item.win_rate, 0)}%</strong>
                            <small>{item.wins}W–{item.losses}L</small>
                          </span>
                        ))}
                      </div>
                    </article>
                  );
                })}
              </div>
            )}
          </section>

          <section className="panel" aria-labelledby="league-matches-heading">
            <div className="panel-heading">
              <div>
                <p className="panel-kicker">MATCH LOG</p>
                <h3 id="league-matches-heading">Recent matches</h3>
              </div>
              <span className="sample-pill">
                {stats.matches.length > 25 ? `Latest 25 of ${stats.matches.length}` : `${stats.matches.length} shown`}
              </span>
            </div>
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Queue</th>
                    <th>Champion</th>
                    <th>Lane</th>
                    <th>Opponent</th>
                    <th>Result</th>
                    <th>K / D / A</th>
                    <th>CS/M</th>
                    <th>DPM</th>
                    <th>Vision</th>
                    <th>KP %</th>
                    <th>Gold</th>
                  </tr>
                </thead>
                <tbody>
                  {stats.matches.slice(0, 25).map((match) => (
                    <tr key={match.match_id}>
                      <td>{formatDate(match.played_at)}</td>
                      <td>{match.queue_label}</td>
                      <td>
                        <span className="table-champion">
                          <Avatar src={match.champion_icon} name={match.champion} size={24} />
                          <strong>{match.champion}</strong>
                        </span>
                      </td>
                      <td>{match.role_label}</td>
                      <td>
                        {match.opponent ? (
                          <span className="table-champion">
                            <Avatar src={match.opponent_icon} name={match.opponent} size={24} />
                            <span>{match.opponent}</span>
                          </span>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>
                        <span className={`result-pill result-${match.result}`}>{match.result}</span>
                      </td>
                      <td>{match.kills} / {match.deaths} / {match.assists}</td>
                      <td>{formatNumber(match.cs_per_min, 1)}</td>
                      <td>{formatNumber(match.damage_per_min, 0)}</td>
                      <td>{match.vision_score}</td>
                      <td>{formatNumber(match.kill_participation, 0)}%</td>
                      <td>{formatNumber(match.gold_earned / 1000, 1)}k</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </div>
  );
}

export default function LeagueWorkspace() {
  const [accounts, setAccounts] = useState<GameAccount[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [loadingAccounts, setLoadingAccounts] = useState(true);
  const [riotId, setRiotId] = useState("");
  const [region, setRegion] = useState("euw");
  const [syncQueue, setSyncQueue] = useState("all");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [syncMessage, setSyncMessage] = useState("");
  const [refreshKey, setRefreshKey] = useState(0);

  function loadAccounts(preferredId?: string) {
    return apiFetch<GameAccount[]>("/accounts?game=league")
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
        setError(err instanceof Error ? err.message : "Could not load linked League accounts.");
      })
      .finally(() => setLoadingAccounts(false));
  }

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const preferredId = params.get("account_id") ?? undefined;
    const leagueError = params.get("league_error");
    const verified = params.get("league") === "verified";
    void loadAccounts(preferredId).then(() => {
      if (verified) setSyncMessage("Riot account verified. You can sync your League of Legends matches now.");
      if (leagueError) setError(leagueError);
    });
    if (params.has("league") || params.has("league_error") || params.has("account_id")) {
      params.delete("league");
      params.delete("league_error");
      params.delete("account_id");
      const remaining = params.toString();
      window.history.replaceState({}, "", `${window.location.pathname}${remaining ? `?${remaining}` : ""}`);
    }
  }, []);

  async function startRiotOAuth(accountId?: string) {
    setBusy(true);
    setError("");
    setSyncMessage("");
    try {
      const params = new URLSearchParams({ game: "league" });
      if (accountId) {
        params.set("account_id", accountId);
      } else {
        params.set("region", region);
      }
      const result = await apiFetch<{ authorize_url: string }>(`/riot/oauth/start?${params.toString()}`);
      window.location.assign(result.authorize_url);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not start Riot Sign On verification.");
      setBusy(false);
    }
  }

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
        body: JSON.stringify({ game: "league", riot_id: riotId, region, platform: "pc" }),
      });
      setRiotId("");
      await loadAccounts(created.id);
      setSyncMessage("League account linked. Press Sync to pull this player's recent matches.");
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
      const requestedQueue = syncQueue;
      const result = await apiFetch<SyncResponse>(`/league/accounts/${accountId}/sync`, {
        method: "POST",
        body: JSON.stringify({ queue: requestedQueue, limit: 20 }),
      });
      const fallbackNote =
        result.queue === "all" && requestedQueue !== "all"
          ? ` No ${queueLabel(requestedQueue)} matches were found, so recent games from all queues were synced instead.`
          : "";
      setSyncMessage(
        result.matches_fetched === 0
          ? "Sync completed, but Riot returned no recent matches for this account."
          : `Synced ${result.matches_fetched} matches from ${queueLabel(result.queue)} (${result.matches_stored} new, ${result.matches_existing} already stored).${fallbackNote}`,
      );
      setSelectedId(accountId);
      setRefreshKey((value) => value + 1);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not sync this Riot ID right now.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="workspace league-workspace">
      <section className="panel accounts-panel" aria-labelledby="league-accounts-heading">
        <div className="panel-heading league-accounts-heading">
          <div>
            <p className="panel-kicker">LINKED ACCOUNTS</p>
            <h3 id="league-accounts-heading">League of Legends Riot ID linking</h3>
          </div>
          <label className="panel-select">
            <span>SYNC QUEUE</span>
            <select value={syncQueue} onChange={(event) => setSyncQueue(event.target.value)}>
              {SYNC_QUEUES.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
        </div>
        <form className="link-form league-link-form" onSubmit={linkAccount}>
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
            <small>
              Riot ID entry saves the account to your login, but it does not prove ownership. Verify through Riot Sign
              On before syncing personal match data. One Benchmark.gg login can hold multiple League accounts.
            </small>
          </label>
          <label className="form-field">
            <span>Platform region</span>
            <select value={region} onChange={(event) => setRegion(event.target.value)}>
              {LEAGUE_REGIONS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
          <div className="league-link-actions">
            <button className="button button-purple" type="submit" disabled={busy}>
              Add Riot ID
            </button>
            <button
              className="button button-outline"
              type="button"
              disabled={busy}
              onClick={() => void startRiotOAuth()}
            >
              Link with Riot Sign On
            </button>
          </div>
        </form>

        {error && <p className="form-error" role="alert">{error}</p>}
        {syncMessage && <p className="sync-note" role="status">{syncMessage}</p>}

        {loadingAccounts ? (
          <p className="workspace-status">Loading linked accounts…</p>
        ) : accounts.length === 0 ? (
          <p className="empty-note">No League of Legends Riot ID linked yet. Add one above to start tracking your climb.</p>
        ) : (
          <ul className="account-list">
            {accounts.map((account) => (
              <li key={account.id} className={account.id === selectedId ? "account-item active" : "account-item"}>
                <button className="account-select" type="button" onClick={() => setSelectedId(account.id)}>
                  <strong>{account.riot_id}</strong>
                  <span>
                    {account.region.toUpperCase()} · {account.verified ? "Verified" : "Unverified Riot ID"}
                  </span>
                </button>
                <div className="account-actions">
                  {account.verified ? (
                    <button
                      className="button button-green small-button"
                      type="button"
                      disabled={busy}
                      onClick={() => syncAccount(account.id)}
                    >
                      {busy ? "Working…" : "Sync"}
                    </button>
                  ) : (
                    <button
                      className="button button-purple small-button"
                      type="button"
                      disabled={busy}
                      onClick={() => void startRiotOAuth(account.id)}
                    >
                      Verify with Riot
                    </button>
                  )}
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

      {selectedAccount ? (
        selectedAccount.verified ? (
          <LeagueReport key={selectedAccount.id} accountId={selectedAccount.id} refreshKey={refreshKey} />
        ) : (
          <section className="panel empty-state">
            <p className="panel-kicker">VERIFY OWNERSHIP</p>
            <h2>Verify {selectedAccount.riot_id} with Riot Sign On.</h2>
            <p>
              A typed Riot ID does not prove ownership. Sign in with Riot to confirm this account belongs to you before
              syncing or viewing personal League match data. If Riot Sign On is not configured on the server, you will
              see the required server settings in the error message.
            </p>
            <button
              className="button button-purple"
              type="button"
              disabled={busy}
              onClick={() => void startRiotOAuth(selectedAccount.id)}
            >
              Verify with Riot Sign On
            </button>
          </section>
        )
      ) : (
        <section className="panel empty-state">
          <p className="panel-kicker">START HERE</p>
          <h2>Link a Riot ID to see your League of Legends profile.</h2>
          <p>
            We read your match history from Riot&apos;s official API, then break down damage, farming, vision, KDA,
            kill participation, champion pool, and lane matchups so you know exactly what to work on next. Accounts are
            private to your Benchmark.gg login.
          </p>
        </section>
      )}
    </div>
  );
}
