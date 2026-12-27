
import streamlit as st
import tensorflow as tf
import numpy as np
import json
import pandas as pd

from PIL import Image, UnidentifiedImageError
from disease_info import DISEASE_INFO, HEALTHY_INFO
from database import (
    ensure_schema_current,
    save_prediction,
    get_history,
    get_outbreak_scan_records,
    clear_history,
    get_plants,
    get_plant_health_record,
)
from backend.plant_health_progress import (
    HISTORICAL_ANALYSIS_DISCLAIMER,
    INSUFFICIENT_HISTORY_MESSAGE,
    analyze_plant_history,
)
from backend.outbreak_intelligence import build_real_observation_summary
from backend.treatment_recommendations import (
    CATALOG_VERSION as TREATMENT_CATALOG_VERSION,
    CONFIDENCE_THRESHOLD,
    RECOMMENDATION_CATEGORIES,
    UNAVAILABLE_MESSAGE as RECOMMENDATION_UNAVAILABLE_MESSAGE,
    evaluate_recommendations,
)


# ==========================================
# 1. PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="CropCare AI | Plant Health Intelligence",
    page_icon="🌱",
    layout="wide",
    initial_sidebar_state="expanded"
)


# ==========================================
# 2. CUSTOM CSS
# ==========================================

st.markdown("""
<style>

@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"] {
    font-family: 'DM Sans', sans-serif;
}

.stApp {
    background-color: #f5f8f5;
}

[data-testid="stSidebar"] {
    background-color: #123d2b;
}

[data-testid="stSidebar"] * {
    color: #ffffff !important;
}

[data-testid="stSidebar"] .stRadio label {
    padding: 8px 10px;
}

.main-title {
    font-size: 34px;
    font-weight: 800;
    color: #173e2b;
    margin-bottom: 0px;
}

.subtitle {
    color: #6b7c70;
    font-size: 15px;
    margin-bottom: 25px;
}

.hero {
    background: linear-gradient(120deg, #174b32, #287c4c);
    padding: 32px;
    border-radius: 18px;
    color: white;
    margin-bottom: 25px;
}

.hero h1 {
    color: white;
    font-size: 30px;
    margin-bottom: 8px;
}

.hero p {
    color: #e0f0e5;
    font-size: 15px;
}

.metric-card {
    background: white;
    padding: 22px;
    border-radius: 15px;
    border: 1px solid #e5ece5;
    box-shadow: 0 3px 12px rgba(20,60,35,0.04);
}

.metric-label {
    color: #718074;
    font-size: 13px;
    font-weight: 600;
}

.metric-value {
    color: #174b32;
    font-size: 29px;
    font-weight: 800;
    margin-top: 7px;
}

.section-heading {
    color: #173e2b;
    font-size: 21px;
    font-weight: 700;
    margin-top: 20px;
    margin-bottom: 12px;
}

.info-card {
    background: white;
    padding: 20px;
    border-radius: 14px;
    border: 1px solid #e3ebe3;
    margin-bottom: 12px;
}

.info-card h4 {
    color: #23613d;
    margin-top: 0px;
}

.upload-box {
    background: white;
    border: 1px dashed #91b99b;
    padding: 18px;
    border-radius: 15px;
}

.small-note {
    color: #718074;
    font-size: 12px;
}

div.stButton > button {
    background: #217344;
    color: white;
    border: none;
    border-radius: 9px;
    padding: 10px 20px;
    font-weight: 700;
    min-height: 42px;
}

div.stButton > button:hover {
    background: #165832;
    color: white;
    border: none;
}

[data-testid="stFileUploader"] {
    background: white;
    border-radius: 12px;
    padding: 12px;
}

</style>
""", unsafe_allow_html=True)


# ==========================================
# 3. DATABASE SCHEMA CHECK
# ==========================================

ensure_schema_current()

if "latest_prediction" not in st.session_state:
    st.session_state.latest_prediction = None


# ==========================================
# 4. LOAD MODEL
# ==========================================

@st.cache_resource
def load_model():

    model = tf.keras.models.load_model(
        "models/cropcare_mobilenet_best.keras"
    )

    with open("models/class_names.json", "r") as file:
        class_names = json.load(file)

    return model, class_names


