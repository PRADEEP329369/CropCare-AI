import assert from "node:assert/strict";
import test from "node:test";

import {
  severityLabel,
  severitySourceLabel,
  validationStatusLabel
} from "../src/severity.js";

test("formats manual severity and preserves source and review provenance", () => {
  assert.equal(severityLabel("not_assessable"), "Not assessable");
  assert.equal(severitySourceLabel("manual"), "Manual expert assessment");
  assert.equal(validationStatusLabel("expert_reviewed"), "Expert reviewed");
});

test("distinguishes future AI records and safely labels unknown legacy values", () => {
  assert.equal(severitySourceLabel("ai"), "AI-generated assessment");
  assert.equal(
    severitySourceLabel("legacy_unknown"),
    "Legacy assessment — source unknown"
  );
  assert.equal(severityLabel("unexpected"), "Unknown severity");
  assert.equal(validationStatusLabel("unexpected"), "Validation status unknown");
});
