import assert from "node:assert/strict";
import { after, test } from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { fileURLToPath } from "node:url";
import { createServer } from "vite";

const vite = await createServer({
  configFile: fileURLToPath(new URL("../vite.config.js", import.meta.url)),
  server: { middlewareMode: true },
  appType: "custom"
});
const { default: EnvironmentalRiskPanel } = await vite.ssrLoadModule(
  "/src/EnvironmentalRiskPanel.jsx"
);

after(async () => {
  await vite.close();
});

test("renders stale observations, unavailable rules, evidence, and attribution", () => {
  const markup = renderToStaticMarkup(
    createElement(EnvironmentalRiskPanel, {
      plantRecord: {
        scans: [{ id: 8, date_time: "legacy scan time" }],
        environmental_observations: [{
          id: 7,
          source: "Open-Meteo",
          data_kind: "model_estimate",
          quality_status: "stale",
          temperature_c: 21.2,
          relative_humidity_percent: null,
          rainfall_mm: 0,
          valid_at_utc: "2026-12-26T11:45:00+00:00",
          location_precision: "coarse_0.1_degree_grid"
        }],
        environmental_risk_assessments: [
          {
            id: 9,
            disease: "Downy Mildew",
            assessment_status: "insufficient_data",
            risk_level: "insufficient_data",
            rule_set_version: "environmental-rules-v1",
            assessed_at_utc: "2026-12-26T12:00:00+00:00",
            observation_ids: [7],
            evidence_json: JSON.stringify({
              reason: "Leaf-wetness duration is unavailable.",
              factors: [{
                name: "Humidity and moisture duration",
                source_basis: "Weather values do not establish leaf wetness.",
                observed: { value: 81, unit: "percent" }
              }],
              sources: [{
                title: "Host-specific research",
                url: "https://example.org/research",
                evidence: "The host was verified."
              }]
            })
          },
          {
            id: 10,
            disease: "Anthracnose",
            assessment_status: "rule_unavailable",
            risk_level: "rule_unavailable",
            rule_set_version: "environmental-rules-v1",
            assessed_at_utc: "2026-12-26T12:00:00+00:00",
            observation_ids: [7],
            evidence_json: JSON.stringify({
              reason: "No supported crop-specific rule is available.",
              factors: [],
              sources: []
            })
          }
        ]
      },
      latitude: "",
      onLatitudeChange: () => {},
      longitude: "",
      onLongitudeChange: () => {},
      scanId: "",
      onScanIdChange: () => {},
      consent: false,
      onConsentChange: () => {},
      saving: false,
      message: "",
      onSubmit: () => {}
    })
  );

  assert.match(markup, /not a disease diagnosis/);
  assert.match(markup, /Stale weather data/);
  assert.match(markup, /Not available/);
  assert.match(markup, /Insufficient data/);
  assert.match(markup, /Rule unavailable/);
  assert.match(markup, /Supporting observation\(s\): #7/);
  assert.match(markup, /Leaf-wetness duration is unavailable/);
  assert.match(markup, /Host-specific research/);
  assert.match(markup, /https:\/\/example\.org\/research/);
  assert.match(markup, /https:\/\/open-meteo\.com\//);
  assert.match(markup, /https:\/\/creativecommons\.org\/licenses\/by\/4\.0\//);
});