# ==========================================
# 5. PREDICTION FUNCTION
# ==========================================

def predict_disease(image, model, class_names):

    image = image.resize((160, 160))

    image_array = np.array(image).astype("float32")
    image_array = np.expand_dims(image_array, axis=0)

    predictions = model.predict(image_array, verbose=0)

    predicted_index = int(np.argmax(predictions[0]))

    confidence = float(
        predictions[0][predicted_index]
    ) * 100

    predicted_label = class_names[predicted_index]

    return predicted_label, confidence


# ==========================================
# 6. DISEASE INFORMATION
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


# ==========================================
# 7. SIDEBAR NAVIGATION
# ==========================================

with st.sidebar:

    st.markdown("# 🌱 CropCare AI")

    st.caption("PLANT HEALTH INTELLIGENCE")

    st.divider()

    page = st.radio(
        "NAVIGATION",
        [
            "Dashboard",
            "Disease Detection",
            "Plant Health History",
            "Crop Disease Outbreak Intelligence",
            "Prediction History",
            "About Project"
        ]
    )

    st.divider()

    st.markdown("### AI Model")

    st.markdown("**MobileNetV2**")

    st.caption("Transfer Learning Architecture")

    st.divider()

    st.caption("Built with Python, TensorFlow & Streamlit")


# ==========================================
# 8. GET HISTORY DATA
# ==========================================

history = get_history()

history_data = []

for record in history:

    history_data.append({
        "ID": record[0],
        "Date and Time": record[1],
        "Crop": record[2],
        "Disease": record[3],
        "Confidence": record[4]
    })

df = pd.DataFrame(history_data)


# ==========================================
# 9. DASHBOARD PAGE
# ==========================================

if page == "Dashboard":

    st.markdown(
        '<div class="main-title">Dashboard</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">Plant health monitoring and AI-powered disease insights.</div>',
        unsafe_allow_html=True
    )

    st.markdown("""
    <div class="hero">
        <h1>Welcome to CropCare AI 🌿</h1>
        <p>
        Detect possible plant diseases using artificial intelligence.
        Upload a leaf image, receive a prediction and explore plant health information.
        </p>
    </div>
    """, unsafe_allow_html=True)

    total_predictions = len(history)

    if history:
        unique_crops = len(set(record[2] for record in history))
    else:
        unique_crops = 0

    if history:
        healthy_count = sum(
            1 for record in history
            if "healthy" in record[3].lower()
            or "healty" in record[3].lower()
        )
    else:
        healthy_count = 0

    diseased_count = total_predictions - healthy_count

    col1, col2, col3, col4 = st.columns(4)

    metrics = [
        (col1, "Total Predictions", total_predictions),
        (col2, "Crops Analyzed", unique_crops),
        (col3, "Healthy Predictions", healthy_count),
        (col4, "Possible Disease Predictions", diseased_count)
    ]

    for column, label, value in metrics:

        with column:

            st.markdown(
                f"""
                <div class="metric-card">
                    <div class="metric-label">{label}</div>
                    <div class="metric-value">{value}</div>
                </div>
                """,
                unsafe_allow_html=True
            )

    st.markdown(
        '<div class="section-heading">Get Started</div>',
        unsafe_allow_html=True
    )

    col1, col2 = st.columns(2)

    with col1:

        st.markdown("""
        <div class="info-card">
            <h4>🔍 Disease Detection</h4>
            Upload a plant leaf image and let the AI model
            identify its predicted crop and disease category.
        </div>
        """, unsafe_allow_html=True)

    with col2:

        st.markdown("""
        <div class="info-card">
            <h4>📋 Prediction History</h4>
            Review previous predictions, confidence scores
            and stored analysis records.
        </div>
        """, unsafe_allow_html=True)

    st.markdown(
        '<div class="section-heading">Recent Activity</div>',
        unsafe_allow_html=True
    )

    if not df.empty:

        st.dataframe(
            df.head(5),
            use_container_width=True,
            hide_index=True
        )

    else:

        st.info("No predictions yet. Start by detecting a plant disease.")


