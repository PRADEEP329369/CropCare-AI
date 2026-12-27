import { useEffect, useState } from "react";
import axios from "axios";

function formatExcludedReason(reason) {
  if (reason === "scan_not_currently_assigned_to_plant") {
    return "the scan is not currently assigned to this plant";
  }
  if (reason === "scan_crop_does_not_match_plant") {
    return "the scan crop does not match the plant profile";
  }
  return "the scan association could not be verified";
}

function ObservationTimestamp({ observation }) {
  if (
    observation.recorded_at_utc &&
    observation.timestamp_status === "timezone_aware"
  ) {
    return (
      <p>
        Recorded at (UTC):{" "}
        <time dateTime={observation.recorded_at_utc}>
          {observation.recorded_at_utc}
        </time>
      </p>
    );
  }

  if (observation.date_time) {
    return (
      <p>
        Recorded time (timezone not recorded): {observation.date_time}
      </p>
    );
  }

  return <p>Timestamp unavailable.</p>;
}

export function PlantHealthProgressView({ data, loading, error }) {
  if (loading) {
    return (
      <section className="plant-progress-panel" aria-live="polite">
        <h3>Historical observations</h3>
        <p>Loading plant history...</p>
      </section>
    );
  }

  if (error) {
    return (
      <section className="plant-progress-panel" aria-live="polite">
        <h3>Historical observations</h3>
        <p className="plant-progress-error" role="alert">{error}</p>
      </section>
    );
  }

  if (!data) {
    return null;
  }

  return (
    <section className="plant-progress-panel" aria-live="polite">
      <div>
        <h3>Historical observations</h3>
        <p className="quality-separation">{data.disclaimer}</p>
        <p className="quality-separation">
          {data.plant_association_caveat}
        </p>
      </div>

      {data.history_status === "insufficient_history" && (
        <p className="plant-progress-status" role="status">
          Insufficient historical observations for comparison.
        </p>
      )}

      {data.order_basis !== "recorded_at_utc" && data.scans.length > 1 && (
        <p className="plant-progress-status" role="note">
          Reliable chronological ordering is unavailable. Records are shown in
          database order; scan IDs are not used to infer elapsed time.
        </p>
      )}

      {data.scans.length ? (
        <div className="plant-progress-observations">
          {data.scans.map((observation) => (
            <article
              className="plant-progress-observation"
              key={observation.id}
            >
              <h4>Scan #{observation.id}</h4>
              <p>Crop: {observation.crop || "Unavailable"}</p>
              <p>
                Predicted category: {observation.disease || "Unavailable"}
              </p>
              <p>
                Model confidence:{" "}
                {observation.model_confidence || "Unavailable"}
              </p>
              <ObservationTimestamp observation={observation} />
            </article>
          ))}
        </div>
      ) : (
        <p>No scans are currently linked to this plant.</p>
      )}

      {data.excluded_scans?.length > 0 && (
        <div className="plant-progress-status" role="status">
          <strong>Excluded scan associations</strong>
          <ul>
            {data.excluded_scans.map((scan, index) => (
              <li key={`${scan.scan_id}-${index}`}>
                Scan #{scan.scan_id ?? "unknown"} excluded because{" "}
                {formatExcludedReason(scan.reason)}.
              </li>
            ))}
          </ul>
        </div>
      )}

      <section className="plant-progress-changes">
        <h4>Historical category changes</h4>
        {data.category_changes.length ? (
          <ul>
            {data.category_changes.map((change, index) => (
              <li key={`${change.from_scan_id}-${change.to_scan_id}-${index}`}>
                Predicted category changed from “{change.from_category}”
                {" "}at scan #{change.from_scan_id} to “{change.to_category}”
                {" "}at scan #{change.to_scan_id}.
              </li>
            ))}
          </ul>
        ) : (
          <p>No comparable predicted-category changes are available.</p>
        )}
      </section>

      <section className="plant-progress-severity">
        <h4>Expert-reviewed severity assessments</h4>
        <p className="quality-separation">
          These are separate expert records. Severity categories are not
          converted to percentages or compared across diseases.
        </p>
        {data.expert_severity_assessments.length ? (
          <div className="plant-progress-observations">
            {data.expert_severity_assessments.map((assessment) => (
              <article
                className="plant-progress-observation"
                key={assessment.id}
              >
                <h5>{assessment.severity}</h5>
                <p>Related scan: #{assessment.scan_id}</p>
                <p>Assessor: {assessment.assessor}</p>
                <p>Method: {assessment.method || "Unavailable"}</p>
                {assessment.assessed_at_utc ? (
                  <p>
                    Assessment time:{" "}
                    {assessment.timestamp_status === "timezone_aware"
                      ? `${assessment.assessed_at_utc} (UTC)`
                      : `${assessment.assessed_at_utc} (timezone unknown)`}
                  </p>
                ) : (
                  <p>Assessment time unavailable.</p>
                )}
              </article>
            ))}
          </div>
        ) : (
          <p>No linked expert-reviewed severity assessments are available.</p>
        )}
      </section>

      {data.excluded_severity_assessments?.length > 0 && (
        <p className="plant-progress-status" role="status">
          {data.excluded_severity_assessments.length} severity assessment(s)
          were excluded because the current scan link or expert-review status
          could not be verified.
        </p>
      )}
    </section>
  );
}

export default function PlantHealthProgress({
  plantId,
  api,
  refreshToken
}) {
  const [result, setResult] = useState(null);

  useEffect(() => {
    let active = true;

    axios
      .get(`${api}/api/plants/${plantId}/progress`)
      .then((response) => {
        if (active) {
          setResult({
            api,
            plantId,
            refreshToken,
            data: response.data,
            error: ""
          });
        }
      })
      .catch((requestError) => {
        if (active) {
          setResult({
            api,
            plantId,
            refreshToken,
            data: null,
            error:
              requestError.response?.data?.detail ||
              "Unable to load plant historical analysis."
          });
        }
      });

    return () => {
      active = false;
    };
  }, [api, plantId, refreshToken]);

  const currentResult =
    result?.api === api &&
    result.plantId === plantId &&
    result.refreshToken === refreshToken;

  return (
    <PlantHealthProgressView
    data={currentResult ? result.data : null}
    loading={!currentResult}
    error={currentResult ? result.error : ""}
    />
  );
}
