import assert from "node:assert/strict";
import { test } from "node:test";
import { getRequestErrorMessage } from "../src/requestErrors.js";

test("uses a non-empty API detail when it is a string", () => {
  assert.equal(
    getRequestErrorMessage(
      { response: { data: { detail: "History is unavailable." } } },
      "Fallback message."
    ),
    "History is unavailable."
  );
});

test("uses a helpful fallback when an API error has no usable detail", () => {
  const fallback = "History could not be loaded. Check the backend connection.";
  assert.equal(getRequestErrorMessage(new Error("network error"), fallback), fallback);
  assert.equal(
    getRequestErrorMessage(
      { response: { data: { detail: ["invalid response"] } } },
      fallback
    ),
    fallback
  );
});