# ==========================================
# 10. DISEASE DETECTION PAGE
# ==========================================

elif page == "Disease Detection":

    st.markdown(
        '<div class="main-title">Disease Detection</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">Upload a leaf image to analyze its plant health.</div>',
        unsafe_allow_html=True
    )

    st.markdown("""
    <div class="hero">
        <h1>AI Plant Health Scanner 🌱</h1>
        <p>
        Our MobileNetV2 model analyzes the uploaded image
        and predicts one of the trained plant leaf categories.
        </p>
    </div>
    """, unsafe_allow_html=True)

    uploaded_file = st.file_uploader(
        "Choose a plant leaf image",
        type=["jpg", "jpeg", "png"],
        help="Upload a clear image of a plant leaf."
    )

    if uploaded_file is not None:

        try:

            image = Image.open(uploaded_file).convert("RGB")

            col1, col2 = st.columns([1, 1])

            with col1:

                st.markdown("### Uploaded Image")

                st.image(
                    image,
                    caption="Plant leaf image",
                    width="stretch"
                )

            with col2:

                st.markdown("### Image Details")

                st.write(f"**Width:** {image.width} pixels")
                st.write(f"**Height:** {image.height} pixels")
                st.write(f"**Format:** {uploaded_file.type}")

                st.info(
                    "For better results, use a clear image "
                    "with the leaf visible."
                )

            st.divider()

            if st.button(
                "🔍 Analyze Plant Leaf",
                type="primary",
                use_container_width=True
            ):

                with st.spinner("AI is analyzing your image..."):

                    try:

                        model, class_names = load_model()

                        predicted_label, confidence = predict_disease(
                            image,
                            model,
                            class_names
                        )

                        if "__" not in predicted_label:
                            raise ValueError(
                                "The model returned an invalid class label."
                            )

                        crop_name, disease_name = predicted_label.split(
                            "__", 1
                        )

                        crop_name = crop_name.replace("_", " ")
                        disease_name = disease_name.replace("_", " ")

                        is_healthy = (
                            "healthy" in disease_name.lower()
                            or "healty" in disease_name.lower()
                        )

                        info = get_disease_information(disease_name)

                        # Save prediction
                        save_prediction(
                            crop_name,
                            disease_name,
                            f"{confidence:.2f}%"
                        )

                        st.session_state.latest_prediction = {
                            "crop": crop_name,
                            "disease": disease_name,
                            "confidence": confidence,
                            "healthy": is_healthy,
                            "info": info
                        }

                    except Exception as error:

                        st.error(f"Prediction failed: {error}")

            # Show latest result
            result = st.session_state.latest_prediction

            if result is not None:

                st.divider()

                st.markdown(
                    '<div class="section-heading">Analysis Results</div>',
                    unsafe_allow_html=True
                )

                if result["confidence"] < CONFIDENCE_THRESHOLD:

                    st.warning(
                        "Low confidence: this prediction may be unreliable. "
                        "Try a clearer image and verify the result."
                    )

                else:

                    st.success("Analysis completed successfully.")

                col1, col2, col3 = st.columns(3)

                with col1:

                    st.metric(
                        "Crop Identified",
                        result["crop"]
                    )

                with col2:

                    st.metric(
                        "Predicted Category",
                        result["disease"]
                    )

                with col3:

                    st.metric(
                        "Confidence Score",
                        f'{result["confidence"]:.2f}%'
                    )

                st.markdown("#### Model Confidence")

                st.progress(
                    min(
                        max(result["confidence"] / 100, 0.0),
                        1.0
                    )
                )

                if result["healthy"]:

                    st.success(
                        "🌿 The model predicts a healthy leaf."
                    )

                else:

                    st.warning(
                        "The model predicts a possible disease category. "
                        "This result is not a confirmed diagnosis."
                    )

                st.markdown(
                    '<div class="section-heading">Plant Health Information</div>',
                    unsafe_allow_html=True
                )

                info = result["info"]

                if info:

                    st.markdown("**Symptoms**")
                    st.write(
                        info.get(
                            "symptoms",
                            "Information unavailable."
                        )
                    )

                else:

                    st.info(
                        "Detailed information for this category "
                        "will be added soon."
                    )

                st.subheader("Treatment recommendations")
                st.caption(
                    "An AI prediction is not a confirmed diagnosis. "
                    "Environmental risk is not a diagnosis or a treatment trigger."
                )
                category_labels = {
                    "prevention": "Prevention",
                    "cultural_practice": "Cultural practices",
                    "monitoring": "Monitoring",
                    "treatment": "Treatment",
                }
                try:
                    recommendation_result = evaluate_recommendations(
                        result["crop"],
                        result["disease"],
                        result["confidence"],
                    )
                except ValueError as error:
                    st.error(f"Recommendation check failed: {error}")
                else:
                    if recommendation_result["status"] == "unavailable":
                        st.info(RECOMMENDATION_UNAVAILABLE_MESSAGE)
                        for category in RECOMMENDATION_CATEGORIES:
                            st.markdown(
                                f"**{category_labels[category]}**"
                            )
                            st.caption(RECOMMENDATION_UNAVAILABLE_MESSAGE)
                    elif recommendation_result["status"] == "not_applicable":
                        st.info(recommendation_result["message"])
                    else:
                        st.caption(
                            f"Catalog version: {TREATMENT_CATALOG_VERSION}"
                        )
                        for category in RECOMMENDATION_CATEGORIES:
                            entries = [
                                item
                                for item in recommendation_result[
                                    "recommendations"
                                ]
                                if item["category"] == category
                            ]
                            if not entries:
                                st.markdown(
                                    f"**{category_labels[category]}**"
                                )
                                st.caption(
                                    RECOMMENDATION_UNAVAILABLE_MESSAGE
                                )
                                continue
                            st.markdown(
                                f"**{category_labels[category]}**"
                            )
                            for entry in entries:
                                st.write(entry["content"])
                                for source in entry["sources"]:
                                    st.markdown(
                                        f"[{source['title']} "
                                        f"({source['organization']})]"
                                        f"({source['url']})"
                                    )
                                    st.caption(source["evidence"])

                st.caption(
                    "AI-generated prediction. Confirm important findings "
                    "with a qualified agricultural expert."
                )

        except (UnidentifiedImageError, OSError):

            st.error(
                "Unable to read this image. Please upload a valid JPG or PNG."
            )


