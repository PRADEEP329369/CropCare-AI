
from pathlib import Path
from functools import lru_cache
from io import BytesIO
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import base64
import logging
import json
import math
import os
import secrets
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

import numpy as np
import tensorflow as tf

from PIL import Image, ImageFilter, UnidentifiedImageError
from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from fastapi.middleware.cors import CORSMiddleware

# Database imports
from database import (
    ensure_schema_current,
    save_prediction,
    get_history,
    get_care_tasks,
    create_care_task,
    update_care_task,
    delete_care_task,
    get_notifications,
    set_notification_state,
    mark_all_notifications_read,
    clear_all_notifications,
    get_app_settings,
    save_app_settings,
    search_treatment_records,
    get_outbreak_scan_records,
    clear_history,
    create_plant,
    get_plants,
    delete_plant,
    assign_scan_to_plant,
    get_plant_timeline,
    get_plant_health_record,
    create_treatment_record,
    create_manual_severity_assessment,
    record_environmental_analysis,
    create_recommendation_records,
)
from backend.environmental_risk import (
    RULE_SET_VERSION,
    evaluate_crop_environment,
)
from backend.plant_health_progress import analyze_plant_history
from backend.outbreak_intelligence import build_real_observation_summary
from backend.weather_provider import (
    OpenMeteoProvider,
    WeatherProvider,
    WeatherProviderError,
)
from backend.treatment_recommendations import (
    CATALOG_VERSION as TREATMENT_CATALOG_VERSION,
    CONFIDENCE_THRESHOLD,
    DIAGNOSIS_DISCLAIMER as RECOMMENDATION_DIAGNOSIS_DISCLAIMER,
    UNAVAILABLE_MESSAGE as RECOMMENDATION_UNAVAILABLE_MESSAGE,
    evaluate_recommendations,
)

# Disease information imports
from disease_info import DISEASE_INFO, HEALTHY_INFO


# ==========================================
# 1. PROJECT PATHS
# ==========================================

PROJECT_ROOT = Path(__file__).resolve().parent.parent

MODEL_PATH = PROJECT_ROOT / "models" / "cropcare_mobilenet_best.keras"
CLASS_NAMES_PATH = PROJECT_ROOT / "models" / "class_names.json"

logger = logging.getLogger(__name__)
MAX_IMAGE_UPLOAD_BYTES = 10 * 1024 * 1024


# ==========================================
# 2. FASTAPI APPLICATION
# ==========================================

@asynccontextmanager
async def lifespan(_app):
    ensure_schema_current()
    yield


app = FastAPI(
    title="CropCare AI API",
    description="AI-powered plant disease detection backend",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


# ==========================================
# 4. LOAD AI MODEL
# ==========================================

@lru_cache(maxsize=1)
def load_model():

    if not MODEL_PATH.exists():
        raise FileNotFoundError(
            f"Model file not found: {MODEL_PATH}"
        )

    if not CLASS_NAMES_PATH.exists():
        raise FileNotFoundError(
            f"Class names file not found: {CLASS_NAMES_PATH}"
        )

    model = tf.keras.models.load_model(str(MODEL_PATH))

    with open(CLASS_NAMES_PATH, "r") as file:
        class_names = json.load(file)

    return model, class_names


# ==========================================
# 5. DISEASE INFORMATION
# ==========================================

def get_disease_information(disease_name):

    normalized_name = " ".join(
        disease_name.lower().split()
    )

    if "healthy" in normalized_name or "healty" in normalized_name:
        return HEALTHY_INFO

    for key, value in DISEASE_INFO.items():

        normalized_key = " ".join(
            key.lower().split()
        )

        if normalized_name == normalized_key:
            return value

    return None


def require_expert_assessor(
    authorization: str | None = Header(default=None),
):
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="An expert bearer token is required.",
        )

    scheme, separator, token = authorization.strip().partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not separator or not token:
        raise HTTPException(
            status_code=401,
            detail="An expert bearer token is required.",
        )

    configured_tokens = os.environ.get("CROPCARE_EXPERT_TOKENS")
    if not configured_tokens:
        raise HTTPException(
            status_code=503,
            detail="Expert assessment recording is not configured.",
        )

    try:
        expert_tokens = json.loads(configured_tokens)
    except json.JSONDecodeError as error:
        logger.error("CROPCARE_EXPERT_TOKENS must contain a JSON object.")
        raise HTTPException(
            status_code=503,
            detail="Expert assessment authorization is misconfigured.",
        ) from error

    if not isinstance(expert_tokens, dict) or not expert_tokens:
        logger.error("CROPCARE_EXPERT_TOKENS must contain a non-empty JSON object.")
        raise HTTPException(
            status_code=503,
            detail="Expert assessment authorization is misconfigured.",
        )

    for configured_token, assessor in expert_tokens.items():
        if (
            not isinstance(configured_token, str)
            or len(configured_token.encode("utf-8")) < 32
            or not isinstance(assessor, str)
            or not assessor.strip()
            or len(assessor.strip()) > 200
        ):
            logger.error("CROPCARE_EXPERT_TOKENS contains an invalid entry.")
            raise HTTPException(
                status_code=503,
                detail="Expert assessment authorization is misconfigured.",
            )
        if secrets.compare_digest(
            configured_token.encode("utf-8"),
            token.encode("utf-8"),
        ):
            return assessor.strip()

    raise HTTPException(
        status_code=403,
        detail="The expert token is not authorized to record assessments.",
    )


