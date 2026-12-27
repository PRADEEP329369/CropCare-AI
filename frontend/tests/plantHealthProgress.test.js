import assert from "node:assert/strict";
import { after, test } from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { fileURLToPath } from "node:url";
import { createServer } from "vite";

const vite = await createServer({
  configFile: fileURLToPath(new URL("../vite.config.js", import.meta.url)),
  server: { middlewareMode: true, hmr: false },
  appType: "custom"
});
const { PlantHealthProgressView } = await vite.ssrLoadModule(
  "/src/PlantHealthProgress.jsx"
);

after(async () => {
  await vite.close();
});

const baseData = {
  history_status: "insufficient_history",
  message: "Insufficient historical observations for comparison.",
  disclaimer:
    "Historical observations only; not a diagnosis or a prediction of future disease progression.",
  plant_association_caveat:
    "Plant association reflects current assignments only.",
  order_basis: "database_record_order_timestamps_incomplete",
  scans: [],
  excluded_scans: [],
  category_changes: [],
  expert_severity_assessments: [],
  excluded_severity_assessments: [],
  forecast: null
};

test("renders the insufficient-history state and no-scan empty state", () => {
  const markup = renderToStaticMarkup(
    createElement(PlantHealthProgressView, {
      data: baseData,
      loading: false,
      error: ""
    })
  );

  assert.match(markup, /Insufficient historical observations for comparison\./);
  assert.match(markup, /No scans are currently linked to this plant/);
  assert.match(markup, /not a diagnosis or a prediction of future disease progression/);
});

test("shows model confidence, uncertain timestamps, and separate expert severity", () => {
  const markup = renderToStaticMarkup(
    createElement(PlantHealthProgressView, {
      data: {
        ...baseData,
        scans: [{
          id: 12,
          crop: "Brinjal",
          disease: "Leaf curl",
          model_confidence: "85.00%",
          recorded_at_utc: null,
          date_time: "26-12-2026 10:00:00 AM",
          timestamp_status: "missing"
        }],
        expert_severity_assessments: [{
          id: 5,
          scan_id: 12,
          severity: "mild",
          assessor: "reviewer",
          method: "expert visual review",
          assessed_at_utc: "2026-12-26T11:00:00",
          timestamp_status: "timezone_unknown_or_invalid"
        }]
      },
      loading: false,
      error: ""
    })
  );

  assert.match(markup, /Predicted category: Leaf curl/);
  assert.match(markup, /Model confidence: 85\.00%/);
  assert.match(markup, /Recorded time \(timezone not recorded\)/);
  assert.match(markup, /Expert-reviewed severity assessments/);
  assert.match(markup, /timezone unknown/);
  assert.match(markup, /These are separate expert records/);
  assert.doesNotMatch(markup, /health score|forecast|improved|worsened/i);
});

test("describes category changes without labeling health outcomes", () => {
  const markup = renderToStaticMarkup(
    createElement(PlantHealthProgressView, {
      data: {
        ...baseData,
        history_status: "historical_comparison_available",
        order_basis: "recorded_at_utc",
        scans: [
          {
            id: 3,
            crop: "Brinjal",
            disease: "Leaf curl",
            model_confidence: "80.00%",
            recorded_at_utc: "2026-12-26T10:00:00+00:00",
            timestamp_status: "timezone_aware"
          },
          {
            id: 8,
            crop: "Brinjal",
            disease: "Healthy leaf",
            model_confidence: "81.00%",
            recorded_at_utc: "2026-12-27T10:00:00+00:00",
            timestamp_status: "timezone_aware"
          }
        ],
        category_changes: [{
          change_type: "predicted_category_changed",
          from_scan_id: 3,
          from_category: "Leaf curl",
          to_scan_id: 8,
          to_category: "Healthy leaf"
        }]
      },
      loading: false,
      error: ""
    })
  );

  assert.match(markup, /Historical category changes/);
  assert.match(markup, /Predicted category changed from/);
  assert.match(markup, /Recorded at \(UTC\)/);
  assert.doesNotMatch(markup, /health score|forecast|improved|worsened/i);
});

test("renders an explicit API error", () => {
  const markup = renderToStaticMarkup(
    createElement(PlantHealthProgressView, {
      data: null,
      loading: false,
      error: "Plant profile not found."
    })
  );

  assert.match(markup, /role="alert"/);
  assert.match(markup, /Plant profile not found/);
});