# ==========================================
# 11. PLANT HEALTH HISTORY PAGE
# ==========================================

elif page == "Plant Health History":

    st.header("Plant health history")
    st.caption(HISTORICAL_ANALYSIS_DISCLAIMER)

    plant_profiles = get_plants()
    if not plant_profiles:
        st.info("No plant profiles are available.")
    else:
        profiles_by_id = {profile[0]: profile for profile in plant_profiles}
        profile_options = [None, *profiles_by_id]

        def profile_label(plant_id):
            if plant_id is None:
                return "Select a plant profile"
            profile = profiles_by_id[plant_id]
            return f"{profile[1]} — {profile[2]} (ID {profile[0]})"

        selected_plant_id = st.selectbox(
            "Select a plant profile",
            options=profile_options,
            format_func=profile_label,
            key="historical_plant_id",
        )

        if selected_plant_id is not None:
            record = get_plant_health_record(selected_plant_id)
            if record is None:
                st.error("The selected plant profile is no longer available.")
            else:
                try:
                    analysis = analyze_plant_history(record)
                except ValueError as error:
                    st.error(f"Plant history could not be analyzed: {error}")
                else:
                    st.caption(analysis["plant_association_caveat"])
                    if analysis["history_status"] == "insufficient_history":
                        st.warning(INSUFFICIENT_HISTORY_MESSAGE)
                    if (
                        analysis["order_basis"]
                        != "recorded_at_utc"
                        and len(analysis["scans"]) > 1
                    ):
                        st.info(
                            "Reliable chronological ordering is unavailable. "
                            "Records are shown in database order; scan IDs "
                            "are not used to infer elapsed time."
                        )

                    st.subheader("Historical observations")
                    if analysis["scans"]:
                        for observation in analysis["scans"]:
                            with st.container(border=True):
                                st.markdown(
                                    f"**Scan #{observation['id']}**"
                                )
                                st.text(
                                    "Crop: "
                                    f"{observation['crop'] or 'Unavailable'}"
                                )
                                st.text(
                                    "Predicted category: "
                                    f"{observation['disease'] or 'Unavailable'}"
                                )
                                st.text(
                                    "Model confidence: "
                                    f"{observation['model_confidence'] or 'Unavailable'}"
                                )
                                if (
                                    observation["recorded_at_utc"]
                                    and observation["timestamp_status"]
                                    == "timezone_aware"
                                ):
                                    st.text(
                                        "Recorded at (UTC): "
                                        f"{observation['recorded_at_utc']}"
                                    )
                                elif observation["date_time"]:
                                    st.text(
                                        "Recorded time (timezone not recorded): "
                                        f"{observation['date_time']}"
                                    )
                                else:
                                    st.text("Timestamp unavailable.")
                    else:
                        st.info("No scans are currently linked to this plant.")

                    if analysis["excluded_scans"]:
                        st.warning(
                            f"{len(analysis['excluded_scans'])} scan "
                            "association(s) were excluded because ownership "
                            "or crop consistency could not be verified."
                        )

                    st.subheader("Historical category changes")
                    if analysis["category_changes"]:
                        for change in analysis["category_changes"]:
                            st.markdown(
                                f"- Predicted category changed from "
                                f"**{change['from_category']}** at scan "
                                f"#{change['from_scan_id']} to "
                                f"**{change['to_category']}** at scan "
                                f"#{change['to_scan_id']}."
                            )
                    else:
                        st.info(
                            "No comparable predicted-category changes are available."
                        )

                    st.subheader("Expert-reviewed severity assessments")
                    st.caption(
                        "Severity records are separate from AI predictions. "
                        "Categories are not converted to percentages or "
                        "compared across diseases."
                    )
                    if analysis["expert_severity_assessments"]:
                        for assessment in analysis[
                            "expert_severity_assessments"
                        ]:
                            st.markdown(
                                f"- **{assessment['severity']}** — scan "
                                f"#{assessment['scan_id']}; assessor "
                                f"{assessment['assessor']}; method "
                                f"{assessment['method'] or 'unavailable'}; "
                                f"assessed at "
                                f"{assessment['assessed_at_utc'] or 'time unavailable'}."
                            )
                    else:
                        st.info(
                            "No linked expert-reviewed severity assessments are available."
                        )