# ==========================================
# 6. GRAD-CAM GENERATION
# ==========================================

def generate_gradcam_overlay(model, image_array, original_image, class_index):

    if not isinstance(model, tf.keras.Model):
        raise ValueError("The loaded model does not support Grad-CAM.")

    if (
        isinstance(class_index, (bool, np.bool_))
        or not isinstance(class_index, (int, np.integer))
        or class_index < 0
    ):
        raise ValueError("The predicted class index is invalid.")

    image_array = np.asarray(image_array, dtype=np.float32)

    if (
        image_array.ndim != 4
        or image_array.shape[0] != 1
        or image_array.shape[1] < 1
        or image_array.shape[2] < 1
        or image_array.shape[-1] != 3
        or not np.isfinite(image_array).all()
    ):
        raise ValueError("The image input is not valid for Grad-CAM.")

    if (
        not isinstance(original_image, Image.Image)
        or original_image.width < 1
        or original_image.height < 1
    ):
        raise ValueError("The original image is not available for Grad-CAM.")

    backbone = next(
        (
            layer for layer in model.layers
            if isinstance(layer, tf.keras.Model)
            and any(
                isinstance(child, tf.keras.layers.Conv2D)
                for child in layer.layers
            )
        ),
        None
    )

    pooling_layer = next(
        (
            layer for layer in model.layers
            if isinstance(layer, tf.keras.layers.GlobalAveragePooling2D)
        ),
        None
    )

    if (
        backbone is None
        or pooling_layer is None
        or len(model.inputs) != 1
        or isinstance(model.output, (list, tuple))
    ):
        raise ValueError("The model does not expose a Grad-CAM feature map.")

    feature_maps = pooling_layer.input

    if len(feature_maps.shape) != 4:
        raise ValueError("The model's convolutional feature map is unavailable.")

    grad_model = tf.keras.Model(
        inputs=model.inputs,
        outputs=[feature_maps, model.output]
    )

    with tf.GradientTape() as tape:

        feature_maps, predictions = grad_model(
            [image_array],
            training=False
        )

        if predictions.shape.rank != 2:
            raise ValueError("The model output is not a class-score matrix.")

        feature_values = feature_maps.numpy()
        prediction_values = predictions.numpy()

        if (
            feature_values.ndim != 4
            or feature_values.shape[0] != 1
            or min(feature_values.shape[1:]) < 1
            or not np.isfinite(feature_values).all()
        ):
            raise ValueError("The model produced invalid Grad-CAM feature maps.")

        if (
            prediction_values.ndim != 2
            or prediction_values.shape[0] != 1
            or prediction_values.shape[1] < 1
            or not np.isfinite(prediction_values).all()
        ):
            raise ValueError("The model produced invalid class scores.")

        class_count = predictions.shape[-1]
        if class_count is None:
            class_count = int(tf.shape(predictions)[-1].numpy())

        if class_index >= class_count:
            raise ValueError("The predicted class index is outside model output.")

        class_score = predictions[0, class_index]

    gradients = tape.gradient(class_score, feature_maps)

    if gradients is None:
        raise ValueError("Could not calculate gradients for the predicted class.")

    gradient_values = gradients.numpy()
    if (
        gradient_values.shape != feature_values.shape
        or not np.isfinite(gradient_values).all()
    ):
        raise ValueError("The predicted class produced invalid gradients.")

    channel_weights = tf.reduce_mean(
        gradients,
        axis=(0, 1, 2)
    )

    heatmap = tf.reduce_sum(feature_maps[0] * channel_weights, axis=-1)
    heatmap_values = tf.maximum(heatmap, 0).numpy()

    if not np.isfinite(heatmap_values).all():
        raise ValueError("The predicted class produced an invalid heatmap.")

    maximum = float(np.max(heatmap_values))
    minimum = float(np.min(heatmap_values))
    if (
        maximum <= 0
        or maximum - minimum
        <= np.finfo(np.float32).eps * max(maximum, 1.0)
    ):
        raise ValueError("The predicted class did not produce a usable heatmap.")

    overlay_base = original_image.convert("RGB")
    overlay_base.thumbnail((1024, 1024), Image.Resampling.LANCZOS)

    heatmap_image = Image.fromarray(
        np.round(np.clip(heatmap_values / maximum, 0, 1) * 255).astype(np.uint8)
    ).resize(
        overlay_base.size,
        Image.Resampling.BILINEAR
    )
    heatmap_image = heatmap_image.filter(
        ImageFilter.GaussianBlur(radius=max(1.0, min(overlay_base.size) / 32))
    )

    normalized_heatmap = np.asarray(
        heatmap_image,
        dtype=np.float32
    ) / 255
    normalized_heatmap = np.clip(normalized_heatmap, 0, 1)

    red = np.clip(1.5 - np.abs(4 * normalized_heatmap - 3), 0, 1)
    green = np.clip(1.5 - np.abs(4 * normalized_heatmap - 2), 0, 1)
    blue = np.clip(1.5 - np.abs(4 * normalized_heatmap - 1), 0, 1)

    heatmap_rgb = Image.fromarray(
        (
            np.stack((red, green, blue), axis=-1) * 255
        ).astype(np.uint8)
    )

    relevance_alpha = np.power(normalized_heatmap, 0.75)[..., np.newaxis] * 0.55
    overlay_pixels = (
        np.asarray(overlay_base, dtype=np.float32) * (1 - relevance_alpha)
        + np.asarray(heatmap_rgb, dtype=np.float32) * relevance_alpha
    )
    overlay = Image.fromarray(np.clip(overlay_pixels, 0, 255).astype(np.uint8))

    image_buffer = BytesIO()
    overlay.save(image_buffer, format="PNG")

    encoded_overlay = base64.b64encode(
        image_buffer.getvalue()
    ).decode("ascii")

    return f"data:image/png;base64,{encoded_overlay}"


