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
const { default: TreatmentRecommendations } = await vite.ssrLoadModule(
  "/src/TreatmentRecommendations.jsx"
);

after(async () => {
  await vite.close();
});

const props = {
  plantRecord: {
    plant: { crop: "Brinjal" },
    scans: [{
      id: 12,
      crop: "Brinjal",
      disease: "Leaf curl",
      confidence: "85.00%"
    }],
    recommendations: []
  },
  scanId: "",
  onScanIdChange: () => {},
  onRequest: () => {},
  loading: false,
  result: null
};

test("shows unavailable result, category labels, and diagnosis disclaimer", () => {
  const markup = renderToStaticMarkup(
    createElement(TreatmentRecommendations, {
      ...props,
      result: {
        status: "unavailable",
        message: "No verified recommendation available"
      }
    })
  );

  assert.match(markup, /No verified recommendation available/);
  assert.match(markup, /Prevention/);
  assert.match(markup, /Cultural practices/);
  assert.match(markup, /Monitoring/);
  assert.match(markup, /Treatment/);
  assert.match(markup, /not a confirmed diagnosis/);
  assert.match(markup, /environmental risk assessment is not a diagnosis/);
});

test("renders saved category, citation, catalog version, and timestamp", () => {
  const markup = renderToStaticMarkup(
    createElement(TreatmentRecommendations, {
      ...props,
      plantRecord: {
        ...props.plantRecord,
        recommendations: [{
          id: 3,
          category: "prevention",
          content: "Reviewed recommendation text.",
          sources_json: JSON.stringify([{
            title: "Crop-specific source",
            organization: "Extension service",
            url: "https://example.org/source",
            evidence: "Evidence applies to this host."
          }]),
          rule_set_version: "treatment-recommendations-v1",
          created_at_utc: "2026-12-27T12:00:00+00:00"
        }]
      }
    })
  );

  assert.match(markup, /Reviewed recommendation text/);
  assert.match(markup, /Crop-specific source/);
  assert.match(markup, /https:\/\/example\.org\/source/);
  assert.match(markup, /treatment-recommendations-v1/);
  assert.match(markup, /2026-12-27T12:00:00/);
});
