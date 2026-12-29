import asyncio
import base64
from io import BytesIO
import unittest
from unittest.mock import patch

import numpy as np
import tensorflow as tf
from fastapi import HTTPException, UploadFile
from PIL import Image
from starlette.datastructures import Headers

from backend.main import (
    MAX_IMAGE_UPLOAD_BYTES,
    generate_gradcam_overlay,
    predict,
)


def build_gradcam_test_model():
    inputs = tf.keras.Input(shape=(16, 16, 3))
    convolution = tf.keras.layers.Conv2D(
        2,
        kernel_size=1,
        use_bias=True,
        name="test_conv",
    )
    activations = tf.keras.layers.ReLU(name="test_relu")(convolution(inputs))
    backbone = tf.keras.Model(inputs, activations, name="test_backbone")

    model_inputs = tf.keras.Input(shape=(16, 16, 3))
    features = backbone(model_inputs)
    pooled = tf.keras.layers.GlobalAveragePooling2D()(features)
    classifier = tf.keras.layers.Dense(2, use_bias=True)
    outputs = classifier(pooled)
    model = tf.keras.Model(model_inputs, outputs)

    convolution.set_weights(
        [
            np.ones((1, 1, 3, 2), dtype=np.float32),
            np.ones((2,), dtype=np.float32),
        ]
    )
    classifier.set_weights(
        [
            np.asarray([[1, -1], [1, -1]], dtype=np.float32),
            np.zeros((2,), dtype=np.float32),
        ]
    )
    return model


def make_upload(image_bytes, content_type="image/png"):
    return UploadFile(
        file=BytesIO(image_bytes),
        filename="leaf.png",
        headers=Headers({"content-type": content_type}),
    )


def make_png(width=23, height=17):
    image = Image.new("RGB", (width, height), color=(100, 160, 80))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue(), image


def make_jpeg(width=23, height=17):
    image = Image.new("RGB", (width, height), color=(100, 160, 80))
    buffer = BytesIO()
    image.save(buffer, format="JPEG")
    return buffer.getvalue(), image