# ==========================================
# 7. ROOT ENDPOINT
# ==========================================

@app.get("/")
def home():

    return {
        "message": "Welcome to CropCare AI API",
        "status": "running",
        "documentation": "/docs"
    }


# ==========================================
# 8. HEALTH CHECK
# ==========================================

@app.get("/api/health")
def health_check():

    return {
        "status": "healthy",
        "application": "CropCare AI"
    }


# ==========================================
# 9. DASHBOARD STATISTICS
# ==========================================

@app.get("/api/dashboard")
def dashboard():

    history = get_history()

    total_predictions = len(history)

    healthy_count = sum(
        1 for record in history
        if "healthy" in record[3].lower()
        or "healty" in record[3].lower()
    )

    disease_count = total_predictions - healthy_count

    unique_crops = len(
        set(record[2] for record in history)
    )

    return {
        "total_predictions": total_predictions,
        "healthy_predictions": healthy_count,
        "disease_predictions": disease_count,
        "unique_crops": unique_crops
    }


# ==========================================
# 10. PLANT DISEASE PREDICTION
# ==========================================

@app.post("/api/predict")
async def predict(file: UploadFile = File(...)):

    allowed_types = [
        "image/jpeg",
        "image/png"
    ]

    if file.content_type not in allowed_types:
        raise HTTPException(
            status_code=400,
            detail="Please upload a JPG or PNG image."
        )

    image_bytes = await file.read(MAX_IMAGE_UPLOAD_BYTES + 1)

    if not image_bytes:
        raise HTTPException(
            status_code=400,
            detail="The uploaded image is empty."
        )

    if len(image_bytes) > MAX_IMAGE_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail="Image size must be less than 10 MB."
        )

    try:

        image = Image.open(
            BytesIO(image_bytes)
        ).convert("RGB")

    except (
        UnidentifiedImageError,
        OSError,
        ValueError,
        Image.DecompressionBombError,
    ):

        raise HTTPException(
            status_code=400,
            detail="Unable to read the uploaded image."
        )

    try:

        model, class_names = load_model()

        original_image = image.copy()
        resized_image = image.resize((160, 160))

        image_array = np.array(resized_image).astype("float32")
        image_array = np.expand_dims(image_array, axis=0)

        predictions = model.predict(
            image_array,
            verbose=0
        )

        predicted_index = int(
            np.argmax(predictions[0])
        )

        confidence = float(
            predictions[0][predicted_index]
        ) * 100

        # LOW CONFIDENCE CHECK

        if confidence < CONFIDENCE_THRESHOLD:

            return {
                "success": True,
                "crop": None,
                "disease": "Unable to identify reliably",
                "confidence": round(confidence, 2),
                "is_healthy": False,
                "low_confidence": True,
                "information": None,
                "message": (
                    "The model is not confident about this image. "
                    "It may contain an unsupported crop or disease. "
                    "Please upload a clear image of a supported crop."
                )
            }

        # ACCEPTED PREDICTION

        predicted_label = class_names[predicted_index]

        if "__" not in predicted_label:
            raise ValueError("Invalid model class label.")

        crop_name, disease_name = predicted_label.split(
            "__", 1
        )

        crop_name = crop_name.replace("_", " ")
        disease_name = disease_name.replace("_", " ")

        is_healthy = (
            "healthy" in disease_name.lower()
            or "healty" in disease_name.lower()
        )

        disease_information = get_disease_information(
            disease_name
        )

        save_prediction(
            crop_name,
            disease_name,
            f"{confidence:.2f}%"
        )

        gradcam_overlay = None
        gradcam_error = None

        try:

            gradcam_overlay = generate_gradcam_overlay(
                model,
                image_array,
                original_image,
                predicted_index
            )

        except Exception:

            logger.exception("Grad-CAM generation failed.")

            gradcam_error = "The Grad-CAM heatmap is unavailable for this scan."

        return {
            "success": True,
            "crop": crop_name,
            "disease": disease_name,
            "confidence": round(confidence, 2),
            "is_healthy": is_healthy,
            "low_confidence": False,
            "information": disease_information,
            "gradcam_overlay": gradcam_overlay,
            "gradcam_error": gradcam_error
        }

    except HTTPException:
        raise

    except Exception:

        logger.exception("Plant disease prediction failed.")
        raise HTTPException(
            status_code=500,
            detail="Prediction could not be completed. Please try again."
        ) from None


