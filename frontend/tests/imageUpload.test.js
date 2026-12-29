import assert from "node:assert/strict";
import test from "node:test";
import {
  MAX_IMAGE_SIZE_BYTES,
  validatePlantImage
} from "../src/imageUpload.js";

test("validates the supported image types and backend size boundary", () => {
  assert.equal(
    validatePlantImage({ type: "image/jpeg", size: MAX_IMAGE_SIZE_BYTES }),
    ""
  );
  assert.equal(
    validatePlantImage({ type: "image/png", size: 1024 }),
    ""
  );
  assert.match(
    validatePlantImage({ type: "image/jpeg", size: MAX_IMAGE_SIZE_BYTES + 1 }),
    /10 MB/
  );
  assert.match(
    validatePlantImage({ type: "image/gif", size: 100 }),
    /JPG or PNG/
  );
  assert.match(validatePlantImage({ type: "image/png", size: 0 }), /empty/);
});
