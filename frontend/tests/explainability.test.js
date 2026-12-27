import assert from "node:assert/strict";
import test from "node:test";

import { createExplainabilityView } from "../src/explainability.js";

test("pairs the original upload and overlay with the displayed prediction", () => {
  const view = createExplainabilityView(
    {
      crop: "Tomato",
      disease: "Late blight",
      confidence: 87.126,
      gradcam_overlay: "data:image/png;base64,aGVhdG1hcA=="
    },
    "blob:uploaded-leaf"
  );

  assert.equal(view.predictedClass, "Tomato — Late blight");
  assert.equal(view.confidence, "87.13%");
  assert.equal(view.originalImageUrl, "blob:uploaded-leaf");
  assert.equal(view.overlayUrl, "data:image/png;base64,aGVhdG1hcA==");
  assert.match(view.description, /not probabilities/);
  assert.match(view.description, /image features that contributed/);
  assert.match(view.description, /not disease segmentation/);
  assert.match(view.description, /overlay does not confirm a disease boundary/);
  assert.match(view.description, /prove disease is present/);
});

test("keeps the original image visible when Grad-CAM is unavailable", () => {
  const view = createExplainabilityView(
    {
      crop: "Tomato",
      disease: "Healthy",
      confidence: 91,
      gradcam_overlay: null,
      gradcam_error: "Unsupported model architecture."
    },
    "blob:uploaded-leaf"
  );

  assert.equal(view.originalImageUrl, "blob:uploaded-leaf");
  assert.equal(view.overlayUrl, null);
  assert.equal(view.unavailableMessage, "Unsupported model architecture.");
});

test("does not render evidence for low-confidence or incomplete predictions", () => {
  assert.equal(
    createExplainabilityView(
      { low_confidence: true, confidence: 45 },
      "blob:uploaded-leaf"
    ),
    null
  );
  assert.equal(
    createExplainabilityView(
      { crop: "Tomato", disease: "Healthy", confidence: "invalid" },
      "blob:uploaded-leaf"
    ),
    null
  );
});