# ==========================================
# 11. PREDICTION HISTORY
# ==========================================
@app.get("/api/history")
def prediction_history():

    history = get_history()

    records = []

    for record in history:

        records.append({
            "id": record[0],
            "date_time": record[1],
            "crop": record[2],
            "disease": record[3],
            "confidence": record[4],
            "plant_id": record[5]
        })

    return {
        "total": len(records),
        "records": records
    }


@app.get("/api/search")
def global_search(query: str = Query(min_length=2, max_length=100)):
    normalized_query = " ".join(query.lower().split())
    if len(normalized_query) < 2:
        raise HTTPException(
            status_code=422,
            detail="Enter at least two characters to search.",
        )

    scans = [
        {
            "id": scan["id"],
            "type": "scan",
            "title": f'{scan["crop"] or "Unknown crop"} — {scan["disease"] or "Unknown condition"}',
            "subtitle": f'Scan #{scan["id"]} · {scan["date_time"] or "Date unavailable"}',
            "search_text": normalized_query,
        }
        for scan in prediction_history()["records"]
        if normalized_query in " ".join(
            str(scan.get(field) or "").lower()
            for field in ("crop", "disease", "date_time")
        )
    ][:8]
    plants = [
        {
            "id": plant["id"],
            "type": "plant",
            "title": plant["plant_name"],
            "subtitle": plant["crop"],
            "plant_name": plant["plant_name"],
            "crop": plant["crop"],
        }
        for plant in list_plants()
        if normalized_query in " ".join(
            str(plant.get(field) or "").lower()
            for field in ("plant_name", "crop")
        )
    ][:8]
    diseases = [
        {
            "id": name,
            "type": "disease",
            "title": name,
            "subtitle": str(information.get("symptoms") or "Disease catalog entry"),
        }
        for name, information in DISEASE_INFO.items()
        if normalized_query in f"{name} {information.get('symptoms', '')}".lower()
    ][:8]
    treatments = [
        {
            **treatment,
            "type": "treatment",
            "title": treatment["treatment_name"],
            "subtitle": (
                f'Saved record for {treatment["plant_name"] or "unassigned plant"}'
                f' · {treatment["details"]}'
            ),
        }
        for treatment in search_treatment_records(normalized_query)
    ]

    return {
        "results": scans + plants + diseases + treatments,
        "counts": {
            "scans": len(scans),
            "plants": len(plants),
            "diseases": len(diseases),
            "treatments": len(treatments),
        },
    }


@app.get("/api/outbreak-intelligence/summary")
def outbreak_intelligence_summary():
    return build_real_observation_summary(get_outbreak_scan_records())


@app.get("/api/outbreak-intelligence/demo")
def outbreak_intelligence_demo():
    from backend.outbreak_demo_data import get_synthetic_demo_summary

    return get_synthetic_demo_summary()
# ==========================================
# 12. CLEAR HISTORY
# ==========================================

@app.delete("/api/history")
def delete_history():

    clear_history()

    return {
        "success": True,
        "message": "Prediction history cleared."
    }


# ==========================================
# 13. PLANT TRACKING API
# ==========================================

class PlantCreate(BaseModel):
    plant_name: str
    crop: str


