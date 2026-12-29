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
import { MapPin, ShieldAlert } from "lucide-react";
import { buildDiseaseAnalytics } from "./diseaseAnalytics.js";

export default function DiseaseAnalytics({ history }) {
  const [cropFilter, setCropFilter] = useState("all");
  const [diseaseFilter, setDiseaseFilter] = useState("all");
  const analytics = useMemo(
    () => buildDiseaseAnalytics(history, cropFilter, diseaseFilter),
    [history, cropFilter, diseaseFilter]
  );
  const topDiseases = analytics.diseaseCounts.slice(0, 10);

  return (
    <>
      <section className="page-heading">
        <div className="eyebrow"><span /> REAL SCAN DATA</div>
        <h1>Disease <span>Analytics</span></h1>
        <p>Explore model-classification counts from the saved scan history.</p>
      </section>

      <div className="disease-map-unavailable" role="note">
        <MapPin size={20} aria-hidden="true" />
        <p>
          <strong>Geographic map unavailable.</strong> The application does not
          have consent to share scan locations. Weather-location consent is
          limited to weather requests, so those coordinates are not shown here.
        </p>
      </div>

      <section className="panel disease-analytics-filters">
        <label>
          Crop filter
          <select
            className="plant-input"
            value={cropFilter}
            onChange={(event) => setCropFilter(event.target.value)}
          >
            <option value="all">All crops</option>
            {analytics.crops.map((crop) => (
              <option value={crop} key={crop}>{crop}</option>
            ))}
          </select>
        </label>
        <label>
          Disease or condition filter
          <select
            className="plant-input"
            value={diseaseFilter}
            onChange={(event) => setDiseaseFilter(event.target.value)}
          >
            <option value="all">All model classes</option>
            {analytics.conditions.map((condition) => (
              <option value={condition} key={condition}>{condition}</option>
            ))}
          </select>
        </label>
      </section>

      <section className="disease-analytics-metrics">
        <article className="panel">
          <span>Matching scan records</span>
          <strong>{analytics.filteredScanCount}</strong>
        </article>
        <article className="panel">
          <span>Non-healthy model classes</span>
          <strong>{analytics.diseaseClassCount}</strong>
        </article>
        <article className="panel">
          <span>Healthy-class predictions</span>
          <strong>{analytics.healthyClassificationCount}</strong>
        </article>
      </section>

      <section className="panel disease-analytics-chart">
        <div className="panel-heading">
          <div>
            <h2>Most frequent non-healthy model classifications</h2>
            <p>Counts come from predictions, not confirmed disease cases.</p>
          </div>
          <ShieldAlert size={20} aria-hidden="true" />
        </div>
        {topDiseases.length ? (
          <div className="disease-analytics-chart-area">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={topDiseases} layout="vertical" margin={{ left: 18, right: 20 }}>
                <CartesianGrid strokeDasharray="3 3" />
                <XAxis type="number" allowDecimals={false} />
                <YAxis
                  type="category"
                  dataKey="name"
                  width={130}
                  tick={{ fontSize: 11 }}
                />
                <Tooltip />
                <Bar dataKey="count" name="Scan predictions" fill="#236747" radius={[0, 6, 6, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <p className="disease-analytics-empty" role="status">
            {analytics.filteredScanCount
              ? "No non-healthy model classifications match these filters."
              : "No scan records are available. Complete a scan to see real counts."}
          </p>
        )}
      </section>

      <section className="panel disease-analytics-table">
        <h2>Crop and disease breakdown</h2>
        {analytics.cropDiseaseCounts.length ? (
          <div className="outbreak-table-wrap">
            <table className="outbreak-table">
              <thead>
                <tr>
                  <th scope="col">Crop</th>
                  <th scope="col">Predicted disease class</th>
                  <th scope="col">Scan count</th>
                </tr>
              </thead>
              <tbody>
                {analytics.cropDiseaseCounts.map((entry) => (
                  <tr key={`${entry.crop}:${entry.disease}`}>
                    <td>{entry.crop}</td>
                    <td>{entry.disease}</td>
                    <td>{entry.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="disease-analytics-empty">There is no disease-class data for this selection.</p>
        )}
        <p className="disease-analytics-disclaimer">
          Model predictions are not confirmed diagnoses or evidence of regional
          outbreaks. Location data is intentionally not exposed.
        </p>
      </section>
    </>
  );
}
