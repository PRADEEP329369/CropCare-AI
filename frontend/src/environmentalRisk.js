const statusLabels = {
  available: "Available",
  partial: "Partial weather data",
  stale: "Stale weather data",
  model_estimate: "Model estimate",
  observed: "Observed",
  forecast: "Forecast",
  reanalysis: "Reanalysis",
  legacy_unknown: "Legacy data status unknown",
  rule_unavailable: "Rule unavailable",
  insufficient_data: "Insufficient data",
  evaluated: "Evaluated"
};

export const environmentalRiskDisclaimer =
  "Weather favorability is not a disease diagnosis and does not confirm that a disease is present. Weather values are gridded model estimates, not measurements from this plant.";

export function environmentalStatusLabel(status) {
  return statusLabels[status] || "Status unavailable";
}

export function formatEnvironmentalValue(value, unit) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "Not available";
  }
  return `${value.toFixed(1)} ${unit}`;
}

export function readEnvironmentalEvidence(evidenceJson) {
  if (typeof evidenceJson !== "string") {
    return { error: "Evidence details are unavailable." };
  }
  try {
    const evidence = JSON.parse(evidenceJson);
    if (!evidence || typeof evidence !== "object" || Array.isArray(evidence)) {
      return { error: "Evidence details are unavailable." };
    }
    return evidence;
  } catch {
    return { error: "Evidence details could not be read." };
  }
}