class TreatmentCreate(BaseModel):
    treatment_name: str
    details: str
    scan_id: int | None = Field(default=None, gt=0)
    applied_at_utc: datetime | None = None
    follow_up_at_utc: datetime | None = None
    outcome: str | None = None
    source: str | None = None


class SeverityAssessmentCreate(BaseModel):
    severity: Literal["mild", "moderate", "severe", "not_assessable"]


class EnvironmentalRiskRequest(BaseModel):
    latitude: float | None = None
    longitude: float | None = None
    location_consent: bool = False
    scan_id: int | None = None


class CareTaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    crop: str = Field(default="", max_length=100)
    task_type: Literal[
        "watering",
        "fertilizing",
        "pruning",
        "inspection",
        "disease_prevention",
        "other",
    ]
    due_at_utc: datetime
    description: str = Field(default="", max_length=2000)


class CareTaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    crop: str | None = Field(default=None, max_length=100)
    task_type: Literal[
        "watering",
        "fertilizing",
        "pruning",
        "inspection",
        "disease_prevention",
        "other",
    ] | None = None
    due_at_utc: datetime | None = None
    description: str | None = Field(default=None, max_length=2000)
    completed: bool | None = None


class NotificationReadUpdate(BaseModel):
    is_read: bool


class AgricultureQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    scan_id: int | None = Field(default=None, gt=0)


class AppSettingsUpdate(BaseModel):
    display_name: str | None = Field(default=None, max_length=80)
    preferred_crop: str | None = Field(default=None, max_length=100)
    location_preference: str | None = Field(default=None, max_length=120)
    notifications_enabled: bool | None = None
    scan_notifications: bool | None = None
    care_reminders: bool | None = None


def get_weather_provider() -> WeatherProvider:
    return OpenMeteoProvider()


@app.get("/api/care-tasks")
def list_care_tasks():
    return {"tasks": get_care_tasks()}


@app.post("/api/care-tasks")
def add_care_task(task: CareTaskCreate):
    try:
        stored = create_care_task(
            {
                **task.model_dump(exclude={"due_at_utc"}),
                "due_at_utc": task.due_at_utc.isoformat(),
            }
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"success": True, "task": stored}


@app.patch("/api/care-tasks/{task_id}")
def edit_care_task(task_id: int, task: CareTaskUpdate):
    if task_id < 1:
        raise HTTPException(status_code=422, detail="Task ID must be positive.")
    fields = task.model_dump(exclude_unset=True)
    if "due_at_utc" in fields and fields["due_at_utc"] is not None:
        fields["due_at_utc"] = fields["due_at_utc"].isoformat()
    try:
        stored = update_care_task(task_id, fields)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    if stored is None:
        raise HTTPException(status_code=404, detail="Crop care task not found.")
    return {"success": True, "task": stored}


@app.delete("/api/care-tasks/{task_id}")
def remove_care_task(task_id: int):
    if task_id < 1:
        raise HTTPException(status_code=422, detail="Task ID must be positive.")
    if not delete_care_task(task_id):
        raise HTTPException(status_code=404, detail="Crop care task not found.")
    return {"success": True, "task_id": task_id}


@app.get("/api/notifications")
def list_notifications():
    settings = get_app_settings()
    notifications = get_notifications(
        include_scans=(
            settings["notifications_enabled"] and settings["scan_notifications"]
        ),
        include_care_tasks=(
            settings["notifications_enabled"] and settings["care_reminders"]
        ),
    )
    return {
        "notifications": notifications,
        "unread_count": sum(not item["is_read"] for item in notifications),
    }


@app.patch("/api/notifications/{source_type}/{source_id}")
def update_notification(
    source_type: Literal["scan", "care_task"],
    source_id: int,
    update: NotificationReadUpdate,
):
    try:
        set_notification_state(
            source_type,
            source_id,
            is_read=update.is_read,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"success": True}


@app.post("/api/notifications/read-all")
def read_all_notifications():
    settings = get_app_settings()
    return {
        "success": True,
        "updated_count": mark_all_notifications_read(
            include_scans=(
                settings["notifications_enabled"] and settings["scan_notifications"]
            ),
            include_care_tasks=(
                settings["notifications_enabled"] and settings["care_reminders"]
            ),
        ),
    }


@app.delete("/api/notifications")
def clear_notifications():
    settings = get_app_settings()
    return {
        "success": True,
        "cleared_count": clear_all_notifications(
            include_scans=(
                settings["notifications_enabled"] and settings["scan_notifications"]
            ),
            include_care_tasks=(
                settings["notifications_enabled"] and settings["care_reminders"]
            ),
        ),
    }