# ==========================================
# 12. CROP DISEASE OUTBREAK INTELLIGENCE
# ==========================================

elif page == "Crop Disease Outbreak Intelligence":

    st.header("Crop disease outbreak intelligence")
    st.caption(
        "Research summary of aggregate AI classifications only. "
        "No outbreak detection, alerts, or predictions are produced."
    )

    dataset = st.radio(
        "Dataset",
        ["Real database summary", "Synthetic demonstration"],
        horizontal=True,
        key="outbreak_dataset",
    )

    if dataset == "Synthetic demonstration":
        st.error("SYNTHETIC DEMONSTRATION – NOT REAL DATA")
        from backend.outbreak_demo_data import get_synthetic_demo_summary

        summary = get_synthetic_demo_summary()
    else:
        summary = build_real_observation_summary(get_outbreak_scan_records())

    st.markdown(f"**{summary['disclaimer']}**")
    st.caption(summary["limitations"])
    st.caption(f"Summary version: {summary['summary_version']}")

    coverage = summary["coverage"]
    st.caption(
        "Counts include model confidence of at least "
        f"{coverage['minimum_model_confidence_percent']}%."
    )
    metric_columns = st.columns(3)
    metric_columns[0].metric("Stored scans", coverage["stored_scan_count"])
    metric_columns[1].metric(
        "Included AI predictions",
        coverage["included_ai_prediction_count"],
    )
    metric_columns[2].metric(
        "Timezone-aware timestamps",
        coverage["timezone_aware_timestamp_count"],
    )

    detail_columns = st.columns(3)
    detail_columns[0].metric(
        "Missing timestamps",
        coverage["missing_timestamp_count"],
    )
    detail_columns[1].metric(
        "Geographic observations",
        coverage["geographic_observation_count"],
    )
    detail_columns[2].metric(
        "Geographic data",
        coverage["geographic_data_status"],
    )

    if summary["analysis_status"] == "insufficient_data":
        st.warning(summary["sufficiency_message"])
    else:
        st.info(summary["sufficiency_message"])

    st.subheader("AI-predicted observation counts")
    st.caption(
        "Grouped by exact crop and exact model class. These are not confirmed "
        "disease cases, prevalence estimates, or outbreak claims."
    )
    if summary["observation_groups"]:
        st.dataframe(
            pd.DataFrame(summary["observation_groups"]),
            width="stretch",
            hide_index=True,
        )
    else:
        st.info("No AI-predicted observations meet the summary criteria.")

    if summary["is_synthetic"]:
        st.subheader("Synthetic area groupings (illustrative only)")
        st.dataframe(
            pd.DataFrame(summary["synthetic_area_groups"]),
            width="stretch",
            hide_index=True,
        )
        st.subheader("Synthetic date groupings (UTC; illustrative only)")
        st.dataframe(
            pd.DataFrame(summary["daily_observation_counts"]),
            width="stretch",
            hide_index=True,
        )


