import { useMemo, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis
} from "recharts";
import { AlertCircle, GitCompareArrows, ImageOff } from "lucide-react";
import {
  compareDiseaseClassifications,
  confidencePercent
} from "./plantComparison.js";

function ScanImage({ scan, currentResult, preview }) {
  const imageIsAvailable =
    preview &&
    currentResult?.scan_id &&
    String(currentResult.scan_id) === String(scan.id);

  return (
    <div className="comparison-image">
      {imageIsAvailable ? (
        <img src={preview} alt={`Uploaded image for scan ${scan.id}`} />
      ) : (
        <div className="comparison-image-unavailable" role="note">
          <ImageOff size={23} aria-hidden="true" />
          <span>Image not saved with this historical scan</span>
        </div>
      )}
    </div>
  );
}

function ComparisonMetric({ label, value }) {
  return (
    <div className="comparison-metric">
      <span>{label}</span>
      <strong>{value || "Not recorded"}</strong>
    </div>
  );
}

export default function PlantHealthComparison({
  history,
  currentResult,
  preview
}) {
  const [firstSelection, setFirstSelection] = useState("");
  const [secondSelection, setSecondSelection] = useState("");
  const orderedScans = useMemo(
    () =>
      [...(Array.isArray(history) ? history : [])].sort(
        (a, b) => Number(b.id) - Number(a.id)
      ),
    [history]
  );
  const availableIds = new Set(orderedScans.map((scan) => String(scan.id)));
  const firstId = availableIds.has(firstSelection)
    ? firstSelection
    : String(orderedScans[0]?.id || "");
  const secondId =
    availableIds.has(secondSelection) && secondSelection !== firstId
      ? secondSelection
      : String(
          orderedScans.find((scan) => String(scan.id) !== firstId)?.id || ""
        );

  const firstScan = orderedScans.find((scan) => String(scan.id) === firstId);
  const secondScan = orderedScans.find((scan) => String(scan.id) === secondId);
  const sameClassification = compareDiseaseClassifications(
    firstScan,
    secondScan
  );

  if (orderedScans.length < 2) {
    return (
      <>
        <section className="page-heading">
          <div className="eyebrow"><span /> SCAN INSIGHTS</div>
          <h1>Plant Health <span>Comparison</span></h1>
          <p>Compare the classifications and recorded details from two scans.</p>
        </section>
        <section className="panel comparison-empty" role="status">
          <GitCompareArrows size={30} aria-hidden="true" />
          <h2>Two scans are needed</h2>
          <p>
            Scan history currently contains {orderedScans.length}{" "}
            {orderedScans.length === 1 ? "scan" : "scans"}. Complete another
            scan to compare results here.
          </p>
        </section>
      </>
    );
  }

  const confidenceData = [firstScan, secondScan]
    .filter(Boolean)
    .map((scan, index) => ({
      name: `Scan ${index + 1}`,
      confidence: confidencePercent(scan)
    }));

  return (
    <>
      <section className="page-heading">
        <div className="eyebrow"><span /> SCAN INSIGHTS</div>
        <h1>Plant Health <span>Comparison</span></h1>
        <p>Compare two previous scan classifications and their recorded data.</p>
      </section>

      <section className="panel comparison-controls">
        <label>
          <strong>First scan</strong>
          <select
            className="plant-input"
            value={firstId}
            onChange={(event) => setFirstSelection(event.target.value)}
          >
            {orderedScans.map((scan) => (
              <option
                key={scan.id}
                value={scan.id}
                disabled={String(scan.id) === secondId}
              >
                Scan #{scan.id} — {scan.crop || "Unknown crop"} ·{" "}
                {scan.date_time || "Date unavailable"}
              </option>
            ))}
          </select>
        </label>
        <GitCompareArrows size={22} aria-hidden="true" />
        <label>
          <strong>Second scan</strong>
          <select
            className="plant-input"
            value={secondId}
            onChange={(event) => setSecondSelection(event.target.value)}
          >
            {orderedScans.map((scan) => (
              <option
                key={scan.id}
                value={scan.id}
                disabled={String(scan.id) === firstId}
              >
                Scan #{scan.id} — {scan.crop || "Unknown crop"} ·{" "}
                {scan.date_time || "Date unavailable"}
              </option>
            ))}
          </select>
        </label>
      </section>

      {firstScan && secondScan ? (
        <>
          <section className="comparison-cards">
            {[firstScan, secondScan].map((scan) => (
              <article className="panel comparison-card" key={scan.id}>
                <h2>Scan #{scan.id}</h2>
                <ScanImage
                  scan={scan}
                  currentResult={currentResult}
                  preview={preview}
                />
                <div className="comparison-metrics">
                  <ComparisonMetric label="Crop" value={scan.crop} />
                  <ComparisonMetric
                    label="Detected condition"
                    value={scan.disease}
                  />
                  <ComparisonMetric
                    label="Prediction confidence"
                    value={
                      confidencePercent(scan) === null
                        ? "Unavailable"
                        : `${confidencePercent(scan).toFixed(2)}%`
                    }
                  />
                  <ComparisonMetric
                    label="Scan date"
                    value={scan.date_time}
                  />
                </div>
              </article>
            ))}
          </section>

          <section className="panel comparison-summary">
            <h2>Classification comparison</h2>
            <p
              className={
                sameClassification === null
                  ? "comparison-result comparison-result-neutral"
                  : sameClassification
                    ? "comparison-result"
                    : "comparison-result comparison-result-different"
              }
              role="status"
            >
              {sameClassification === null
                ? "The classifications cannot be compared because scan data is missing."
                : sameClassification
                  ? "Both scans have the same predicted disease classification."
                  : "The predicted disease classifications are different."}
            </p>
            <p className="comparison-caveat">
              <AlertCircle size={17} aria-hidden="true" />
              A change in model confidence or classification is not a direct
              measurement of plant health, recovery, or disease severity.
            </p>
          </section>

          <section className="panel comparison-chart">
            <h2>Prediction confidence (model output)</h2>
            {confidenceData.every((item) => item.confidence !== null) ? (
              <div className="comparison-chart-area">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={confidenceData}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="name" />
                    <YAxis domain={[0, 100]} unit="%" />
                    <Tooltip formatter={(value) => [`${value}%`, "Confidence"]} />
                    <Bar dataKey="confidence" fill="#236747" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <p>Confidence chart unavailable because a scan confidence value is invalid.</p>
            )}
            <p className="comparison-chart-note">
              Confidence represents the model’s certainty in its label, not a
              measured change in plant condition.
            </p>
          </section>
        </>
      ) : (
        <section className="panel comparison-empty" role="status">
          Select two different scans to compare them.
        </section>
      )}
    </>
  );
}
