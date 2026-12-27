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
const { OutbreakIntelligenceView } = await vite.ssrLoadModule(
  "/src/OutbreakIntelligence.jsx"
);

after(async () => {
  await vite.close();
});

const coverage = {
  stored_scan_count: 4,
  included_ai_prediction_count: 3,
  excluded_low_confidence_count: 1,
  excluded_invalid_confidence_count: 0,
  excluded_unmapped_class_count: 0,
  timezone_aware_timestamp_count: 2,
  included_timezone_aware_timestamp_count: 2,
  missing_timestamp_count: 2,
  invalid_or_timezone_naive_timestamp_count: 0,
  geographic_observation_count: 0,
  geographic_data_status: "not_collected"
};

const realSummary = {
  summary_version: "crop-disease-observation-summary-v1",
  dataset_kind: "real_ai_predictions",
  is_synthetic: false,
  disclaimer:
    "AI-predicted observations only—not confirmed disease cases, prevalence, or outbreaks.",
  limitations:
    "This research demonstration does not detect or predict outbreaks.",
  analysis_status: "insufficient_data",
  sufficiency_message:
    "Insufficient geographic and temporal data for outbreak analysis",
  coverage,
  observation_groups: [
    {
      crop: "Brinjal",
      model_class_label: "Brinjal__Early_blight",
      classification_type: "other_model_class",
      count: 2
    },
    {
      crop: "Mung_bean",
      model_class_label: "Mung_bean__caterpillars",
      classification_type: "pest_prediction",
      count: 1
    }
  ],
  daily_observation_counts: [],
  synthetic_area_groups: []
};

test("real view identifies AI predictions and insufficient geographic-temporal data", () => {
  const markup = renderToStaticMarkup(
    createElement(OutbreakIntelligenceView, {
      mode: "real",
      onModeChange: () => {},
      summary: realSummary,
      loading: false,
      error: "",
      onRetry: () => {}
    })
  );

  assert.match(markup, /AI-PREDICTED OBSERVATIONS/);
  assert.match(markup, /Insufficient geographic and temporal data for outbreak analysis/);
  assert.match(markup, /Brinjal__Early_blight/);
  assert.match(markup, /Mung_bean__caterpillars/);
  assert.match(markup, /Pest-class prediction/);
  assert.doesNotMatch(markup, /SYNTHETIC DEMONSTRATION – NOT REAL DATA/);
  assert.doesNotMatch(markup, /confirmed disease cases<\/td>/);
});

test("synthetic view keeps the prominent label and isolated illustrative groupings", () => {
  const summary = {
    ...realSummary,
    dataset_kind: "synthetic_demonstration",
    is_synthetic: true,
    analysis_status: "synthetic_demonstration_only",
    sufficiency_message:
      "Synthetic groupings illustrate data display only; they are not evidence of real disease activity.",
    coverage: {
      ...coverage,
      geographic_observation_count: 1,
      geographic_data_status: "synthetic_only"
    },
    observation_groups: [
      {
        crop: "Brinjal",
        model_class_label: "Brinjal__Early_blight",
        classification_type: "other_model_class",
        count: 1
      }
    ],
    daily_observation_counts: [
      {
        date_utc: "2025-04-01",
        crop: "Brinjal",
        model_class_label: "Brinjal__Early_blight",
        count: 1
      }
    ],
    synthetic_area_groups: [
      {
        synthetic_area: "Illustrative area A",
        crop: "Brinjal",
        model_class_label: "Brinjal__Early_blight",
        count: 1
      }
    ]
  };

  const markup = renderToStaticMarkup(
    createElement(OutbreakIntelligenceView, {
      mode: "synthetic",
      onModeChange: () => {},
      summary,
      loading: false,
      error: "",
      onRetry: () => {}
    })
  );

  assert.match(markup, /SYNTHETIC DEMONSTRATION – NOT REAL DATA/);
  assert.match(markup, /Synthetic area groupings \(illustrative only\)/);
  assert.match(markup, /Synthetic date groupings \(UTC; illustrative only\)/);
  assert.match(markup, /Illustrative area A/);
  assert.match(markup, /2025-04-01/);
  assert.match(markup, /does not detect or predict outbreaks/);
});

test("empty real summaries render a no-observation state, not an outbreak claim", () => {
  const markup = renderToStaticMarkup(
    createElement(OutbreakIntelligenceView, {
      mode: "real",
      onModeChange: () => {},
      summary: { ...realSummary, observation_groups: [] },
      loading: false,
      error: "",
      onRetry: () => {}
    })
  );

  assert.match(markup, /No AI-predicted observations meet the summary criteria/);
  assert.doesNotMatch(markup, /outbreak alert/i);
});
