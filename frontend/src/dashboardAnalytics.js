const isValidRange = (rangeDays) =>
  [7, 30, 90].includes(Number(rangeDays));

export function parseScanTimestamp(value) {
  const match = String(value || "").match(
    /^(\d{1,2})-(\d{1,2})-(\d{4})(?:[ T]+(\d{1,2}):(\d{2}):(\d{2})\s*(AM|PM)?)?$/i
  );

  if (!match) return null;

  const [, dayText, monthText, yearText, hourText, minuteText, secondText, period] =
    match;
  const day = Number(dayText);
  const month = Number(monthText);
  const year = Number(yearText);
  const rawHour = Number(hourText || 0);
  const minute = Number(minuteText || 0);
  const second = Number(secondText || 0);

  if (
    month < 1 ||
    month > 12 ||
    minute > 59 ||
    second > 59 ||
    (period && (rawHour < 1 || rawHour > 12)) ||
    (!period && rawHour > 23)
  ) {
    return null;
  }

  const hour = period
    ? rawHour % 12 + (period.toUpperCase() === "PM" ? 12 : 0)
    : rawHour;
  const timestamp = new Date(year, month - 1, day, hour, minute, second);

  if (
    timestamp.getFullYear() !== year ||
    timestamp.getMonth() !== month - 1 ||
    timestamp.getDate() !== day
  ) {
    return null;
  }

  return timestamp;
}

export function isHealthyClassification(disease) {
  const condition = String(disease || "").toLowerCase();
  return condition.includes("healthy") || condition.includes("healty");
}

export function buildScanTrendData(records, rangeDays, now = new Date()) {
  const dayCount = isValidRange(rangeDays) ? Number(rangeDays) : 7;
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const rangeStart = new Date(today);
  rangeStart.setDate(rangeStart.getDate() - dayCount + 1);
  const pointsByDate = new Map();

  (Array.isArray(records) ? records : []).forEach((scan) => {
    const timestamp = parseScanTimestamp(scan.date_time);
    if (!timestamp || timestamp < rangeStart || timestamp > now) return;

    const day = new Date(
      timestamp.getFullYear(),
      timestamp.getMonth(),
      timestamp.getDate()
    );
    const dateKey = [
      day.getFullYear(),
      String(day.getMonth() + 1).padStart(2, "0"),
      String(day.getDate()).padStart(2, "0")
    ].join("-");
    const point = pointsByDate.get(dateKey) || {
      date: day.toLocaleDateString(undefined, {
        month: "short",
        day: "numeric"
      }),
      timestamp: day.getTime(),
      healthy: 0,
      diseased: 0,
      total: 0
    };

    if (isHealthyClassification(scan.disease)) {
      point.healthy += 1;
    } else {
      point.diseased += 1;
    }

    point.total += 1;
    pointsByDate.set(dateKey, point);
  });

  return [...pointsByDate.values()].sort((a, b) => a.timestamp - b.timestamp);
}

export function buildScanInsights(records, now = new Date()) {
  const cropCounts = new Map();
  const diseaseCounts = new Map();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const recentStart = new Date(today);
  recentStart.setDate(recentStart.getDate() - 6);
  let datedScanCount = 0;
  let recentScanCount = 0;

  (Array.isArray(records) ? records : []).forEach((scan) => {
    const crop = String(scan.crop || "").trim();
    if (crop) {
      const key = crop.toLowerCase();
      const entry = cropCounts.get(key) || { label: crop, count: 0 };
      entry.count += 1;
      cropCounts.set(key, entry);
    }

    const disease = String(scan.disease || "").trim();
    if (disease && !isHealthyClassification(disease)) {
      const key = disease.toLowerCase();
      const entry = diseaseCounts.get(key) || { label: disease, count: 0 };
      entry.count += 1;
      diseaseCounts.set(key, entry);
    }

    const timestamp = parseScanTimestamp(scan.date_time);
    if (!timestamp || timestamp > now) return;

    datedScanCount += 1;
    if (timestamp >= recentStart) recentScanCount += 1;
  });

  const mostFrequent = (counts) =>
    [...counts.values()].sort((a, b) => b.count - a.count)[0] || null;

  return {
    mostScannedCrop: mostFrequent(cropCounts),
    mostFrequentDisease: mostFrequent(diseaseCounts),
    recentScanCount,
    datedScanCount
  };
}
