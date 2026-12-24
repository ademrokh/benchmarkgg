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
            Ranked by the lowest category scores. Metric values, percentiles, and weights come directly from this rating.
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
                        P{formatNumber(metric.percentile)} · Metric weight {formatWeight(metric.weight)}
                      </span>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ol>
        </>
      ) : (
        <p className="empty-note">
          {data?.message ?? "Sync matches to generate rating-based focus areas."}
        </p>
      )}
    </section>
  );
}