@app.post("/api/agriculture-assistant")
def ask_agriculture_assistant(request: AgricultureQuestion):
    question = request.question.strip()
    if not question:
        raise HTTPException(
            status_code=422,
            detail="Enter a question about a recorded scan or disease.",
        )

    scan = None
    if request.scan_id is not None:
        scan = next(
            (record for record in get_history() if record[0] == request.scan_id),
            None,
        )
        if scan is None:
            raise HTTPException(
                status_code=404,
                detail="The selected scan was not found in history.",
            )

    if scan is not None:
        scan_id, date_time, crop, disease, confidence, _plant_id = scan
        information = get_disease_information(disease) or {}
        details = [
            f"Scan #{scan_id} on {date_time}: the model classified "
            f"{crop or 'an unknown crop'} as {disease} at {confidence} confidence."
        ]
        if information.get("symptoms"):
            details.append(
                f"The disease information catalog lists these symptoms: "
                f"{information['symptoms']}"
            )
        if information.get("description"):
            details.append(
                f"Catalog description: {information['description']}"
            )
        try:
            recommendations = evaluate_recommendations(
                crop,
                disease,
                confidence,
            )
        except ValueError as error:
            raise HTTPException(
                status_code=422,
                detail="The selected scan has invalid recommendation data.",
            ) from error
        if recommendations["status"] == "available":
            details.append(
                "Verified recommendations: "
                + " ".join(
                    item["content"]
                    for item in recommendations["recommendations"]
                )
            )
        else:
            details.append(
                "No verified treatment recommendations are available for this scan."
            )
        sources = ["Saved scan history", "Disease information catalog"]
        if recommendations["status"] == "available":
            sources.append(TREATMENT_CATALOG_VERSION)
    else:
        normalized_question = " ".join(question.lower().split())
        match = next(
            (
                (name, information)
                for name, information in DISEASE_INFO.items()
                if " ".join(name.lower().split()) in normalized_question
            ),
            None,
        )
        if match is None:
            return {
                "mode": "offline_catalog",
                "answer": (
                    "The offline assistant only answers from the current "
                    "disease-information catalog and saved scans. It did not "
                    "find a matching disease entry. Select a scan or ask about "
                    "a disease listed in your scan history."
                ),
                "sources": [],
                "disclaimer": RECOMMENDATION_DIAGNOSIS_DISCLAIMER,
            }
        disease, information = match
        symptom_text = information.get("symptoms")
        answer = (
            f"The disease information catalog lists {disease}."
            + (
                f" Reported symptoms: {symptom_text}"
                if symptom_text
                else " No symptom details are available in the catalog."
            )
        )
        return {
            "mode": "offline_catalog",
            "answer": answer,
            "sources": ["Disease information catalog"],
            "disclaimer": RECOMMENDATION_DIAGNOSIS_DISCLAIMER,
        }

    return {
        "mode": "offline_catalog",
        "answer": " ".join(details),
        "sources": sources,
        "disclaimer": RECOMMENDATION_DIAGNOSIS_DISCLAIMER,
    }


@app.get("/api/settings")
def read_app_settings():
    return get_app_settings()


@app.put("/api/settings")
def update_app_settings(settings: AppSettingsUpdate):
    fields = settings.model_dump(exclude_unset=True)
    try:
        return save_app_settings(fields)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


# CREATE PLANT PROFILE

@app.post("/api/plants")
def add_plant(plant: PlantCreate):

    plant_name = plant.plant_name.strip()
    crop = plant.crop.strip()

    if not plant_name or not crop:
        raise HTTPException(
            status_code=400,
            detail="Plant name and crop are required."
        )

    plant_id = create_plant(plant_name, crop)

    return {
        "success": True,
        "message": "Plant profile created successfully.",
        "plant_id": plant_id
    }


# GET ALL PLANT PROFILES

@app.get("/api/plants")
def list_plants():

    plants = get_plants()

    return [
        {
            "id": plant[0],
            "plant_name": plant[1],
            "crop": plant[2],
            "created_at": plant[3]
        }
        for plant in plants
    ]


# DELETE A PLANT PROFILE

@app.delete("/api/plants/{plant_id}")
def remove_plant(plant_id: int):

    deleted = delete_plant(plant_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Plant profile not found."
        )

    return {
        "success": True,
        "message": (
            "Plant profile deleted successfully. "
            "Prediction history has been preserved."
        )
    }


# ASSIGN SCAN TO PLANT

@app.post("/api/plants/{plant_id}/scans/{scan_id}")
def assign_scan(plant_id: int, scan_id: int):

    plants = get_plants()

    if not any(plant[0] == plant_id for plant in plants):
        raise HTTPException(
            status_code=404,
            detail="Plant profile not found."
        )

    updated = assign_scan_to_plant(scan_id, plant_id)

    if not updated:
        raise HTTPException(
            status_code=404,
            detail="Scan record not found."
        )

    return {
        "success": True,
        "message": "Scan assigned to plant successfully."
    }


