import assert from "node:assert/strict";
import test from "node:test";
import {
  compareDiseaseClassifications,
  confidencePercent
} from "../src/plantComparison.js";

test("parses scan confidence from API history values", () => {
  assert.equal(confidencePercent({ confidence: "82.50%" }), 82.5);
  assert.equal(confidencePercent({ confidence: 0 }), 0);
  assert.equal(confidencePercent({ confidence: "not recorded" }), null);
  assert.equal(confidencePercent({ confidence: "120%" }), null);
});

test("compares normalized disease labels without inferring plant recovery", () => {
  assert.equal(
    compareDiseaseClassifications(
      { disease: "Early Blight " },
      { disease: "early blight" }
    ),
    true
  );
  assert.equal(
    compareDiseaseClassifications(
      { disease: "Healthy leaf" },
      { disease: "Leaf spot" }
    ),
    false
  );
  assert.equal(compareDiseaseClassifications({}, { disease: "Leaf spot" }), null);
});
