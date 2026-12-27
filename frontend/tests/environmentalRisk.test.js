import assert from "node:assert/strict";
import test from "node:test";

import {
  environmentalStatusLabel,
  formatEnvironmentalValue,
  readEnvironmentalEvidence,
  environmentalRiskDisclaimer
} from "../src/environmentalRisk.js";

test("shows explicit environmental data and rule states", () => {
  assert.equal(environmentalStatusLabel("available"), "Available");
  assert.equal(environmentalStatusLabel("stale"), "Stale weather data");
  assert.equal(environmentalStatusLabel("insufficient_data"), "Insufficient data");
  assert.equal(environmentalStatusLabel("rule_unavailable"), "Rule unavailable");
});

test("does not render missing or invalid measurements as fabricated values", () => {
  assert.equal(formatEnvironmentalValue(21.25, "degC"), "21.3 degC");
  assert.equal(formatEnvironmentalValue(null, "mm"), "Not available");
  assert.equal(formatEnvironmentalValue(Number.NaN, "mm"), "Not available");
});

test("reads risk evidence and reports malformed evidence explicitly", () => {
  assert.deepEqual(
    readEnvironmentalEvidence('{"reason":"Leaf wetness is not available."}'),
    { reason: "Leaf wetness is not available." }
  );
  assert.deepEqual(readEnvironmentalEvidence("{"), {
    error: "Evidence details could not be read."
  });
});

test("disclaims diagnosis and distinguishes model weather estimates", () => {
  assert.match(environmentalRiskDisclaimer, /not a disease diagnosis/);
  assert.match(environmentalRiskDisclaimer, /model estimates/);
});