# GET PLANT HEALTH TIMELINE

@app.get("/api/plants/{plant_id}/timeline")
def plant_timeline(plant_id: int):

    plants = get_plants()

    selected_plant = next(
        (plant for plant in plants if plant[0] == plant_id),
        None
    )

    if selected_plant is None:
        raise HTTPException(
            status_code=404,
            detail="Plant profile not found."
        )

    records = get_plant_timeline(plant_id)

    return {
        "plant": {
            "id": selected_plant[0],
            "plant_name": selected_plant[1],
            "crop": selected_plant[2],
            "created_at": selected_plant[3]
        },
        "timeline": [
            {
                "id": record[0],
                "date_time": record[1],
                "crop": record[2],
                "disease": record[3],
                "confidence": record[4]
            }
            for record in records
        ]
    }


@app.get("/api/plants/{plant_id}/record")
def plant_health_record(plant_id: int):

    record = get_plant_health_record(plant_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Plant profile not found."
        )

    return record


@app.get("/api/plants/{plant_id}/progress")
def plant_health_progress(plant_id: int):
    record = get_plant_health_record(plant_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Plant profile not found.",
        )
    try:
        return analyze_plant_history(record)
    except ValueError as error:
        raise HTTPException(
            status_code=500,
            detail="Plant history could not be analyzed safely.",
        ) from error


