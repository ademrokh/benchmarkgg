"use client";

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

type Summary = {
  games: number;
  wins: number;
  losses: number;
  draws: number;
  win_rate: number;
  rounds: number;
  acs: number;
  adr: number;
  kd_ratio: number;
  kda: number;
  headshot_pct: number;
  kast_pct: number;
  kill_participation: number;
  first_kill_death_ratio: number;
  first_kill_share: number;
  clutch_rate: number;
  acs_stddev: number;
  kda_stddev: number;
};

type AgentAggregate = {
  agent: string;
  role: string | null;
  games: number;
  wins: number;
  losses: number;
  win_rate: number;
  acs: number;
  kd_ratio: number;
  kda: number;
  adr: number;
  headshot_pct: number;
};

type MapAggregate = {
  map_name: string;
  games: number;
  wins: number;
  losses: number;
  win_rate: number;
  acs: number;
  kd_ratio: number;
  adr: number;
};

type MatchSummary = {
  match_id: string;
  played_at: string;
  queue: string;
  map_name: string | null;
  agent: string;
  result: string;
  kills: number;
  deaths: number;
  assists: number;
  acs: number;
  adr: number;
  damage: number;
  rounds: number;
  headshot_pct: number;
  first_kills: number;
  first_deaths: number;
  kast_pct: number;
};

type ValorantStats = {
  account_id: string;
  source: string;
  data_source_label: string;
  fetched_at: string;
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

function formatNumber(value: number, digits = 1): string {
  return Number.isFinite(value) ? value.toFixed(digits) : "—";
}

function formatDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric" });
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
  const [stats, setStats] = useState<ValorantStats | null>(null);
  const [rating, setRating] = useState<ValorantRating | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams();
    params.set("queue", queue);
    if (agent) params.set("agent", agent);
    if (mapName) params.set("map", mapName);
    const ratingParams = new URLSearchParams();
    ratingParams.set("queue", queue);

    Promise.all([
      apiFetch<ValorantStats>(`/valorant/accounts/${accountId}/stats?${params.toString()}`, {
        signal: controller.signal,
      }),
      apiFetch<ValorantRating>(`/valorant/accounts/${accountId}/rating?${ratingParams.toString()}`, {
        signal: controller.signal,
      }),
    ])
      .then(([statsData, ratingData]) => {
        setStats(statsData);
        setRating(ratingData);
        setError("");
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setStats(null);
        setRating(null);
        setError(err instanceof Error ? err.message : "Could not load Valorant analysis.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [accountId, refreshKey, queue, agent, mapName]);

  if (loading) return <p className="workspace-status">Loading Valorant analysis…</p>;
  if (error) return <p className="form-error" role="alert">{error}</p>;
  if (!stats || !rating) return null;

  const summary = stats.summary;
  const categoryEntries = Object.entries(rating.categories);
  const maxAgentGames = Math.max(...stats.by_agent.map((item) => item.games), 1);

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
              <option value="competitive">Competitive</option>
              <option value="all">All stored queues</option>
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
        </div>
      </div>

      <p className="source-note">
        <strong>Data source:</strong> {stats.data_source_label}. Benchmark reference: {rating.benchmark_note}
      </p>

      <div className="report-grid">
        <section className="panel rating-panel" aria-labelledby="rating-heading">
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
        </section>

        <section className="panel summary-panel" aria-labelledby="summary-heading">
          <div className="panel-heading">
            <div>
              <p className="panel-kicker">RECENT FORM</p>
              <h3 id="summary-heading">Summary</h3>
            </div>
            <span className="sample-pill">{summary.games} matches</span>
          </div>
          <div className="metric-grid">
            <div><span>ACS</span><strong>{formatNumber(summary.acs, 0)}</strong></div>
            <div><span>ADR</span><strong>{formatNumber(summary.adr, 0)}</strong></div>
            <div><span>K/D</span><strong>{formatNumber(summary.kd_ratio, 2)}</strong></div>
            <div><span>WIN RATE</span><strong>{formatNumber(summary.win_rate, 0)}%</strong></div>
            <div><span>KAST</span><strong>{formatNumber(summary.kast_pct, 0)}%</strong></div>
            <div><span>HEADSHOT</span><strong>{formatNumber(summary.headshot_pct, 0)}%</strong></div>
            <div><span>FIRST K/D</span><strong>{formatNumber(summary.first_kill_death_ratio, 2)}</strong></div>
            <div><span>KILL PART.</span><strong>{formatNumber(summary.kill_participation, 0)}%</strong></div>
          </div>
          <p className="panel-footnote">
            {summary.wins}W · {summary.losses}L{summary.draws ? ` · ${summary.draws}D` : ""} across {summary.rounds} rounds
          </p>
        </section>
      </div>

      <section className="panel" aria-labelledby="categories-heading">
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
                    <span className="metric-percentile">P{formatNumber(metric.percentile, 0)}</span>
                  </li>
                ))}
              </ul>
              <p className="category-explanation">{category.explanation}</p>
            </article>
          ))}
        </div>
      </section>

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
                  <th>ACS</th>
                  <th>K/D</th>
                  <th>ADR</th>
                </tr>
              </thead>
              <tbody>
                {stats.by_map.map((item) => (
                  <tr key={item.map_name}>
                    <td><strong>{item.map_name}</strong></td>
                    <td>{item.games}</td>
                    <td>{item.wins}–{item.losses}</td>
                    <td>{formatNumber(item.win_rate, 0)}%</td>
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
                <th>ADR</th>
                <th>KAST</th>
                <th>HS %</th>
                <th>FK / FD</th>
              </tr>
            </thead>
            <tbody>
              {stats.matches.slice(0, 15).map((match) => (
                <tr key={match.match_id}>
                  <td>{formatDate(match.played_at)}</td>
                  <td>{match.map_name ?? "Unknown"}</td>
                  <td>{match.agent}</td>
                  <td>
                    <span className={`result-pill result-${match.result}`}>{match.result}</span>
                  </td>
                  <td>{match.kills} / {match.deaths} / {match.assists}</td>
                  <td>{formatNumber(match.acs, 0)}</td>
                  <td>{formatNumber(match.adr, 0)}</td>
                  <td>{formatNumber(match.kast_pct, 0)}%</td>
                  <td>{formatNumber(match.headshot_pct, 0)}%</td>
                  <td>{match.first_kills} / {match.first_deaths}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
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
        body: JSON.stringify({ queue: "competitive", limit: 20 }),
      });
      setSyncMessage(
        result.matches_fetched === 0
          ? "Sync completed, but Riot returned no recent matches for this account."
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
            <small>Riot ID entry does not prove ownership. Riot Sign On is not configured yet; personal match history also requires Production API access.</small>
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
                    {account.verified ? "Verified" : "Unverified"}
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

      {selectedAccount ? (
        <ValorantReport accountId={selectedAccount.id} refreshKey={refreshKey} />
      ) : (
        <section className="panel empty-state">
          <p className="panel-kicker">START HERE</p>
          <h2>Link a Riot ID to see your Valorant profile.</h2>
          <p>
            We read opted-in match history from Riot&apos;s official API, normalize every match, and explain each rating
            category with the metrics behind it.
          </p>
        </section>
      )}
    </div>
  );
}
