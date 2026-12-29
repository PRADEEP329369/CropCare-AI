import assert from "node:assert/strict";
import test from "node:test";
import { buildDiseaseAnalytics } from "../src/diseaseAnalytics.js";

const records = [
  { crop: "Tomato", disease: "Early blight" },
  { crop: "Tomato", disease: "Early blight" },
  { crop: "Tomato", disease: "Healthy leaf" },
  { crop: "Brinjal", disease: "Leaf curl" }
];

test("counts only actual matching model records and separates healthy classes", () => {
  const result = buildDiseaseAnalytics(records);
  assert.equal(result.filteredScanCount, 4);
  assert.equal(result.healthyClassificationCount, 1);
  assert.equal(result.diseaseClassCount, 2);
  assert.deepEqual(result.diseaseCounts[0], {
    name: "Early blight",
    count: 2
  });
});

test("applies crop and disease filters without creating geographic data", () => {
  const result = buildDiseaseAnalytics(records, "Tomato", "Early blight");
  assert.equal(result.filteredScanCount, 2);
  assert.deepEqual(result.cropDiseaseCounts, [
    { crop: "Tomato", disease: "Early blight", count: 2 }
  ]);
  assert.equal(result.location, undefined);
});
