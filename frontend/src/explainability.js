const UNAVAILABLE_MESSAGE =
  "The Grad-CAM overlay is unavailable for this scan. The original image and prediction are still shown.";

export function createExplainabilityView(prediction, originalImageUrl) {
  if (
    !prediction ||
    prediction.low_confidence ||
    typeof originalImageUrl !== "string" ||
    !originalImageUrl
  ) {
    return null;
  }

  const crop = typeof prediction.crop === "string" ? prediction.crop.trim() : "";
  const disease =
    typeof prediction.disease === "string" ? prediction.disease.trim() : "";
  const confidence = Number(prediction.confidence);

  if (!crop || !disease || !Number.isFinite(confidence)) {
    return null;
  }

  const overlayUrl =
    typeof prediction.gradcam_overlay === "string" &&
    prediction.gradcam_overlay.startsWith("data:image/png;base64,")
      ? prediction.gradcam_overlay
      : null;
  const predictedClass = `${crop} — ${disease}`;

  return {
    predictedClass,
    confidence: `${confidence.toFixed(2)}%`,
    originalImageUrl,
    overlayUrl,
    unavailableMessage:
      typeof prediction.gradcam_error === "string" &&
      prediction.gradcam_error.trim()
        ? prediction.gradcam_error
        : UNAVAILABLE_MESSAGE,
    description:
      `Grad-CAM highlights image features that contributed to the model's score for ${predictedClass}. ` +
      "Warmer colors indicate stronger relative contribution within this image; they are not probabilities. " +
      "This is not disease segmentation: the overlay does not confirm a disease boundary or prove disease is present in a highlighted region."
  };
}
