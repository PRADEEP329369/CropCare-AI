import assert from "node:assert/strict";
import { test } from "node:test";
import {
  buildScanInsights,
  buildScanTrendData,
  parseScanTimestamp
} from "../src/dashboardAnalytics.js";

const now = new Date(2026, 11, 28, 12);

test("groups actual healthy and disease scans within the selected calendar range", () => {
  const records = [
    { date_time: "28-12-2026 10:00:00 AM", disease: "Healthy leaf" },
    { date_time: "24-12-2026 10:00:00 AM", disease: "Early blight" },
    { date_time: "30-11-2026 10:00:00 AM", disease: "Healthy leaf" },
    { date_time: "01-10-2026 10:00:00 AM", disease: "Early blight" }
  ];

  const sevenDays = buildScanTrendData(records, 7, now);
  const thirtyDays = buildScanTrendData(records, 30, now);
  const ninetyDays = buildScanTrendData(records, 90, now);

  assert.equal(sevenDays.length, 2);
  assert.equal(sevenDays.reduce((count, point) => count + point.total, 0), 2);
  assert.equal(thirtyDays.reduce((count, point) => count + point.total, 0), 3);
  assert.equal(ninetyDays.reduce((count, point) => count + point.total, 0), 4);
  assert.deepEqual(
    sevenDays.map(({ healthy, diseased }) => ({ healthy, diseased })),
    [{ healthy: 0, diseased: 1 }, { healthy: 1, diseased: 0 }]
  );
});

test("summarizes crops, non-healthy classifications, and recent dated scans", () => {
  const records = [
    { crop: "Tomato", disease: "Healthy leaf", date_time: "28-12-2026 10:00:00 AM" },
    { crop: "tomato", disease: "Early blight", date_time: "27-12-2026 10:00:00 AM" },
    { crop: "Pepper", disease: "Early blight", date_time: "20-12-2026 10:00:00 AM" },
    { crop: "Tomato", disease: "Healthy leaf", date_time: "invalid date" }
  ];

  assert.deepEqual(buildScanInsights(records, now), {
    mostScannedCrop: { label: "Tomato", count: 3 },
    mostFrequentDisease: { label: "Early blight", count: 2 },
    recentScanCount: 2,
    datedScanCount: 3
  });
});

test("rejects malformed or impossible scan timestamps", () => {
  assert.equal(parseScanTimestamp("31-02-2026 10:00:00 AM"), null);
  assert.equal(parseScanTimestamp("not a timestamp"), null);
});
