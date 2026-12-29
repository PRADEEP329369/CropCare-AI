import assert from "node:assert/strict";
import test from "node:test";
import { buildScanReportHtml } from "../src/scanReport.js";

test("scan report includes the available scan details, image, and verified guidance", () => {
  const html = buildScanReportHtml({
    result: {
      crop: "Tomato",
      disease: "Early blight",
      confidence: 91.234,
      is_healthy: false,
      scan_date_time: "28-12-2026 08:15:00 PM",
      information: {
        description: "Brown spots on leaves",
        symptoms: "Dark ringed lesions",
        care: "Catalog care information",
        prevention: "Rotate crops"
      }
    },
    preview: "blob:http://localhost/image-id",
    recommendations: [
      {
        category: "treatment",
        content: "Use reviewed guidance",
        sources: [
          {
            title: "Source title",
            organization: "Research group",
            evidence: "Reviewed evidence"
          }
        ]
      }
    ]
  });

  assert.match(html, /Tomato/);
  assert.match(html, /Early blight/);
  assert.match(html, /91\.23%/);
  assert.match(html, /28-12-2026 08:15:00 PM/);
  assert.match(html, /blob:http:\/\/localhost\/image-id/);
  assert.match(html, /Brown spots on leaves/);
  assert.match(html, /Use reviewed guidance/);
  assert.match(html, /Rotate crops/);
  assert.match(html, /not a direct measurement of plant health/);
});

test("scan report escapes supplied text and states when information is unavailable", () => {
  const html = buildScanReportHtml({
    result: {
      crop: "<script>alert(1)</script>",
      disease: "Unknown",
      confidence: "not-a-number",
      low_confidence: true,
      information: null
    }
  });

  assert.match(html, /&lt;script&gt;alert\(1\)&lt;\/script&gt;/);
  assert.doesNotMatch(html, /<script>alert\(1\)<\/script>/);
  assert.match(html, /No uploaded plant image is available/);
  assert.match(html, /No verified treatment recommendations are available/);
  assert.match(html, /No prevention information was returned/);
  assert.match(html, /Unavailable/);
});
