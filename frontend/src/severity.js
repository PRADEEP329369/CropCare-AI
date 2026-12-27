export const severityOptions = [
  { value: "mild", label: "Mild" },
  { value: "moderate", label: "Moderate" },
  { value: "severe", label: "Severe" },
  { value: "not_assessable", label: "Not assessable" }
];

const severityLabels = new Map(
  severityOptions.map(({ value, label }) => [value, label])
);

const sourceLabels = new Map([
  ["manual", "Manual expert assessment"],
  ["ai", "AI-generated assessment"],
  ["legacy_unknown", "Legacy assessment — source unknown"]
]);

const validationStatusLabels = new Map([
  ["expert_reviewed", "Expert reviewed"],
  ["not_validated", "Not validated"],
  ["unknown", "Validation status unknown"]
]);

export function severityLabel(value) {
  return severityLabels.get(value) || "Unknown severity";
}

export function severitySourceLabel(value) {
  return sourceLabels.get(value) || "Assessment source unknown";
}

export function validationStatusLabel(value) {
  return validationStatusLabels.get(value) || "Validation status unknown";
}