class ExplainabilityTests(unittest.TestCase):
    def test_gradcam_returns_a_sized_png_overlay(self):
        model = build_gradcam_test_model()
        image = Image.new("RGB", (23, 17), color=(100, 160, 80))
        image_array = np.linspace(
            0,
            255,
            num=16 * 16 * 3,
            dtype=np.float32,
        ).reshape((1, 16, 16, 3))

        overlay_url = generate_gradcam_overlay(
            model,
            image_array,
            image,
            0,
        )

        self.assertTrue(overlay_url.startswith("data:image/png;base64,"))
        encoded_image = overlay_url.split(",", 1)[1]
        overlay = Image.open(BytesIO(base64.b64decode(encoded_image)))
        self.assertEqual(overlay.size, image.size)
        self.assertEqual(overlay.mode, "RGB")
        self.assertGreater(np.std(np.asarray(overlay)), 0)

    def test_gradcam_rejects_unsupported_model_and_invalid_inputs(self):
        unsupported_model = tf.keras.Sequential(
            [
                tf.keras.Input(shape=(16, 16, 3)),
                tf.keras.layers.Flatten(),
                tf.keras.layers.Dense(2),
            ]
        )
        image = Image.new("RGB", (16, 16), color=(100, 160, 80))
        image_array = np.ones((1, 16, 16, 3), dtype=np.float32)

        with self.assertRaisesRegex(ValueError, "does not expose"):
            generate_gradcam_overlay(
                unsupported_model,
                image_array,
                image,
                0,
            )

        with self.assertRaisesRegex(ValueError, "class index"):
            generate_gradcam_overlay(
                build_gradcam_test_model(),
                image_array,
                image,
                2,
            )

        image_array[0, 0, 0, 0] = np.nan
        with self.assertRaisesRegex(ValueError, "image input"):
            generate_gradcam_overlay(
                build_gradcam_test_model(),
                image_array,
                image,
                0,
            )

        with self.assertRaisesRegex(ValueError, "image input"):
            generate_gradcam_overlay(
                build_gradcam_test_model(),
                np.empty((1, 0, 16, 3), dtype=np.float32),
                image,
                0,
            )

        zero_gradient_model = build_gradcam_test_model()
        zero_gradient_model.layers[-1].set_weights(
            [
                np.zeros((2, 2), dtype=np.float32),
                np.zeros((2,), dtype=np.float32),
            ]
        )
        with self.assertRaisesRegex(ValueError, "usable heatmap"):
            generate_gradcam_overlay(
                zero_gradient_model,
                np.ones((1, 16, 16, 3), dtype=np.float32),
                image,
                0,
            )

    def test_gradcam_rejects_non_finite_features_and_uniform_heatmaps(self):
        image = Image.new("RGB", (16, 16), color=(100, 160, 80))
        image_array = np.ones((1, 16, 16, 3), dtype=np.float32)

        invalid_feature_model = build_gradcam_test_model()
        invalid_feature_model.layers[1].set_weights(
            [
                np.full((1, 1, 3, 2), np.nan, dtype=np.float32),
                np.ones((2,), dtype=np.float32),
            ]
        )
        with self.assertRaisesRegex(ValueError, "invalid Grad-CAM feature maps"):
            generate_gradcam_overlay(
                invalid_feature_model,
                image_array,
                image,
                0,
            )

        with self.assertRaisesRegex(ValueError, "usable heatmap"):
            generate_gradcam_overlay(
                build_gradcam_test_model(),
                image_array,
                image,
                0,
            )

    def test_prediction_keeps_gradcam_tied_to_uploaded_image_and_class(self):
        image_bytes, original_image = make_png()

        class FixedModel:
            def predict(self, image_array, verbose=0):
                if image_array.shape != (1, 160, 160, 3) or verbose != 0:
                    raise AssertionError("Unexpected prediction input.")
                return np.asarray([[0.15, 0.85]], dtype=np.float32)

        with (
            patch("backend.main.load_model", return_value=(
                FixedModel(),
                ["Tomato__healthy", "Tomato__late_blight"],
            )),
            patch("backend.main.save_prediction") as save_prediction,
            patch(
                "backend.main.generate_gradcam_overlay",
                return_value="data:image/png;base64,b3ZlcmxheQ==",
            ) as gradcam,
        ):
            result = asyncio.run(predict(make_upload(image_bytes)))

        self.assertEqual(result["disease"], "late blight")
        self.assertEqual(result["confidence"], 85.0)
        self.assertEqual(result["gradcam_overlay"], "data:image/png;base64,b3ZlcmxheQ==")
        self.assertIsNone(result["gradcam_error"])
        self.assertEqual(gradcam.call_args.args[3], 1)
        self.assertEqual(gradcam.call_args.args[2].size, original_image.size)
        np.testing.assert_array_equal(
            np.asarray(gradcam.call_args.args[2]),
            np.asarray(original_image),
        )
        self.assertTrue(save_prediction.called)

    def test_gradcam_failure_keeps_prediction_and_returns_safe_fallback(self):
        image_bytes, _ = make_png()

        class FixedModel:
            def predict(self, image_array, verbose=0):
                if image_array.shape != (1, 160, 160, 3) or verbose != 0:
                    raise AssertionError("Unexpected prediction input.")
                return np.asarray([[0.9, 0.1]], dtype=np.float32)

        with (
            patch("backend.main.load_model", return_value=(
                FixedModel(),
                ["Tomato__healthy", "Tomato__late_blight"],
            )),
            patch("backend.main.save_prediction"),
            patch(
                "backend.main.generate_gradcam_overlay",
                side_effect=ValueError("unsupported model"),
            ),
        ):
            with self.assertLogs("backend.main", level="ERROR"):
                result = asyncio.run(predict(make_upload(image_bytes)))

        self.assertTrue(result["success"])
        self.assertEqual(result["disease"], "healthy")
        self.assertIsNone(result["gradcam_overlay"])
        self.assertEqual(
            result["gradcam_error"],
            "The Grad-CAM heatmap is unavailable for this scan.",
        )

    def test_invalid_image_is_rejected_before_model_loading(self):
        with patch("backend.main.load_model") as load_model:
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(predict(make_upload(b"not an image")))

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(
            raised.exception.detail,
            "Unable to read the uploaded image.",
        )
        load_model.assert_not_called()

    def test_unsupported_upload_type_is_rejected(self):
        with patch("backend.main.load_model") as load_model:
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(
                    predict(
                        make_upload(b"not an image", "application/octet-stream")
                    )
                )

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(
            raised.exception.detail,
            "Please upload a JPG or PNG image.",
        )
        load_model.assert_not_called()

    def test_jpeg_upload_remains_supported(self):
        image_bytes, _ = make_jpeg()

        class FixedModel:
            def predict(self, image_array, verbose=0):
                return np.asarray([[0.9, 0.1]], dtype=np.float32)

        with (
            patch("backend.main.load_model", return_value=(
                FixedModel(),
                ["Tomato__healthy", "Tomato__late_blight"],
            )),
            patch("backend.main.save_prediction"),
            patch("backend.main.generate_gradcam_overlay", return_value=None),
        ):
            result = asyncio.run(
                predict(make_upload(image_bytes, "image/jpeg"))
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["disease"], "healthy")

    def test_oversized_upload_is_read_only_to_the_limit_plus_one(self):
        class OversizeUpload:
            content_type = "image/png"

            def __init__(self):
                self.requested_size = None

            async def read(self, size=-1):
                self.requested_size = size
                return b"x" * size

        upload = OversizeUpload()
        with patch("backend.main.load_model") as load_model:
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(predict(upload))

        self.assertEqual(upload.requested_size, MAX_IMAGE_UPLOAD_BYTES + 1)
        self.assertEqual(raised.exception.status_code, 413)
        load_model.assert_not_called()

    def test_prediction_failure_logs_details_but_returns_generic_error(self):
        image_bytes, _ = make_png()

        with (
            patch(
                "backend.main.load_model",
                side_effect=RuntimeError("private model path"),
            ),
            self.assertLogs("backend.main", level="ERROR") as captured,
        ):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(predict(make_upload(image_bytes)))

        self.assertEqual(raised.exception.status_code, 500)
        self.assertEqual(
            raised.exception.detail,
            "Prediction could not be completed. Please try again.",
        )
        self.assertNotIn("private model path", raised.exception.detail)
        self.assertTrue(
            any("private model path" in message for message in captured.output)
        )


if __name__ == "__main__":
    unittest.main()