# ==========================================
# 12. PREDICTION HISTORY PAGE
# ==========================================

elif page == "Prediction History":

    st.markdown(
        '<div class="main-title">Prediction History</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">View all previously stored plant disease predictions.</div>',
        unsafe_allow_html=True
    )

    if not df.empty:

        st.metric("Total Stored Records", len(df))

        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True
        )

        csv_data = df.to_csv(index=False).encode("utf-8")

        st.download_button(
            "⬇️ Download History as CSV",
            data=csv_data,
            file_name="cropcare_prediction_history.csv",
            mime="text/csv"
        )

        st.divider()

        if st.button("🗑️ Clear All Prediction History"):

            clear_history()

            st.session_state.latest_prediction = None

            st.success("Prediction history cleared.")

            st.rerun()

    else:

        st.info("No prediction records are available yet.")


# ==========================================
# 12. ABOUT PROJECT PAGE
# ==========================================

elif page == "About Project":

    st.markdown(
        '<div class="main-title">About CropCare AI</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="subtitle">An AI-powered plant leaf disease detection project.</div>',
        unsafe_allow_html=True
    )

    st.markdown("""
    <div class="hero">
        <h1>Technology for Healthier Crops 🌱</h1>
        <p>
        CropCare AI uses deep learning to classify plant leaf images
        into crop and disease categories.
        </p>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("### Project Overview")

    st.write(
        "CropCare AI is a machine learning application designed to "
        "identify possible plant leaf diseases from uploaded images. "
        "It uses a trained MobileNetV2 model and presents the prediction "
        "through an interactive Streamlit interface."
    )

    st.markdown("### Technology Stack")

    tech_col1, tech_col2 = st.columns(2)

    with tech_col1:

        st.markdown("""
        - Python
        - TensorFlow / Keras
        - MobileNetV2
        - NumPy
        """)

    with tech_col2:

        st.markdown("""
        - Streamlit
        - Pandas
        - SQLite
        - Pillow
        """)

    st.markdown("### Dataset Information")

    st.write(
        "The current dataset contains 1,545 leaf images "
        "organized into 29 crop-disease categories."
    )

    st.markdown("### Model Information")

    st.write(
        "The project uses MobileNetV2 transfer learning. "
        "The model was trained to classify the 29 dataset categories."
    )

    st.warning(
        "CropCare AI is an educational project. Its predictions "
        "should not replace professional agricultural diagnosis."
    )


# ==========================================
# 13. FOOTER
# ==========================================

st.divider()

st.markdown(
    """
    <div style="text-align:center; color:#718074; padding:12px;">
        <b>🌱 CropCare AI</b><br>
        AI-Powered Plant Disease Detection System<br>
        <small>Built with Python, TensorFlow, Streamlit and SQLite</small>
    </div>
    """,
    unsafe_allow_html=True
)
