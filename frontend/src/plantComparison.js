export function confidencePercent(scan) {
  const confidence = Number(String(scan?.confidence ?? "").replace("%", ""));
  return Number.isFinite(confidence) && confidence >= 0 && confidence <= 100
    ? confidence
    : null;
}

export function compareDiseaseClassifications(firstScan, secondScan) {
  const firstDisease = String(firstScan?.disease || "").trim().toLowerCase();
  const secondDisease = String(secondScan?.disease || "").trim().toLowerCase();

  if (!firstDisease || !secondDisease) return null;
  return firstDisease === secondDisease;
}