@app.post("/api/plants/{plant_id}/scans/{scan_id}/recommendations")
def recommend_treatment(plant_id: int, scan_id: int):
    record = get_plant_health_record(plant_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Plant profile not found.",
        )

    scan = next(
        (item for item in record["scans"] if item["id"] == scan_id),
        None,
    )
    if scan is None:
        raise HTTPException(
            status_code=404,
            detail="The scan is not assigned to this plant.",
        )

    def normalize_crop(value):
        return " ".join(
            str(value).replace("_", " ").casefold().split()
        )

    if normalize_crop(scan["crop"]) != normalize_crop(record["plant"]["crop"]):
        raise HTTPException(
            status_code=422,
            detail="The scan crop does not match the plant profile.",
        )

    try:
        result = evaluate_recommendations(
            scan["crop"],
            scan["disease"],
            scan["confidence"],
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    if result["status"] != "available":
        return {
            "success": True,
            "plant_id": plant_id,
            "scan_id": scan_id,
            "status": result["status"],
            "message": (
                result["message"] or RECOMMENDATION_UNAVAILABLE_MESSAGE
            ),
            "catalog_version": result["catalog_version"],
            "disclaimer": result["disclaimer"],
            "recommendations": [],
        }

    stored = create_recommendation_records(
        plant_id=plant_id,
        scan_id=scan_id,
        catalog_version=TREATMENT_CATALOG_VERSION,
        recommendations=result["recommendations"],
    )
    if stored is None:
        raise HTTPException(
            status_code=404,
            detail="The scan is no longer assigned to this plant.",
        )

    for recommendation in stored:
        try:
            recommendation["sources"] = json.loads(
                recommendation.pop("sources_json")
            )
        except (TypeError, json.JSONDecodeError) as error:
            raise HTTPException(
                status_code=500,
                detail="Stored recommendation citations could not be read.",
            ) from error

    return {
        "success": True,
        "plant_id": plant_id,
        "scan_id": scan_id,
        "status": "available",
        "message": "",
        "catalog_version": TREATMENT_CATALOG_VERSION,
        "disclaimer": RECOMMENDATION_DIAGNOSIS_DISCLAIMER,
        "recommendations": stored,
    }


@app.post("/api/plants/{plant_id}/environmental-risk-assessments")
def assess_environmental_risk(
    plant_id: int,
    request: EnvironmentalRiskRequest,
):
    record = get_plant_health_record(plant_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Plant profile not found.",
        )
    if request.location_consent is not True:
        raise HTTPException(
            status_code=422,
            detail="Explicit consent is required to use the entered approximate location.",
        )
    if request.latitude is None or request.longitude is None:
        raise HTTPException(
            status_code=422,
            detail="Enter both latitude and longitude to request weather data.",
        )
    if (
        not math.isfinite(request.latitude)
        or not math.isfinite(request.longitude)
        or not -90 <= request.latitude <= 90
        or not -180 <= request.longitude <= 180
    ):
        raise HTTPException(
            status_code=422,
            detail="Latitude or longitude is outside the valid range.",
        )
    if request.scan_id is not None and not any(
        scan["id"] == request.scan_id for scan in record["scans"]
    ):
        raise HTTPException(
            status_code=404,
            detail="The optional scan is not assigned to this plant.",
        )

    coarse_latitude = float(
        Decimal(str(request.latitude)).quantize(
            Decimal("0.1"),
            rounding=ROUND_HALF_UP,
        )
    )
    coarse_longitude = float(
        Decimal(str(request.longitude)).quantize(
            Decimal("0.1"),
            rounding=ROUND_HALF_UP,
        )
    )
    location_cell = f"{coarse_latitude:.1f},{coarse_longitude:.1f}"

    try:
        reading = get_weather_provider().fetch_current(
            coarse_latitude,
            coarse_longitude,
        )
    except WeatherProviderError as error:
        headers = {}
        if error.retry_after_seconds is not None:
            headers["Retry-After"] = str(error.retry_after_seconds)
        raise HTTPException(
            status_code=error.status_code,
            detail=str(error),
            headers=headers or None,
        ) from error

    observation = reading.as_record()
    assessments = evaluate_crop_environment(
        record["plant"]["crop"],
        observation,
    )
    assessed_at = datetime.now(timezone.utc).isoformat()
    stored = record_environmental_analysis(
        plant_id=plant_id,
        scan_id=request.scan_id,
        observation=observation,
        assessments=assessments,
        rule_set_version=RULE_SET_VERSION,
        assessed_at_utc=assessed_at,
        location_cell=location_cell,
        location_precision="coarse_0.1_degree_grid",
    )
    if stored is None:
        raise HTTPException(
            status_code=404,
            detail="The plant or optional scan no longer exists.",
        )

    return {
        "success": True,
        "plant_id": plant_id,
        "scan_id": request.scan_id,
        "observation_id": stored["observation_id"],
        "observation": observation,
        "risk_assessments": [
            {
                **assessment,
                "assessment_id": assessment_id,
                "rule_set_version": RULE_SET_VERSION,
                "assessed_at_utc": assessed_at,
                "observation_ids": [stored["observation_id"]],
            }
            for assessment, assessment_id in zip(
                assessments,
                stored["assessment_ids"],
            )
        ],
        "note": (
            "Environmental favorability is not a disease diagnosis. "
            "Weather values are model estimates, not on-farm sensor readings."
        ),
        "attribution": (
            "Weather data provided by Open-Meteo under CC BY 4.0 "
            "(https://open-meteo.com/; "
            "https://creativecommons.org/licenses/by/4.0/)."
        ),
    }


@app.post("/api/plants/{plant_id}/scans/{scan_id}/severity-assessments")
def add_manual_severity_assessment(
    plant_id: int,
    scan_id: int,
    assessment: SeverityAssessmentCreate,
    assessor: str = Depends(require_expert_assessor),
):
    assessment_id = create_manual_severity_assessment(
        plant_id=plant_id,
        scan_id=scan_id,
        severity=assessment.severity,
        assessor=assessor,
    )
    if assessment_id is None:
        raise HTTPException(
            status_code=404,
            detail="The scan is not assigned to this plant.",
        )

    return {
        "success": True,
        "assessment_id": assessment_id,
        "plant_id": plant_id,
        "scan_id": scan_id,
        "severity": assessment.severity,
        "source": "manual",
        "assessor": assessor,
        "method": "expert_visual_review",
        "validation_status": "expert_reviewed",
        "affected_area_percent": None,
    }


@app.post("/api/plants/{plant_id}/treatments")
def add_treatment_record(plant_id: int, treatment: TreatmentCreate):

    if not any(plant[0] == plant_id for plant in get_plants()):
        raise HTTPException(
            status_code=404,
            detail="Plant profile not found."
        )

    treatment_name = treatment.treatment_name.strip()
    details = treatment.details.strip()
    if not treatment_name or not details:
        raise HTTPException(
            status_code=422,
            detail="Treatment name and details are required."
        )

    def as_utc(value):
        if value is None:
            return None
        if value.tzinfo is None or value.utcoffset() is None:
            raise HTTPException(
                status_code=422,
                detail="Treatment dates must include a timezone."
            )
        return value.astimezone(timezone.utc).isoformat()

    treatment_id = create_treatment_record(
        plant_id=plant_id,
        treatment_name=treatment_name,
        details=details,
        scan_id=treatment.scan_id,
        applied_at_utc=as_utc(treatment.applied_at_utc),
        follow_up_at_utc=as_utc(treatment.follow_up_at_utc),
        outcome=treatment.outcome.strip() if treatment.outcome else None,
        source=treatment.source.strip() if treatment.source else None,
    )
    if treatment_id is None:
        raise HTTPException(
            status_code=404,
            detail="The scan is not assigned to this plant.",
        )

    return {
        "success": True,
        "treatment_id": treatment_id,
        "message": "Treatment record added.",
    }
