import { isHealthyClassification } from "./dashboardAnalytics.js";

export function buildDiseaseAnalytics(
  records,
  cropFilter = "all",
  diseaseFilter = "all"
) {
  const scans = Array.isArray(records) ? records : [];
  const crops = [...new Set(
    scans.map((scan) => String(scan.crop || "").trim()).filter(Boolean)
  )].sort((a, b) => a.localeCompare(b));
  const conditions = [...new Set(
    scans.map((scan) => String(scan.disease || "").trim()).filter(Boolean)
  )].sort((a, b) => a.localeCompare(b));

  const filtered = scans.filter((scan) => {
    const cropMatches =
      cropFilter === "all" ||
      String(scan.crop || "").trim().toLowerCase() === cropFilter.toLowerCase();
    const diseaseMatches =
      diseaseFilter === "all" ||
      String(scan.disease || "").trim().toLowerCase() ===
        diseaseFilter.toLowerCase();
    return cropMatches && diseaseMatches;
  });

  const diseaseCounts = new Map();
  const cropDiseaseCounts = new Map();
  filtered.forEach((scan) => {
    const crop = String(scan.crop || "").trim() || "Unknown crop";
    const disease = String(scan.disease || "").trim();
    if (!disease || isHealthyClassification(disease)) return;

    const diseaseKey = disease.toLowerCase();
    const diseaseCount = diseaseCounts.get(diseaseKey) || {
      name: disease,
      count: 0
    };
    diseaseCount.count += 1;
    diseaseCounts.set(diseaseKey, diseaseCount);

    const pairKey = `${crop.toLowerCase()}::${diseaseKey}`;
    const pair = cropDiseaseCounts.get(pairKey) || {
      crop,
      disease,
      count: 0
    };
    pair.count += 1;
    cropDiseaseCounts.set(pairKey, pair);
  });

  return {
    crops,
    conditions,
    filteredScanCount: filtered.length,
    healthyClassificationCount: filtered.filter((scan) =>
      isHealthyClassification(scan.disease)
    ).length,
    diseaseClassCount: diseaseCounts.size,
    diseaseCounts: [...diseaseCounts.values()].sort(
      (a, b) => b.count - a.count || a.name.localeCompare(b.name)
    ),
    cropDiseaseCounts: [...cropDiseaseCounts.values()].sort(
      (a, b) => b.count - a.count || a.crop.localeCompare(b.crop)
    )
  };
}
