const CATEGORIES = [
  ["prevention", "Prevention"],
  ["cultural_practice", "Cultural practices"],
  ["monitoring", "Monitoring"],
  ["treatment", "Treatment"]
];

function getSources(recommendation) {
  if (Array.isArray(recommendation.sources)) return recommendation.sources;
  if (typeof recommendation.sources_json !== "string") return null;

  try {
    const sources = JSON.parse(recommendation.sources_json);
    return Array.isArray(sources) ? sources : null;
  } catch {
    return null;
  }
}

export default function TreatmentRecommendations({
  plantRecord,
  scanId,
  onScanIdChange,
  onRequest,
  loading,
  result
}) {
  const scans = (plantRecord?.scans || []).filter(
    (scan) =>
      String(scan.crop || "").trim().toLowerCase() ===
      String(plantRecord?.plant?.crop || "").trim().toLowerCase()
  );
  const recommendations = plantRecord?.recommendations || [];

  return (
    <section className="treatment-recommendations-panel">
      <div>
        <h3>Intelligent treatment recommendations</h3>
        <p className="quality-separation" role="note">
          Recommendations are evidence-based suggestions, not a confirmed
          diagnosis. An AI prediction or environmental risk assessment is not a
          diagnosis or an automatic treatment trigger.
        </p>
      </div>

      <form
        className="treatment-recommendation-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (scanId) onRequest(Number(scanId));
        }}
      >
        <label>
          <strong>Scan to review</strong>
          <select
            className="plant-input"
            value={scanId}
            onChange={(event) => onScanIdChange(event.target.value)}
          >
            <option value="">Select a scan</option>
            {scans.map((scan) => (
              <option key={scan.id} value={scan.id}>
                Scan #{scan.id} — {scan.disease} ({scan.confidence})
              </option>
            ))}
          </select>
        </label>
        <button
          className="primary-button"
          type="submit"
          disabled={!scanId || loading}
        >
          {loading ? "Checking..." : "Check recommendations"}
        </button>
      </form>

      {result?.message && (
        <p
          className={
            result.status === "error"
              ? "recommendation-message recommendation-error"
              : "recommendation-message"
          }
          role={result.status === "error" ? "alert" : "status"}
        >
          {result.message}
        </p>
      )}

      <div className="recommendation-history" aria-live="polite">
        <h4>Recommendation history</h4>
        {CATEGORIES.map(([category, label]) => {
          const categoryRecords = recommendations.filter(
            (recommendation) => recommendation.category === category
          );
          return (
            <section
              className="recommendation-category"
              key={category}
              aria-labelledby={`recommendation-${category}`}
            >
              <h5 id={`recommendation-${category}`}>{label}</h5>
              {categoryRecords.length ? (
                categoryRecords.map((recommendation) => {
                  const sources = getSources(recommendation);
                  return (
                    <article
                      className="recommendation-card"
                      key={recommendation.id}
                    >
                      <p>{recommendation.content}</p>
                      <p className="recommendation-citations">
                        {sources ? (
                          sources.map((source, index) => (
                            <span key={`${source.url}-${index}`}>
                              {index > 0 ? "; " : ""}
                              <a
                                href={source.url}
                                target="_blank"
                                rel="noreferrer"
                              >
                                {source.title} ({source.organization})
                              </a>
                              {source.evidence ? ` — ${source.evidence}` : ""}
                            </span>
                          ))
                        ) : (
                          <span role="alert">
                            Citation data is unavailable for this saved
                            recommendation.
                          </span>
                        )}
                      </p>
                      <small>
                        Catalog {recommendation.rule_set_version || "unknown"} ·{" "}
                        {recommendation.created_at_utc || "Timestamp unavailable"}
                      </small>
                    </article>
                  );
                })
              ) : (
                <p>
                  {recommendations.length
                    ? "No recommendations recorded in this category."
                    : "No verified recommendation available"}
                </p>
              )}
            </section>
          );
        })}
      </div>
    </section>
  );
}
