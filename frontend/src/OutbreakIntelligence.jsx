import { useEffect, useRef, useState } from "react";
import axios from "axios";
import { Activity, MapPin, RefreshCw } from "lucide-react";

const API = "http://127.0.0.1:8000";
const SYNTHETIC_LABEL = "SYNTHETIC DEMONSTRATION – NOT REAL DATA";

const classificationTypeLabel = (value) => {
  if (value === "healthy_prediction") return "Healthy-class prediction";
  if (value === "pest_prediction") return "Pest-class prediction";
  return "Other model class";
};

function OutbreakIntelligenceView({
  mode,
  onModeChange,
  summary,
  loading,
  error,
  onRetry
}) {
  const syntheticMode = mode === "synthetic";

  return (
    <section className="outbreak-intelligence">
      <header className="page-heading">
        <div className="eyebrow">
          <span /> RESEARCH DEMONSTRATION
        </div>
        <h1>Crop Disease <span>Outbreak Intelligence</span></h1>
        <p>
          Aggregate AI classifications and data coverage only. No outbreak
          detection, alerts, or predictions are produced.
        </p>
      </header>

      <div className="outbreak-mode-switch" role="group" aria-label="Dataset view">
        <button
          type="button"
          className={syntheticMode ? "" : "active"}
          aria-pressed={!syntheticMode}
          onClick={() => onModeChange("real")}
        >
          Real-data summary
        </button>
        <button
          type="button"
          className={syntheticMode ? "active" : ""}
          aria-pressed={syntheticMode}
          onClick={() => onModeChange("synthetic")}
        >
          Synthetic demonstration
        </button>
      </div>

      {syntheticMode && (
        <div className="outbreak-synthetic-banner" role="status">
          {SYNTHETIC_LABEL}
        </div>
      )}

      {error && (
        <div className="outbreak-error" role="alert">
          <span>{error}</span>
          <button type="button" onClick={onRetry}>
            <RefreshCw size={16} /> Retry
          </button>
        </div>
      )}
      {loading && <p role="status">Loading aggregate observations…</p>}

      {!loading && !error && summary && (
        <>
          <div className="outbreak-disclaimer" role="note">
            <strong>
              {syntheticMode ? SYNTHETIC_LABEL : "AI-PREDICTED OBSERVATIONS"}
            </strong>
            <p>{summary.disclaimer}</p>
            <p>{summary.limitations}</p>
          </div>

          <section className="panel outbreak-panel">
            <div className="panel-heading">
              <div>
                <h3>Data coverage</h3>
                <p>Summary version: {summary.summary_version}</p>
              </div>
              <Activity size={21} aria-hidden="true" />
            </div>
            <dl className="outbreak-coverage">
              <div>
                <dt>Stored scans</dt>
                <dd>{summary.coverage.stored_scan_count}</dd>
              </div>
              <div>
                <dt>
                  Included predictions (≥{" "}
                  {summary.coverage.minimum_model_confidence_percent}%
                  {" "}model confidence)
                </dt>
                <dd>{summary.coverage.included_ai_prediction_count}</dd>
              </div>
              <div>
                <dt>Timezone-aware timestamps</dt>
                <dd>{summary.coverage.timezone_aware_timestamp_count}</dd>
              </div>
              <div>
                <dt>Missing timestamps</dt>
                <dd>{summary.coverage.missing_timestamp_count}</dd>
              </div>
              <div>
                <dt>Invalid or timezone-naive timestamps</dt>
                <dd>
                  {summary.coverage.invalid_or_timezone_naive_timestamp_count}
                </dd>
              </div>
              <div>
                <dt>Geographic observations</dt>
                <dd>{summary.coverage.geographic_observation_count}</dd>
              </div>
            </dl>
            <p className="outbreak-location-status">
              <MapPin size={16} aria-hidden="true" />
              Geographic data: {summary.coverage.geographic_data_status}
            </p>
          </section>

          {!syntheticMode && summary.analysis_status === "insufficient_data" && (
            <p className="outbreak-insufficient" role="status">
              {summary.sufficiency_message}
            </p>
          )}
          {syntheticMode && (
            <p className="outbreak-synthetic-note" role="note">
              {summary.sufficiency_message}
            </p>
          )}

          <section className="panel outbreak-panel">
            <div className="panel-heading">
              <div>
                <h3>AI-predicted observation counts</h3>
                <p>
                  Grouped by exact crop and exact model class; classifications
                  are not confirmed cases.
                </p>
              </div>
            </div>
            {summary.observation_groups.length ? (
              <div className="outbreak-table-wrap">
                <table className="outbreak-table">
                  <thead>
                    <tr>
                      <th scope="col">Crop</th>
                      <th scope="col">Exact model class</th>
                      <th scope="col">Class type</th>
                      <th scope="col">AI observations</th>
                    </tr>
                  </thead>
                  <tbody>
                    {summary.observation_groups.map((group) => (
                      <tr
                        key={`${group.crop}:${group.model_class_label}`}
                      >
                        <td>{group.crop}</td>
                        <td>{group.model_class_label}</td>
                        <td>{classificationTypeLabel(group.classification_type)}</td>
                        <td>{group.count}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <p>No AI-predicted observations meet the summary criteria.</p>
            )}
          </section>

          {syntheticMode && (
            <>
              <section className="panel outbreak-panel">
                <h3>Synthetic area groupings (illustrative only)</h3>
                {summary.synthetic_area_groups.length ? (
                  <div className="outbreak-table-wrap">
                    <table className="outbreak-table">
                      <thead>
                        <tr>
                          <th scope="col">Synthetic area</th>
                          <th scope="col">Crop</th>
                          <th scope="col">Exact model class</th>
                          <th scope="col">Illustrative observations</th>
                        </tr>
                      </thead>
                      <tbody>
                        {summary.synthetic_area_groups.map((group) => (
                          <tr
                            key={`${group.synthetic_area}:${group.crop}:${group.model_class_label}`}
                          >
                            <td>{group.synthetic_area}</td>
                            <td>{group.crop}</td>
                            <td>{group.model_class_label}</td>
                            <td>{group.count}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p>No synthetic area groupings are available.</p>
                )}
              </section>

              <section className="panel outbreak-panel">
                <h3>Synthetic date groupings (UTC; illustrative only)</h3>
                <ul className="outbreak-date-list">
                  {summary.daily_observation_counts.map((group) => (
                    <li
                      key={`${group.date_utc}:${group.crop}:${group.model_class_label}`}
                    >
                      <time dateTime={group.date_utc}>{group.date_utc}</time>
                      <span>{group.crop} · {group.model_class_label}</span>
                      <strong>{group.count}</strong>
                    </li>
                  ))}
                </ul>
              </section>
            </>
          )}
        </>
      )}
    </section>
  );
}

export { OutbreakIntelligenceView };

export default function OutbreakIntelligence() {
  const [mode, setMode] = useState("real");
  const [realSummary, setRealSummary] = useState(null);
  const [syntheticSummary, setSyntheticSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const requestSequence = useRef(0);
  const summary = mode === "synthetic" ? syntheticSummary : realSummary;

  const loadSummary = async (requestedMode) => {
    const requestId = ++requestSequence.current;
    setLoading(true);
    setError("");
    try {
      const endpoint = requestedMode === "synthetic"
        ? "/api/outbreak-intelligence/demo"
        : "/api/outbreak-intelligence/summary";
      const response = await axios.get(`${API}${endpoint}`);
      const expectedSynthetic = requestedMode === "synthetic";
      if (requestId !== requestSequence.current) return;
      if (response.data.is_synthetic !== expectedSynthetic) {
        throw new Error("The API returned an unexpected dataset type.");
      }
      if (expectedSynthetic) {
        setSyntheticSummary(response.data);
      } else {
        setRealSummary(response.data);
      }
    } catch (requestError) {
      if (requestId !== requestSequence.current) return;
      setError(
        requestError.response?.data?.detail ||
        requestError.message ||
        "Unable to load outbreak-intelligence summary."
      );
    } finally {
      if (requestId === requestSequence.current) setLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    const requestId = ++requestSequence.current;
    axios.get(`${API}/api/outbreak-intelligence/summary`)
      .then((response) => {
        if (!active || requestId !== requestSequence.current) return;
        if (response.data.is_synthetic !== false) {
          throw new Error("The API returned an unexpected dataset type.");
        }
        setRealSummary(response.data);
      })
      .catch((requestError) => {
        if (!active || requestId !== requestSequence.current) return;
        setError(
          requestError.response?.data?.detail ||
          requestError.message ||
          "Unable to load outbreak-intelligence summary."
        );
      })
      .finally(() => {
        if (active && requestId === requestSequence.current) {
          setLoading(false);
        }
      });
    return () => {
      active = false;
      if (requestSequence.current === requestId) {
        requestSequence.current += 1;
      }
    };
  }, []);

  const changeMode = (nextMode) => {
    setMode(nextMode);
    setError("");
    const nextSummary = nextMode === "synthetic"
      ? syntheticSummary
      : realSummary;
    if (!nextSummary) {
      loadSummary(nextMode);
    } else {
      requestSequence.current += 1;
      setLoading(false);
    }
  };

  return (
    <OutbreakIntelligenceView
      mode={mode}
      onModeChange={changeMode}
      summary={summary}
      loading={loading}
      error={error}
      onRetry={() => loadSummary(mode)}
    />
  );
}
