import {
  environmentalStatusLabel,
  formatEnvironmentalValue,
  readEnvironmentalEvidence,
  environmentalRiskDisclaimer
} from "./environmentalRisk.js";

export default function EnvironmentalRiskPanel({
  plantRecord,
  latitude,
  onLatitudeChange,
  longitude,
  onLongitudeChange,
  scanId,
  onScanIdChange,
  consent,
  onConsentChange,
  saving,
  message,
  onSubmit
}) {
  return (
    <section className="environmental-record-panel">
      <div>
        <h3>Environmental conditions and risk rules</h3>
        <p className="quality-separation">
          {environmentalRiskDisclaimer}
        </p>
      </div>

      <p className="environmental-ai-unavailable" role="status">
        Environmental risk rules do not predict or diagnose disease.
        Unsupported rules remain unavailable.
      </p>

      <form
        className="environmental-assessment-form"
        onSubmit={onSubmit}
      >
        <label>
          <strong>Approximate latitude</strong>
          <input
            className="plant-input"
            type="number"
            min="-90"
            max="90"
            step="any"
            value={latitude}
            onChange={(event) => onLatitudeChange(event.target.value)}
            placeholder="e.g. 12.9"
            required
          />
        </label>
        <label>
          <strong>Approximate longitude</strong>
          <input
            className="plant-input"
            type="number"
            min="-180"
            max="180"
            step="any"
            value={longitude}
            onChange={(event) => onLongitudeChange(event.target.value)}
            placeholder="e.g. 77.6"
            required
          />
        </label>
        <label>
          <strong>Optional associated scan</strong>
          <select
            className="plant-input"
            value={scanId}
            onChange={(event) => onScanIdChange(event.target.value)}
          >
            <option value="">No scan association</option>
            {(plantRecord?.scans || []).map((scan) => (
              <option key={scan.id} value={scan.id}>
                Scan #{scan.id} — {scan.date_time}
              </option>
            ))}
          </select>
        </label>
        <label className="environmental-consent">
          <input
            type="checkbox"
            checked={consent}
            onChange={(event) => onConsentChange(event.target.checked)}
            required
          />
          I choose to send this approximate location to the weather provider.
          It is rounded to a coarse 0.1-degree grid and the raw coordinates
          are not stored.
        </label>
        <button
          className="primary-button"
          type="submit"
          disabled={saving}
        >
          {saving ? "Checking conditions..." : "Check environmental rules"}
        </button>
      </form>

      <p className="environmental-form-note">
        No browser or IP-based location is collected. A linked scan is record
        context only; its predicted disease is not used by the environmental
        rules. Weather data by{" "}
        <a
          href="https://open-meteo.com/"
          target="_blank"
          rel="noreferrer"
        >
          Open-Meteo
        </a>{" "}
        under{" "}
        <a
          href="https://creativecommons.org/licenses/by/4.0/"
          target="_blank"
          rel="noreferrer"
        >
          CC BY 4.0
        </a>.
      </p>
      {message && (
        <p className="environmental-message" role="status">
          {message}
        </p>
      )}

      {plantRecord?.environmental_observations?.length ? (
        <div className="environmental-observation-list">
          {plantRecord.environmental_observations.map((observation) => (
            <article
              className="environmental-observation-card"
              key={observation.id}
            >
              <div className="severity-assessment-heading">
                <strong>Weather observation #{observation.id}</strong>
                <span>
                  {environmentalStatusLabel(observation.quality_status)}
                </span>
              </div>
              <p>
                {observation.source} ·{" "}
                {observation.data_kind === "model_estimate"
                  ? "Model estimate"
                  : environmentalStatusLabel(observation.data_kind)}
              </p>
              <p>
                Temperature:{" "}
                {formatEnvironmentalValue(observation.temperature_c, "°C")}
                {" · "}Relative humidity:{" "}
                {formatEnvironmentalValue(
                  observation.relative_humidity_percent,
                  "%"
                )}
                {" · "}Rain:{" "}
                {formatEnvironmentalValue(observation.rainfall_mm, "mm")}
              </p>
              <time dateTime={observation.valid_at_utc}>
                Valid at {observation.valid_at_utc}
              </time>
              {observation.location_precision && (
                <p>
                  Location stored at coarse 0.1-degree precision; exact
                  coordinates are not shown.
                </p>
              )}
            </article>
          ))}
        </div>
      ) : (
        <p className="severity-empty">
          No environmental observations are recorded.
        </p>
      )}

      {plantRecord?.environmental_risk_assessments?.length ? (
        <div className="environmental-risk-list">
          {plantRecord.environmental_risk_assessments.map((assessment) => {
            const evidence = readEnvironmentalEvidence(
              assessment.evidence_json
            );
            return (
              <article
                className="environmental-risk-card"
                key={assessment.id}
              >
                <div className="severity-assessment-heading">
                  <strong>{assessment.disease}</strong>
                  <span>
                    {environmentalStatusLabel(
                      assessment.assessment_status || assessment.risk_level
                    )}
                  </span>
                </div>
                <p>
                  Rule set {assessment.rule_set_version} · Assessment{" "}
                  {assessment.assessed_at_utc}
                </p>
                <p>
                  {evidence.error ||
                    evidence.reason ||
                    "Assessment details are unavailable."}
                </p>
                {assessment.observation_ids?.length > 0 && (
                  <p>
                    Supporting observation(s):{" "}
                    {assessment.observation_ids.map((id) => `#${id}`).join(", ")}
                  </p>
                )}
                {Array.isArray(evidence.factors) &&
                  evidence.factors.map((factor) => (
                    <p key={`${assessment.id}-${factor.name}`}>
                      <strong>{factor.name}:</strong> {factor.source_basis}
                      {factor.observed && (
                        <>
                          {" "}Observed{" "}
                          {formatEnvironmentalValue(
                            factor.observed.value,
                            factor.observed.unit
                          )}
                          .
                        </>
                      )}
                    </p>
                  ))}
                {Array.isArray(evidence.sources) &&
                  evidence.sources.map((source) => (
                    <p key={`${assessment.id}-${source.url}`}>
                      Source:{" "}
                      <a
                        href={
                          typeof source.url === "string" &&
                          source.url.startsWith("https://")
                            ? source.url
                            : undefined
                        }
                        target="_blank"
                        rel="noreferrer"
                      >
                        {source.title}
                      </a>
                      {" — "}
                      {source.evidence}
                    </p>
                  ))}
              </article>
            );
          })}
        </div>
      ) : (
        <p className="severity-empty">
          No environmental risk-rule assessments are recorded.
        </p>
      )}
    </section>
  );
}
