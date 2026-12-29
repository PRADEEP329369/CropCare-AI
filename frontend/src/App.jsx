import { lazy, Suspense, useEffect, useRef, useState } from "react";
import axios from "axios";
import {
  LayoutDashboard, ScanSearch, History, Leaf, Sprout, Upload,
  Activity, ShieldCheck, AlertTriangle, Trash2, Download, Menu,
  X, CheckCircle2, LoaderCircle, ImagePlus, ArrowRight,
  Flower2, Plus, CalendarDays, Search, Camera, CloudSun,
  HeartPulse, Stethoscope, ChevronRight, Bell, GitCompareArrows, Bot,
  Settings2
} from "lucide-react";
import { createExplainabilityView } from "./explainability.js";
import { getRequestErrorMessage } from "./requestErrors.js";
import {
  severityLabel,
  severityOptions,
  severitySourceLabel,
  validationStatusLabel
} from "./severity.js";
import {
  buildScanInsights,
  buildScanTrendData,
  isHealthyClassification
} from "./dashboardAnalytics.js";
import { buildScanReportHtml } from "./scanReport.js";
import { validatePlantImage } from "./imageUpload.js";
import "./index.css";

const API = "http://127.0.0.1:8000";
const MIN_AVERAGE_BRIGHTNESS = 55;
const MIN_LAPLACIAN_VARIANCE = 70;
const DashboardCharts = lazy(() => import("./DashboardCharts.jsx"));
const EnvironmentalRiskPanel = lazy(
  () => import("./EnvironmentalRiskPanel.jsx")
);
const PlantHealthProgress = lazy(() => import("./PlantHealthProgress.jsx"));
const TreatmentRecommendations = lazy(
  () => import("./TreatmentRecommendations.jsx")
);
const OutbreakIntelligence = lazy(() => import("./OutbreakIntelligence.jsx"));
const PlantHealthComparison = lazy(
  () => import("./PlantHealthComparison.jsx")
);
const CropCareCalendar = lazy(() => import("./CropCareCalendar.jsx"));
const NotificationCenter = lazy(() => import("./NotificationCenter.jsx"));
const AgricultureAssistant = lazy(
  () => import("./AgricultureAssistant.jsx")
);
const DiseaseAnalytics = lazy(() => import("./DiseaseAnalytics.jsx"));
const UserSettings = lazy(() => import("./UserSettings.jsx"));

const normalizeCrop = (crop) =>
  String(crop || "").trim().toLowerCase();

const inspectImageQuality = (file) =>
  new Promise((resolve, reject) => {
    const image = new Image();
    const objectUrl = URL.createObjectURL(file);

    image.onload = () => {
      try {
        const scale = Math.min(1, 320 / Math.max(image.width, image.height));
        const width = Math.max(1, Math.round(image.width * scale));
        const height = Math.max(1, Math.round(image.height * scale));
        const canvas = document.createElement("canvas");
        canvas.width = width;
        canvas.height = height;

        const context = canvas.getContext("2d", {
          willReadFrequently: true
        });

        if (!context) throw new Error("Canvas is unavailable.");

        context.drawImage(image, 0, 0, width, height);
        const pixels = context.getImageData(0, 0, width, height).data;
        const grayscale = new Float32Array(width * height);
        let brightnessTotal = 0;

        for (let pixel = 0; pixel < grayscale.length; pixel += 1) {
          const offset = pixel * 4;
          const gray =
            0.299 * pixels[offset] +
            0.587 * pixels[offset + 1] +
            0.114 * pixels[offset + 2];

          grayscale[pixel] = gray;
          brightnessTotal += gray;
        }

        const averageBrightness = brightnessTotal / grayscale.length;
        let laplacianTotal = 0;
        let laplacianSquaredTotal = 0;
        let sampleCount = 0;

        for (let y = 1; y < height - 1; y += 1) {
          for (let x = 1; x < width - 1; x += 1) {
            const index = y * width + x;
            const laplacian =
              4 * grayscale[index] -
              grayscale[index - 1] -
              grayscale[index + 1] -
              grayscale[index - width] -
              grayscale[index + width];

            laplacianTotal += laplacian;
            laplacianSquaredTotal += laplacian * laplacian;
            sampleCount += 1;
          }
        }

        const laplacianMean = sampleCount
          ? laplacianTotal / sampleCount
          : 0;

        const blurScore = sampleCount
          ? laplacianSquaredTotal / sampleCount - laplacianMean ** 2
          : 0;

        const warnings = [];

        if (averageBrightness < MIN_AVERAGE_BRIGHTNESS) {
          warnings.push(
            "This photo is too dark. Move the plant into brighter, even light and retake the photo."
          );
        }

        if (blurScore < MIN_LAPLACIAN_VARIANCE) {
          warnings.push(
            "This photo looks blurry. Hold your phone steady, focus on the leaf and retake the photo."
          );
        }

        resolve({ warnings });
      } catch (error) {
        reject(error);
      } finally {
        URL.revokeObjectURL(objectUrl);
      }
    };

    image.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      reject(new Error("The selected image could not be checked."));
    };

    image.src = objectUrl;
  });

function App() {
  const [page, setPage] = useState("overview");
  const [mobileMenu, setMobileMenu] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchState, setSearchState] = useState({
    query: "",
    results: [],
    error: "",
    loading: false
  });
  const [assistantPrompt, setAssistantPrompt] = useState("");
  const [diseaseAlertsOnly, setDiseaseAlertsOnly] = useState(false);
  const [connected, setConnected] = useState(false);
  const [backendChecked, setBackendChecked] = useState(false);
  const [chartRangeDays, setChartRangeDays] = useState(7);
  const [stats, setStats] = useState({});
  const [dashboardLoading, setDashboardLoading] = useState(true);
  const [dashboardError, setDashboardError] = useState("");
  const [history, setHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyError, setHistoryError] = useState("");
  const [plantsDataLoading, setPlantsDataLoading] = useState(true);
  const [plantsError, setPlantsError] = useState("");
  const [notificationUnreadCount, setNotificationUnreadCount] = useState(0);
  const [dragActive, setDragActive] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(null);
  const [error, setError] = useState("");
  const [quality, setQuality] = useState(null);
  const [qualityChecking, setQualityChecking] = useState(false);
  const [qualityError, setQualityError] = useState("");
  const fileInputRef = useRef(null);
  const searchInputRef = useRef(null);
  const searchContainerRef = useRef(null);
  const plantNameInputRef = useRef(null);
  const qualityCheckId = useRef(0);

  // Plant Tracking state
  const [plants, setPlants] = useState([]);
  const [selectedPlant, setSelectedPlant] = useState(null);
  const [plantRecord, setPlantRecord] = useState(null);
  const [plantProgressRefreshToken, setPlantProgressRefreshToken] = useState(0);
  const [plantName, setPlantName] = useState("");
  const [plantCrop, setPlantCrop] = useState("");
  const [treatmentName, setTreatmentName] = useState("");
  const [treatmentDetails, setTreatmentDetails] = useState("");
  const [treatmentScanId, setTreatmentScanId] = useState("");
  const [recommendationScanId, setRecommendationScanId] = useState("");
  const [recommendationResult, setRecommendationResult] = useState(null);
  const [recommendationLoading, setRecommendationLoading] = useState(false);
  const [assignScanId, setAssignScanId] = useState("");
  const [plantLoading, setPlantLoading] = useState(false);
  const [plantMessage, setPlantMessage] = useState("");
  const [expertToken, setExpertToken] = useState("");
  const [severityScanId, setSeverityScanId] = useState("");
  const [severityValue, setSeverityValue] = useState("mild");
  const [severitySaving, setSeveritySaving] = useState(false);
  const [severityMessage, setSeverityMessage] = useState("");
  const [environmentLatitude, setEnvironmentLatitude] = useState("");
  const [environmentLongitude, setEnvironmentLongitude] = useState("");
  const [environmentScanId, setEnvironmentScanId] = useState("");
  const [environmentConsent, setEnvironmentConsent] = useState(false);
  const [environmentSaving, setEnvironmentSaving] = useState(false);
  const [environmentMessage, setEnvironmentMessage] = useState("");
  const predictionRequestId = useRef(0);
  const explainability = createExplainabilityView(result, preview);

  const checkBackend = async () => {
    try {
      await axios.get(`${API}/api/health`);
      return true;
    } catch {
      return false;
    }
  };

  const loadDashboard = async () => {
    setDashboardLoading(true);
    setDashboardError("");
    try {
      const response = await axios.get(`${API}/api/dashboard`);
      setStats(response.data);
    } catch (requestError) {
      console.error("Dashboard error:", requestError);
      setDashboardError(
        getRequestErrorMessage(
          requestError,
          "Dashboard data could not be loaded. Check the backend connection and try again."
        )
      );
      return null;
    } finally {
      setDashboardLoading(false);
    }
    return true;
  };

  const loadHistory = async () => {
    setHistoryLoading(true);
    setHistoryError("");
    try {
      const response = await axios.get(`${API}/api/history`);
      const records = Array.isArray(response.data)
        ? response.data
        : response.data.records || [];

      setHistory(records);
      return records;
    } catch (requestError) {
      console.error("History error:", requestError);
      setHistoryError(
        getRequestErrorMessage(
          requestError,
          "Scan history could not be loaded. Check the backend connection and try again."
        )
      );
      return null;
    } finally {
      setHistoryLoading(false);
    }
  };

  const loadPlants = async () => {
    setPlantsDataLoading(true);
    setPlantsError("");
    try {
      const response = await axios.get(`${API}/api/plants`);
      setPlants(Array.isArray(response.data) ? response.data : []);
      return true;
    } catch (requestError) {
      console.error("Plant loading error:", requestError);
      setPlantsError(
        getRequestErrorMessage(
          requestError,
          "Plant profiles could not be loaded. Check the backend connection and try again."
        )
      );
      return false;
    } finally {
      setPlantsDataLoading(false);
    }
  };

  useEffect(() => {
    Promise.resolve().then(() => {
      checkBackend().then((isConnected) => {
        setConnected(isConnected);
        setBackendChecked(true);
      });
      loadDashboard();
      loadHistory();
      loadPlants();
    });
  }, []);

  useEffect(() => {
    const query = searchQuery.trim();
    if (!searchOpen || query.length < 2) return undefined;

    const controller = new AbortController();
    const timeout = window.setTimeout(async () => {
      setSearchState({ query, results: [], error: "", loading: true });
      try {
        const response = await axios.get(`${API}/api/search`, {
          params: { query },
          signal: controller.signal
        });
        if (!controller.signal.aborted) {
          setSearchState({
            query,
            results: Array.isArray(response.data.results)
              ? response.data.results
              : [],
            error: "",
            loading: false
          });
        }
      } catch (requestError) {
        if (!controller.signal.aborted) {
          setSearchState({
            query,
            results: [],
            error:
              requestError.response?.data?.detail ||
              "Search is unavailable. Check the backend connection.",
            loading: false
          });
        }
      }
    }, 180);

    return () => {
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, [searchQuery, searchOpen]);

  useEffect(() => {
    const handleGlobalKeys = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setSearchOpen(true);
        searchInputRef.current?.focus();
      } else if (event.key === "Escape" && searchOpen) {
        setSearchOpen(false);
        searchInputRef.current?.blur();
      }
    };

    document.addEventListener("keydown", handleGlobalKeys);
    return () => document.removeEventListener("keydown", handleGlobalKeys);
  }, [searchOpen]);

  useEffect(() => {
    const handleOutsidePointer = (event) => {
      if (
        searchContainerRef.current &&
        !searchContainerRef.current.contains(event.target)
      ) {
        setSearchOpen(false);
      }
    };
    document.addEventListener("pointerdown", handleOutsidePointer);
    return () => document.removeEventListener("pointerdown", handleOutsidePointer);
  }, []);

  useEffect(() => {
    return () => {
      if (preview) URL.revokeObjectURL(preview);
    };
  }, [preview]);

  const refreshPlantRecord = async (plant) => {
    const response = await axios.get(
      `${API}/api/plants/${plant.id}/record`
    );

    if (selectedPlant?.id === plant.id) {
      setPlantRecord(response.data);
      setPlantProgressRefreshToken((token) => token + 1);
    }

    return response.data;
  };

  const addEnvironmentalAssessment = async (event) => {
    event.preventDefault();

    if (!selectedPlant) return;
    const latitude = Number(environmentLatitude);
    const longitude = Number(environmentLongitude);
    if (
      !environmentConsent ||
      !Number.isFinite(latitude) ||
      !Number.isFinite(longitude) ||
      latitude < -90 ||
      latitude > 90 ||
      longitude < -180 ||
      longitude > 180
    ) {
      setEnvironmentMessage(
        "Enter valid approximate coordinates and explicitly consent to their use."
      );
      return;
    }

    setEnvironmentSaving(true);
    setEnvironmentMessage("");

    try {
      const response = await axios.post(
        `${API}/api/plants/${selectedPlant.id}/environmental-risk-assessments`,
        {
          latitude,
          longitude,
          location_consent: true,
          scan_id: environmentScanId ? Number(environmentScanId) : null
        }
      );

      await refreshPlantRecord(selectedPlant);
      setEnvironmentMessage(
        `${response.data.risk_assessments.length} environmental rule result(s) recorded. This is not a disease diagnosis.`
      );
    } catch (err) {
      const detail = err.response?.data?.detail;
      setEnvironmentMessage(
        typeof detail === "string"
          ? detail
          : "Unable to retrieve environmental data or save its assessment."
      );
    } finally {
      setEnvironmentLatitude("");
      setEnvironmentLongitude("");
      setEnvironmentScanId("");
      setEnvironmentConsent(false);
      setEnvironmentSaving(false);
    }
  };

  const addTreatmentRecord = async (event) => {
    event.preventDefault();

    if (!selectedPlant) return;
    if (!treatmentName.trim() || !treatmentDetails.trim()) {
      setPlantMessage("Enter a treatment name and details.");
      return;
    }

    setPlantLoading(true);
    setPlantMessage("");

    try {
      await axios.post(
        `${API}/api/plants/${selectedPlant.id}/treatments`,
        {
          treatment_name: treatmentName.trim(),
          details: treatmentDetails.trim(),
          scan_id: treatmentScanId ? Number(treatmentScanId) : null
        }
      );

      await refreshPlantRecord(selectedPlant);
      setTreatmentName("");
      setTreatmentDetails("");
      setTreatmentScanId("");
      setPlantMessage("Treatment record added to the plant health record.");
    } catch (err) {
      setPlantMessage(
        err.response?.data?.detail || "Unable to save treatment record."
      );
    } finally {
      setPlantLoading(false);
    }
  };

  const requestTreatmentRecommendations = async (scanId) => {
    if (!selectedPlant || !Number.isInteger(scanId) || scanId < 1) return;

    setRecommendationLoading(true);
    setRecommendationResult(null);
    try {
      const response = await axios.post(
        `${API}/api/plants/${selectedPlant.id}/scans/${scanId}/recommendations`
      );
      setRecommendationResult(response.data);
      if (response.data.status === "available") {
        await refreshPlantRecord(selectedPlant);
      }
    } catch (err) {
      setRecommendationResult({
        status: "error",
        message:
          err.response?.data?.detail ||
          "Unable to retrieve verified recommendations."
      });
    } finally {
      setRecommendationLoading(false);
    }
  };

  const addManualSeverityAssessment = async (event) => {
    event.preventDefault();

    if (!selectedPlant || !severityScanId || !expertToken.trim()) {
      setSeverityMessage(
        "Select a scan and enter an authorized expert token."
      );
      return;
    }

    const scanId = Number(severityScanId);
    if (!Number.isInteger(scanId) || scanId < 1) {
      setSeverityMessage("Select a valid scan.");
      return;
    }

    setSeveritySaving(true);
    setSeverityMessage("");

    try {
      const response = await axios.post(
        `${API}/api/plants/${selectedPlant.id}/scans/${scanId}/severity-assessments`,
        { severity: severityValue },
        {
          headers: {
            Authorization: `Bearer ${expertToken.trim()}`
          }
        }
      );

      await refreshPlantRecord(selectedPlant);
      setSeverityScanId("");
      setSeverityValue("mild");
      setSeverityMessage(
        `Manual assessment recorded for scan #${response.data.scan_id}.`
      );
    } catch (err) {
      const detail = err.response?.data?.detail;
      setSeverityMessage(
        typeof detail === "string"
          ? detail
          : "Unable to save the expert severity assessment."
      );
    } finally {
      setExpertToken("");
      setSeveritySaving(false);
    }
  };

  // Create a new plant profile.
  const createPlantProfile = async (event) => {
    event.preventDefault();

    if (!plantName.trim() || !plantCrop.trim()) {
      setPlantMessage("Please enter both plant name and crop.");
      return;
    }

    setPlantLoading(true);
    setPlantMessage("");

    try {
      await axios.post(`${API}/api/plants`, {
        plant_name: plantName.trim(),
        crop: plantCrop.trim()
      });

      setPlantName("");
      setPlantCrop("");
      setPlantMessage("Plant profile created successfully!");

      await loadPlants();
    } catch (err) {
      setPlantMessage(
        err.response?.data?.detail || "Unable to create plant profile."
      );
    } finally {
      setPlantLoading(false);
    }
  };

  // Delete one plant profile without deleting its prediction history.
  const deletePlantProfile = async (plant) => {
    const confirmed = window.confirm(
      `Delete ${plant.plant_name} (Plant ID ${plant.id})?\n\n` +
      "Its assigned scans will remain in prediction history but will be unassigned."
    );

    if (!confirmed) return;

    setPlantLoading(true);
    setPlantMessage("");

    try {
      await axios.delete(`${API}/api/plants/${plant.id}`);

      if (selectedPlant?.id === plant.id) {
        setSelectedPlant(null);
        setPlantRecord(null);
        setAssignScanId("");
        setRecommendationScanId("");
        setRecommendationResult(null);
        setTreatmentScanId("");
        setExpertToken("");
        setSeverityScanId("");
        setSeverityMessage("");
        setEnvironmentLatitude("");
        setEnvironmentLongitude("");
        setEnvironmentScanId("");
        setEnvironmentConsent(false);
        setEnvironmentMessage("");
      }

      await loadPlants();
      await loadHistory();
      setPlantMessage(
        `${plant.plant_name} (Plant ID ${plant.id}) was deleted. Its prediction history was preserved.`
      );
    } catch (err) {
      setPlantMessage(
        err.response?.data?.detail || "Unable to delete this plant profile."
      );
    } finally {
      setPlantLoading(false);
    }
  };

  // Open a selected plant's timeline.
  const openPlantTimeline = async (plant) => {
    setSelectedPlant(plant);
    setPlantRecord(null);
    setAssignScanId("");
    setRecommendationScanId("");
    setRecommendationResult(null);
    setTreatmentScanId("");
    setEnvironmentLatitude("");
    setEnvironmentLongitude("");
    setEnvironmentScanId("");
    setEnvironmentConsent(false);
    setEnvironmentMessage("");
    setPlantMessage("");
    setExpertToken("");
    setSeverityScanId("");
    setSeverityMessage("");
    setPlantLoading(true);

    try {
      const response = await axios.get(
        `${API}/api/plants/${plant.id}/record`
      );

      setPlantRecord(response.data);
      setPlantProgressRefreshToken((token) => token + 1);
    } catch (err) {
      setPlantMessage(
        err.response?.data?.detail || "Unable to load plant timeline."
      );
    } finally {
      setPlantLoading(false);
    }
  };

  // Assign an existing scan to a plant manually.
  const assignScan = async () => {
    if (!selectedPlant || !assignScanId) {
      setPlantMessage("Please select a scan first.");
      return;
    }

    setPlantLoading(true);
    setPlantMessage("");

    try {
      await axios.post(
        `${API}/api/plants/${selectedPlant.id}/scans/${assignScanId}`
      );

      await refreshPlantRecord(selectedPlant);
      setPlantMessage("Scan assigned successfully!");
      setAssignScanId("");

      await loadHistory();
    } catch (err) {
      setPlantMessage(
        err.response?.data?.detail || "Unable to assign scan."
      );
    } finally {
      setPlantLoading(false);
    }
  };

  // Select and check an image.
  const chooseImageFile = async (file) => {
    if (!file) return;

    const validationMessage = validatePlantImage(file);
    if (validationMessage) {
      setError(validationMessage);
      return;
    }

    predictionRequestId.current += 1;
    setLoading(false);
    setUploadProgress(null);
    setSelectedFile(file);
    setPreview(URL.createObjectURL(file));
    setResult(null);
    setError("");
    setQuality(null);
    setQualityError("");
    setPlantMessage("");
    setQualityChecking(true);

    const checkId = qualityCheckId.current + 1;
    qualityCheckId.current = checkId;

    try {
      const assessment = await inspectImageQuality(file);

      if (qualityCheckId.current === checkId) {
        setQuality(assessment);
      }
    } catch {
      if (qualityCheckId.current === checkId) {
        setQualityError(
          "The photo quality could not be checked. Please choose another image."
        );
      }
    } finally {
      if (qualityCheckId.current === checkId) {
        setQualityChecking(false);
      }
    }
  };

  const chooseImage = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    await chooseImageFile(file);
  };

  const dropImage = async (event) => {
    event.preventDefault();
    setDragActive(false);
    await chooseImageFile(event.dataTransfer.files?.[0]);
  };

  const removeSelectedImage = () => {
    predictionRequestId.current += 1;
    qualityCheckId.current += 1;
    setSelectedFile(null);
    setPreview("");
    setResult(null);
    setLoading(false);
    setUploadProgress(null);
    setQuality(null);
    setQualityError("");
    setQualityChecking(false);
    setError("");
    setPlantMessage("");
  };

  // Predict disease and automatically assign accepted scans.
  const predictDisease = async () => {
    if (!selectedFile) {
      setError("Please upload a leaf image first.");
      return;
    }

    const requestId = predictionRequestId.current + 1;
    predictionRequestId.current = requestId;
    const fileToAnalyze = selectedFile;
    const plantToAssign = selectedPlant;

    setLoading(true);
    setUploadProgress(null);
    setError("");
    setResult(null);
    setPlantMessage("");

    try {
      // Record existing scan IDs before prediction.
      const previousHistory = await loadHistory();

      if (previousHistory === null) {
        throw new Error(
          "Unable to load scan history before prediction."
        );
      }

      if (predictionRequestId.current !== requestId) return;

      const previousIds = new Set(
        previousHistory.map((scan) => String(scan.id))
      );

      const formData = new FormData();
      formData.append("file", fileToAnalyze);
      const scanDateTime = new Date().toLocaleString();

      // Send the image to the backend.
      const response = await axios.post(
        `${API}/api/predict`,
        formData,
        {
          onUploadProgress: (progressEvent) => {
            if (progressEvent.total) {
              setUploadProgress(
                Math.min(
                  100,
                  Math.round((progressEvent.loaded / progressEvent.total) * 100)
                )
              );
            }
          }
        }
      );

      if (predictionRequestId.current !== requestId) return;

      const prediction = response.data;
      setResult({
        ...prediction,
        scan_date_time:
          prediction.scan_date_time || prediction.date_time || scanDateTime
      });

      await loadDashboard();
      if (predictionRequestId.current !== requestId) return;

      // Low-confidence results must never be assigned.
      if (prediction.low_confidence) {
        setPlantMessage(
          "Low-confidence prediction. This scan was not assigned to any plant."
        );

        await loadHistory();
        return;
      }

      // Refresh history after an accepted prediction.
      const updatedHistory = await loadHistory();
      if (predictionRequestId.current !== requestId) return;

      if (updatedHistory === null) {
        setPlantMessage(
          "Prediction completed, but scan history could not be refreshed."
        );
        return;
      }

      const predictionConfidence = Number(prediction.confidence);
      const matchingReportScans = updatedHistory.filter((scan) => {
        const savedConfidence = Number(
          String(scan.confidence || "").replace("%", "")
        );
        return (
          !previousIds.has(String(scan.id)) &&
          normalizeCrop(scan.crop) === normalizeCrop(prediction.crop) &&
          scan.disease === prediction.disease &&
          Number.isFinite(savedConfidence) &&
          savedConfidence === predictionConfidence
        );
      });
      const matchingReportScan =
        matchingReportScans.length === 1 ? matchingReportScans[0] : null;

      setResult({
        ...prediction,
        scan_id: matchingReportScan?.id,
        scan_date_time:
          matchingReportScan?.date_time ||
          prediction.scan_date_time ||
          prediction.date_time ||
          scanDateTime
      });

      // No selected plant means no automatic assignment.
      if (!plantToAssign) {
        setPlantMessage(
          "Prediction completed. Select a plant before scanning to enable automatic assignment."
        );
        return;
      }

      // Check crop compatibility before assigning.
      const detectedCrop = normalizeCrop(prediction.crop);
      const selectedCrop = normalizeCrop(plantToAssign.crop);

      if (!detectedCrop || detectedCrop !== selectedCrop) {
        setPlantMessage(
          `Scan was saved, but not assigned. Detected crop: ${prediction.crop || "Unknown"}. Selected plant: ${plantToAssign.plant_name} (${plantToAssign.crop}).`
        );
        return;
      }

      // Find the new scan by comparing IDs.
      const matchingScan = updatedHistory
        .filter((scan) => !previousIds.has(String(scan.id)))
        .filter(
          (scan) => normalizeCrop(scan.crop) === detectedCrop
        )
        .sort((a, b) => Number(b.id) - Number(a.id))[0];

      if (!matchingScan) {
        setPlantMessage(
          "Prediction completed, but the newly saved scan could not be identified. You can assign it manually from Plant Tracking."
        );
        return;
      }

      // Assign the new scan to the selected plant.
      try {
        await axios.post(
          `${API}/api/plants/${plantToAssign.id}/scans/${matchingScan.id}`
        );

        if (predictionRequestId.current !== requestId) return;

        // Refresh the plant's timeline.
        await refreshPlantRecord(plantToAssign);

        if (predictionRequestId.current !== requestId) return;

        setPlantMessage(
          `Scan #${matchingScan.id} was automatically assigned to ${plantToAssign.plant_name} (Plant ID ${plantToAssign.id}).`
        );
      } catch (assignmentError) {
        if (predictionRequestId.current !== requestId) return;

        console.error(
          "Automatic assignment error:",
          assignmentError
        );

        setPlantMessage(
          assignmentError.response?.data?.detail ||
          "Prediction was saved, but automatic assignment failed. You can assign this scan manually from Plant Tracking."
        );
      }
    } catch (err) {
      if (predictionRequestId.current !== requestId) return;

      setError(
        err.response?.data?.detail ||
        err.message ||
        "Prediction failed. Please check whether the Python backend is running."
      );
    } finally {
      if (predictionRequestId.current === requestId) {
        setLoading(false);
        setUploadProgress(null);
      }
    }
  };

  // Create a print-ready scan report that the user can save as a PDF.
  const downloadScanReport = () => {
    if (!result) return;

    const reportWindow = window.open("", "_blank", "width=900,height=720");
    if (!reportWindow) {
      alert("Please allow pop-ups for CropCare AI to create your scan report.");
      return;
    }

    const reportRecommendations =
      result.scan_id &&
      recommendationResult?.status === "available" &&
      recommendationResult.scan_id === result.scan_id
        ? recommendationResult.recommendations
        : [];

    reportWindow.document.write(
      buildScanReportHtml({
        result,
        preview,
        recommendations: reportRecommendations
      })
    );
    reportWindow.document.close();
  };

  // Clear all scan history.
  const clearHistory = async () => {
    if (!window.confirm(
      "Are you sure you want to clear all scan history? This will also remove scans from plant timelines."
    )) {
      return;
    }

    try {
      await axios.delete(`${API}/api/history`);

      setHistory([]);
      await loadDashboard();
      if (selectedPlant) {
        await refreshPlantRecord(selectedPlant);
      }

      setPlantMessage("Scan history cleared.");
    } catch {
      setError("Unable to clear history.");
    }
  };

  // Export scan history as CSV.
  const exportHistory = () => {
    if (!history.length) {
      alert("There is no history to export.");
      return;
    }

    const rows = [
      ["Date", "Crop", "Disease", "Confidence"],
      ...history.map((item) => [
        item.date_time,
        item.crop,
        item.disease,
        item.confidence
      ])
    ];

    const csv = rows
      .map((row) =>
        row.map((value) =>
          `"${String(value ?? "").replace(/"/g, '""')}"`
        ).join(",")
      )
      .join("\n");

    const blob = new Blob([csv], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = "cropcare-scan-history.csv";
    link.click();

    URL.revokeObjectURL(url);
  };

  // Change application page.
  const changePage = (nextPage) => {
    setPage(nextPage);
    setMobileMenu(false);
    setError("");
    setPlantMessage("");

    if (nextPage === "plants" || nextPage === "detection") {
      loadPlants();
    }

    if (nextPage === "history") {
      loadHistory();
    }
  };

  const selectGlobalSearchResult = (item) => {
    setSearchOpen(false);
    if (item.type === "scan") {
      setDiseaseAlertsOnly(false);
      setSearchQuery(item.search_text || item.title);
      changePage("history");
      return;
    }

    if (item.type === "plant" || item.type === "treatment") {
      if (item.type === "treatment" && !item.plant_id) {
        setError("This saved treatment record is not linked to a plant profile.");
        return;
      }
      const plant = plants.find(
        (entry) => Number(entry.id) === Number(item.plant_id || item.id)
      ) || {
        id: item.plant_id || item.id,
        plant_name: item.plant_name || item.title,
        crop: item.crop || ""
      };
      setSelectedPlant(plant);
      setPlantRecord(null);
      changePage("plants");
      axios
        .get(`${API}/api/plants/${plant.id}/record`)
        .then((response) => setPlantRecord(response.data))
        .catch((requestError) => {
          setError(
            requestError.response?.data?.detail ||
              "Unable to load this plant's saved health record."
          );
        });
      return;
    }

    if (item.type === "disease") {
      setAssistantPrompt(
        `What symptoms are listed for ${item.title}?`
      );
      changePage("assistant");
    }
  };

  const runQuickAction = (action) => {
    setSearchOpen(false);
    if (action === "scan") {
      changePage("detection");
      fileInputRef.current?.click();
    } else if (action === "history") {
      setDiseaseAlertsOnly(false);
      changePage("history");
    } else if (action === "plant") {
      changePage("plants");
      window.setTimeout(() => plantNameInputRef.current?.focus(), 0);
    } else if (action === "comparison") {
      changePage("comparison");
    }
  };

  const getValue = (...keys) => {
    for (const key of keys) {
      if (stats[key] !== undefined && stats[key] !== null) {
        return stats[key];
      }
    }

    return 0;
  };

  const total = getValue(
    "total_predictions",
    "total_scans",
    "total"
  );

  const healthy = getValue(
    "healthy_predictions",
    "healthy_count",
    "healthy"
  );

  const diseased = getValue(
    "disease_predictions",
    "diseased_count",
    "diseased"
  );

  const latestScan = history[0] || null;
  const latestConfidence = latestScan
    ? Number(String(latestScan.confidence || "").replace("%", ""))
    : 0;
  const latestConfidenceWidth = Number.isFinite(latestConfidence)
    ? Math.min(100, Math.max(0, latestConfidence))
    : 0;
  const healthTrendData = buildScanTrendData(
    history,
    chartRangeDays
  );
  const sparklineData = buildScanTrendData(history, 7);
  const dashboardInsights = buildScanInsights(history);
  const activeSearchState =
    searchState.query === searchQuery.trim() ? searchState : null;
  const searchResults = activeSearchState?.results || [];
  const searchError = activeSearchState?.error || "";
  const searchLoading =
    searchQuery.trim().length >= 2 &&
    (!activeSearchState || activeSearchState.loading);

  const normalizedSearch = searchQuery.trim().toLowerCase();
  const filteredHistory = history.filter((scan) => {
    const matchesSearch = [
      scan.crop,
      scan.disease,
      scan.date_time,
      scan.plant_name
    ].some((value) => String(value || "").toLowerCase().includes(normalizedSearch));

    return (!diseaseAlertsOnly || !isHealthyClassification(scan.disease)) &&
      matchesSearch;
  });

  // Use each plant's latest assigned scan for the plant health overview.
  const latestScanByPlant = new Map();

  [...history]
    .filter((scan) => scan.plant_id !== null && scan.plant_id !== undefined)
    .sort((a, b) => Number(a.id) - Number(b.id))
    .forEach((scan) => {
      latestScanByPlant.set(String(scan.plant_id), scan);
    });

  const plantsWithLatestScans = [...latestScanByPlant.values()];
  const healthyPlants = plantsWithLatestScans.filter((scan) =>
    isHealthyClassification(scan.disease)
  ).length;
  const diseasedPlants = plantsWithLatestScans.filter((scan) =>
    !isHealthyClassification(scan.disease)
  ).length;
  const plantsWithoutScans = Math.max(0, plants.length - plantsWithLatestScans.length);

  return (
    <div className="app-shell">
      <input
        id="leaf-image-input"
        ref={fileInputRef}
        type="file"
        accept="image/png,image/jpeg,image/jpg"
        onChange={chooseImage}
        hidden
      />
      {mobileMenu && (
        <div
          className="mobile-overlay"
          onClick={() => setMobileMenu(false)}
        />
      )}

      <aside className={`sidebar ${mobileMenu ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-icon"><Sprout size={25} /></div>
          <div>
            <h2>CropCare<span> AI</span></h2>
            <p>SMART CARE FOR HEALTHY CROPS</p>
          </div>
          <button
            className="mobile-close"
            onClick={() => setMobileMenu(false)}
          >
            <X size={20} />
          </button>
        </div>

        <div className="nav-label">WORKSPACE</div>

        <nav className="navigation">
          <button
            className={page === "overview" ? "nav-item active" : "nav-item"}
            aria-current={page === "overview" ? "page" : undefined}
            onClick={() => changePage("overview")}
          >
            <LayoutDashboard size={19} /> Dashboard
          </button>

          <button
            className={page === "detection" ? "nav-item active" : "nav-item"}
            aria-current={page === "detection" ? "page" : undefined}
            onClick={() => changePage("detection")}
          >
            <ScanSearch size={19} /> Disease Detection
          </button>

          <button
            className={page === "outbreak" ? "nav-item active" : "nav-item"}
            aria-current={page === "outbreak" ? "page" : undefined}
            onClick={() => changePage("outbreak")}
          >
            <Activity size={19} /> Outbreaks
          </button>

          <button
            className={page === "plants" ? "nav-item active" : "nav-item"}
            aria-current={page === "plants" ? "page" : undefined}
            onClick={() => changePage("plants")}
          >
            <Flower2 size={19} /> Plant Care & Progress
          </button>

          <div className="nav-label nav-label-secondary">RECORDS</div>

          <button
            className={page === "history" ? "nav-item active" : "nav-item"}
            aria-current={page === "history" ? "page" : undefined}
            onClick={() => changePage("history")}
          >
            <History size={19} /> Scan History
          </button>
          <button
            className={page === "comparison" ? "nav-item active" : "nav-item"}
            aria-current={page === "comparison" ? "page" : undefined}
            onClick={() => changePage("comparison")}
          >
            <GitCompareArrows size={19} /> Compare Scans
          </button>
          <button
            className={page === "calendar" ? "nav-item active" : "nav-item"}
            aria-current={page === "calendar" ? "page" : undefined}
            onClick={() => changePage("calendar")}
          >
            <CalendarDays size={19} /> Care Calendar
          </button>
          <button
            className={page === "notifications" ? "nav-item active" : "nav-item"}
            aria-current={page === "notifications" ? "page" : undefined}
            onClick={() => changePage("notifications")}
          >
            <Bell size={19} /> Notifications
          </button>
          <button
            className={page === "assistant" ? "nav-item active" : "nav-item"}
            aria-current={page === "assistant" ? "page" : undefined}
            onClick={() => changePage("assistant")}
          >
            <Bot size={19} /> Agriculture Assistant
          </button>
          <button
            className={page === "analytics" ? "nav-item active" : "nav-item"}
            aria-current={page === "analytics" ? "page" : undefined}
            onClick={() => changePage("analytics")}
          >
            <Activity size={19} /> Disease Analytics
          </button>
          <button
            className={page === "settings" ? "nav-item active" : "nav-item"}
            aria-current={page === "settings" ? "page" : undefined}
            onClick={() => changePage("settings")}
          >
            <Settings2 size={19} /> Profile & Settings
          </button>
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-tip">
            <div className="tip-icon"><Leaf size={19} /></div>
            <h4>Grow healthier</h4>
            <p>
              Early detection helps protect crops and improve plant health.
            </p>
          </div>

          <div className="profile">
            <div className="profile-avatar">CC</div>
            <div>
              <strong>CropCare AI</strong>
              <span>Plant Health Assistant</span>
            </div>
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <button
            className="menu-button"
            onClick={() => setMobileMenu(true)}
          >
            <Menu size={22} />
          </button>

          <div className="breadcrumb">
            Workspace <span>/</span> {
              page === "overview" ? "Dashboard" :
              page === "detection" ? "Disease Detection" :
              page === "history" ? "Scan History" :
              page === "comparison" ? "Plant Health Comparison" :
              page === "calendar" ? "Crop Care Calendar" :
              page === "notifications" ? "Notifications" :
              page === "assistant" ? "Agriculture Assistant" :
              page === "analytics" ? "Disease Analytics" :
              page === "settings" ? "Profile & Settings" :
              page === "outbreak" ? "Outbreak Intelligence" : "Plant Care & Progress"
            }
          </div>

          <div className="topbar-search-container" ref={searchContainerRef}>
            <form
              className="topbar-search"
              role="search"
              onSubmit={(event) => {
                event.preventDefault();
                if (searchResults.length) {
                  selectGlobalSearchResult(searchResults[0]);
                } else if (searchQuery.trim()) {
                  setDiseaseAlertsOnly(false);
                  changePage("history");
                } else {
                  setSearchOpen(true);
                }
              }}
            >
              <Search size={17} aria-hidden="true" />
              <input
                ref={searchInputRef}
                aria-label="Search scans, plants, diseases, and saved treatments"
                aria-expanded={searchOpen}
                aria-controls="global-search-popover"
                placeholder="Search scans, plants, diseases…"
                value={searchQuery}
                onFocus={() => setSearchOpen(true)}
                onChange={(event) => setSearchQuery(event.target.value)}
              />
              <button type="submit" aria-label="Show search results">
                <ChevronRight size={17} />
              </button>
              <kbd className="search-shortcut" aria-hidden="true">Ctrl K</kbd>
            </form>
            {searchOpen && (
              <div
                className="global-search-popover"
                id="global-search-popover"
                role="region"
                aria-label="Global search and quick actions"
              >
                <div className="search-popover-heading">
                  <strong>
                    {searchQuery.trim().length >= 2
                      ? "Search results"
                      : "Quick actions"}
                  </strong>
                  {searchLoading && <span role="status">Searching…</span>}
                </div>
                {searchQuery.trim().length < 2 ? (
                  <div className="search-quick-actions">
                    <button type="button" onClick={() => runQuickAction("scan")}>
                      <Camera size={17} /> Upload image
                    </button>
                    <button type="button" onClick={() => runQuickAction("history")}>
                      <History size={17} /> Scan history
                    </button>
                    <button type="button" onClick={() => runQuickAction("plant")}>
                      <Plus size={17} /> Add a plant
                    </button>
                    <button type="button" onClick={() => runQuickAction("comparison")}>
                      <GitCompareArrows size={17} /> Compare scans
                    </button>
                  </div>
                ) : searchError ? (
                  <p className="search-popover-message" role="alert">{searchError}</p>
                ) : searchLoading ? null : searchResults.length ? (
                  <div className="search-result-list" role="list">
                    {searchResults.map((item) => (
                      <button
                        type="button"
                        className="global-search-result"
                        key={`${item.type}-${item.id}`}
                        onClick={() => selectGlobalSearchResult(item)}
                        role="listitem"
                      >
                        <span className="global-search-result-icon" aria-hidden="true">
                          {item.type === "scan" ? <ScanSearch size={17} /> :
                            item.type === "plant" ? <Leaf size={17} /> :
                              item.type === "disease" ? <Stethoscope size={17} /> :
                                <HeartPulse size={17} />}
                        </span>
                        <span className="global-search-result-copy">
                          <strong>{item.title}</strong>
                          <small>{item.subtitle}</small>
                        </span>
                        <span className="global-search-result-type">
                          {item.type === "treatment" ? "Saved treatment" : item.type}
                        </span>
                      </button>
                    ))}
                  </div>
                ) : (
                  <p className="search-popover-message">
                    {searchLoading
                      ? "Searching saved application data…"
                      : "No matching scans, plants, catalog diseases, or saved treatment records."}
                  </p>
                )}
                <div className="search-popover-footer">
                  Search uses saved CropCare data and the bundled disease catalog.
                  <span>Esc to close</span>
                </div>
              </div>
            )}
          </div>

          <button
            className="notification-button"
            type="button"
            aria-label={`View ${notificationUnreadCount} unread notifications`}
            title="View notifications"
            onClick={() => {
              setDiseaseAlertsOnly(false);
              changePage("notifications");
            }}
          >
            <Bell size={18} />
            <span>{notificationUnreadCount}</span>
          </button>

          <div
            className={`connection ${
              backendChecked ? (connected ? "online" : "offline") : "checking"
            }`}
            role="status"
          >
            <span className="status-dot" />
            {!backendChecked
              ? "Checking"
              : connected
                ? "Online"
                : "Backend Offline"}
          </div>
        </header>

        <div className="content">
          {error && (
            <div className="error-message">
              <AlertTriangle size={18} /> {error}
              <button onClick={() => setError("")}>
                <X size={16} />
              </button>
            </div>
          )}

          <Suspense
            fallback={
              <div className="async-page-loading" role="status">
                <LoaderCircle size={18} className="spin" />
                Loading page…
              </div>
            }
          >
          {page === "overview" && (
            <>
              {dashboardError && (
                <DataLoadNotice
                  message={dashboardError}
                  onRetry={loadDashboard}
                />
              )}
              {dashboardLoading && !dashboardError && (
                <DataLoadingNotice message="Loading dashboard data…" />
              )}
              <section className="dashboard-hero">
                <div className="dashboard-hero-copy">
                  <div className="eyebrow">
                    <span /> SMART AGRICULTURE, MADE PRACTICAL
                  </div>
                  <h1>Detect early.<br /><span>Grow confidently.</span></h1>
                  <p>
                    AI-powered plant health insights to help you spot concerns,
                    understand your crops, and take informed next steps.
                  </p>
                  <div className="dashboard-hero-actions">
                    <button
                      className="primary-button"
                      onClick={() => changePage("detection")}
                    >
                      <Camera size={18} /> Start scanning
                      <ArrowRight size={17} />
                    </button>
                    <button
                      className="hero-secondary-button"
                      onClick={() => changePage("plants")}
                    >
                      Explore plant care
                    </button>
                  </div>
                  <p className="dashboard-hero-note">
                    <ShieldCheck size={16} />
                    Predictions are educational insights, not confirmed diagnoses.
                  </p>
                </div>
                <div className="dashboard-hero-art" aria-hidden="true">
                  <div className="hero-orbit hero-orbit-one" />
                  <div className="hero-orbit hero-orbit-two" />
                  <div className="hero-leaf-mark">
                    <Sprout size={112} strokeWidth={1.15} />
                  </div>
                  <div className="hero-insight-card">
                    <span><ShieldCheck size={19} /></span>
                    <div>
                      <strong>Healthy crops,<br />stronger tomorrow.</strong>
                      <small>Care starts with early insight.</small>
                    </div>
                  </div>
                </div>
              </section>

              <section className="stats-grid">
                <StatCard
                  icon={<Activity />}
                  label="Total Scans"
                  value={total}
                  note="Recorded AI predictions"
                  sparklineData={sparklineData}
                  sparklineKey="total"
                  sparklineColor="#25845a"
                />
                <StatCard
                  icon={<ShieldCheck />}
                  label="Healthy Classifications"
                  value={healthy}
                  note="Scans classified as healthy"
                  sparklineData={sparklineData}
                  sparklineKey="healthy"
                  sparklineColor="#25845a"
                />
                <StatCard
                  icon={<AlertTriangle />}
                  label="Disease Classifications"
                  value={diseased}
                  note="Scans flagged for review"
                  sparklineData={sparklineData}
                  sparklineKey="diseased"
                  sparklineColor="#e39a2d"
                />
                <StatCard
                  icon={<Sprout />}
                  label="Tracked Plants"
                  value={plants.length}
                  note="Saved plant profiles"
                />
              </section>

              <section className="dashboard-grid dashboard-overview-grid">
                <div className="panel chart-panel health-chart-panel">
                  <div className="panel-heading analytics-heading">
                    <div>
                      <h3>Plant Health Overview</h3>
                      <p>Daily scan classifications from recorded history</p>
                    </div>
                    <label className="chart-range-control">
                      <span className="visually-hidden">Chart date range</span>
                      <select
                        aria-label="Select chart date range"
                        value={chartRangeDays}
                        onChange={(event) =>
                          setChartRangeDays(Number(event.target.value))
                        }
                      >
                        <option value={7}>Last 7 days</option>
                        <option value={30}>Last 30 days</option>
                        <option value={90}>Last 90 days</option>
                      </select>
                    </label>
                  </div>

                  {healthTrendData.length > 0 ? (
                    <div className="chart-area">
                      <Suspense
                        fallback={
                          <div className="chart-loading" role="status">
                            Loading chart…
                          </div>
                        }
                      >
                        <DashboardCharts
                          variant="trend"
                          data={healthTrendData}
                        />
                      </Suspense>
                    </div>
                  ) : (
                    <div className="empty-chart">
                      <HeartPulse size={30} />
                      <p>
                        {history.length
                          ? `No dated scans in the last ${chartRangeDays} days.`
                          : "Plant health activity will appear here."}
                      </p>
                      <span>
                        {history.length
                          ? "Choose a wider date range to view older activity."
                          : "Complete a scan to start building your history."}
                      </span>
                    </div>
                  )}
                  <p className="quality-separation">
                    Counts reflect AI scan classifications only. They are not
                    verified diagnoses or measures of model accuracy.
                  </p>
                </div>

                <div className="panel latest-scan-panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Latest scan</h3>
                      <p>Most recent recorded prediction</p>
                    </div>
                    <div className="quick-icon">
                      <History size={20} />
                    </div>
                  </div>

                  {latestScan ? (
                    <>
                      <div className="latest-scan-summary">
                        <span
                          className={`latest-scan-icon ${
                            isHealthyClassification(latestScan.disease)
                              ? "healthy"
                              : "diseased"
                          }`}
                        >
                          <Leaf size={21} />
                        </span>
                        <div>
                          <strong>{latestScan.crop || "Plant scan"}</strong>
                          <span>{latestScan.date_time}</span>
                        </div>
                      </div>
                      <p className="latest-scan-condition">
                        {latestScan.disease}
                      </p>
                      <div className="latest-scan-confidence">
                        <span>Model confidence</span>
                        <strong>{latestScan.confidence}</strong>
                      </div>
                      <div
                        className="latest-confidence-track"
                        role="img"
                        aria-label={`Model confidence ${latestScan.confidence}`}
                      >
                        <span style={{ width: `${latestConfidenceWidth}%` }} />
                      </div>
                      <button
                        className="outline-button full-button"
                        onClick={() => changePage("history")}
                      >
                        View scan history <ArrowRight size={16} />
                      </button>
                    </>
                  ) : (
                    <div className="latest-scan-empty">
                      <ImagePlus size={30} />
                      <strong>No scan results yet</strong>
                      <span>Your latest AI result will show here.</span>
                      <button
                        className="outline-button"
                        onClick={() => changePage("detection")}
                      >
                        Start a scan <ArrowRight size={16} />
                      </button>
                    </div>
                  )}
                  <div className="tracked-health-summary">
                    <span>Latest assigned scan by plant</span>
                    <div>
                      <strong>{healthyPlants}</strong> healthy
                      <i aria-hidden="true" />
                      <strong>{diseasedPlants}</strong> showing disease
                    </div>
                    <small>
                      {plantsWithoutScans} tracked{" "}
                      {plantsWithoutScans === 1 ? "plant has" : "plants have"}{" "}
                      no assigned scan.
                    </small>
                  </div>
                </div>
              </section>

              <section className="quick-actions-section">
                <div className="section-title-row">
                  <div>
                    <h2>Quick Actions</h2>
                    <p>Jump into the tools you use most.</p>
                  </div>
                </div>
                <div className="quick-actions-grid">
                  <button
                    className="action-card action-scan"
                    onClick={() => changePage("detection")}
                  >
                    <span className="action-icon"><Camera size={21} /></span>
                    <span><strong>Scan a plant</strong><small>Check a leaf with AI</small></span>
                    <ArrowRight size={17} />
                  </button>
                  <button
                    className="action-card action-outbreak"
                    onClick={() => changePage("outbreak")}
                  >
                    <span className="action-icon"><CloudSun size={21} /></span>
                    <span><strong>Check outbreaks</strong><small>Review disease signals</small></span>
                    <ArrowRight size={17} />
                  </button>
                  <button
                    className="action-card action-treatment"
                    onClick={() => changePage("plants")}
                  >
                    <span className="action-icon"><Stethoscope size={21} /></span>
                    <span><strong>Explore treatment guidance</strong><small>Select a plant and scan</small></span>
                    <ArrowRight size={17} />
                  </button>
                  <button
                    className="action-card action-progress"
                    onClick={() => changePage("plants")}
                  >
                    <span className="action-icon"><Sprout size={21} /></span>
                    <span><strong>Track plant progress</strong><small>Open a plant health record</small></span>
                    <ArrowRight size={17} />
                  </button>
                </div>
              </section>

              <section className="dashboard-insights-section">
                <div className="section-title-row">
                  <div>
                    <h2>AI Insights</h2>
                    <p>Patterns found in recorded scan data.</p>
                  </div>
                </div>
                <div className="dashboard-insights-grid">
                  {dashboardInsights.mostScannedCrop && (
                    <article className="insight-card">
                      <span className="insight-card-icon insight-crop">
                        <Leaf size={19} />
                      </span>
                      <div>
                        <span>Most scanned crop</span>
                        <strong>{dashboardInsights.mostScannedCrop.label}</strong>
                        <small>
                          {dashboardInsights.mostScannedCrop.count} recorded{" "}
                          {dashboardInsights.mostScannedCrop.count === 1
                            ? "scan"
                            : "scans"}
                        </small>
                      </div>
                    </article>
                  )}
                  {dashboardInsights.mostFrequentDisease && (
                    <article className="insight-card">
                      <span className="insight-card-icon insight-disease">
                        <AlertTriangle size={19} />
                      </span>
                      <div>
                        <span>Most frequent disease classification</span>
                        <strong>
                          {dashboardInsights.mostFrequentDisease.label}
                        </strong>
                        <small>
                          {dashboardInsights.mostFrequentDisease.count} recorded{" "}
                          {dashboardInsights.mostFrequentDisease.count === 1
                            ? "classification"
                            : "classifications"}
                        </small>
                      </div>
                    </article>
                  )}
                  {dashboardInsights.datedScanCount > 0 && (
                    <article className="insight-card">
                      <span className="insight-card-icon insight-activity">
                        <Activity size={19} />
                      </span>
                      <div>
                        <span>Recent scan activity</span>
                        <strong>
                          {dashboardInsights.recentScanCount}{" "}
                          {dashboardInsights.recentScanCount === 1
                            ? "scan"
                            : "scans"}
                        </strong>
                        <small>Within the last 7 calendar days</small>
                      </div>
                    </article>
                  )}
                  {dashboardInsights.datedScanCount === 0 &&
                    !dashboardInsights.mostScannedCrop && (
                      <div className="insight-empty">
                        Complete scans to see data-backed crop and disease
                        patterns here.
                      </div>
                    )}
                  <article className="insight-card system-status-card">
                    <span
                      className={`insight-card-icon system-status-icon ${
                        !backendChecked
                          ? "checking"
                          : connected
                            ? "online"
                            : "offline"
                      }`}
                    >
                      <Activity size={19} />
                    </span>
                    <div className="system-status-content">
                      <span>System status</span>
                      <strong>Backend API</strong>
                      <small
                        className={`system-status-label ${
                          !backendChecked
                            ? "checking"
                            : connected
                              ? "online"
                              : "offline"
                        }`}
                      >
                        {!backendChecked
                          ? "Checking connection"
                          : connected
                            ? "Reachable"
                            : "Unavailable"}
                      </small>
                      <small>
                        Last successful scan:{" "}
                        {history[0]?.date_time || "No completed scans"}
                      </small>
                    </div>
                  </article>
                </div>
                <p className="quality-separation">
                  AI classifications are informational and do not confirm a
                  diagnosis. Backend health indicates API reachability only.
                </p>
              </section>

              <section className="panel recent-panel">
                <div className="panel-heading">
                  <div>
                    <h3>Recent Activity</h3>
                    <p>Your latest plant health predictions</p>
                  </div>

                  <button
                    className="text-button"
                    onClick={() => changePage("history")}
                  >
                    View all <ArrowRight size={15} />
                  </button>
                </div>

                <HistoryTable
                  records={filteredHistory.slice(0, 5)}
                  emptyMessage={normalizedSearch || diseaseAlertsOnly ? "No recent scans match these filters." : undefined}
                />
              </section>

              <section className="dashboard-promo">
                <div className="promo-plant-art" aria-hidden="true">
                  <Sprout size={70} strokeWidth={1.2} />
                </div>
                <div>
                  <span className="promo-eyebrow">GROW WITH CONFIDENCE</span>
                  <h2>Smarter plant care starts with better records.</h2>
                  <p>
                    Keep scans, observations, and care activity together in
                    your plant health records.
                  </p>
                </div>
                <button
                  className="promo-button"
                  onClick={() => changePage("plants")}
                >
                  Explore plant care <ArrowRight size={16} />
                </button>
              </section>
            </>
          )}

          {page === "detection" && (
            <>
              <section className="page-heading">
                <div className="eyebrow">
                  <span /> AI-POWERED ANALYSIS
                </div>
                <h1>Plant Disease <span>Detection</span></h1>
                <p>
                  Upload a leaf image to identify possible plant diseases.
                </p>
              </section>

              {plantMessage && (
                <div className="quality-message quality-good" role="status">
                  {plantMessage}
                </div>
              )}

              <section className="detection-layout">
                <div className="panel upload-panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Upload Leaf Image</h3>
                      <p>Select a clear image for analysis</p>
                    </div>
                    <div className="quick-icon">
                      <Upload size={20} />
                    </div>
                  </div>

                  <div style={{ marginBottom: "18px" }}>
                    <label>
                      <strong>Assign scan to a plant (optional)</strong>

                      <select
                        className="plant-input"
                        value={selectedPlant?.id || ""}
                        onChange={(event) => {
                          const plant = plants.find(
                            (item) =>
                              String(item.id) === event.target.value
                          );

                          setSelectedPlant(plant || null);
                          setPlantRecord(null);
                          setRecommendationScanId("");
                          setRecommendationResult(null);
                          setTreatmentScanId("");
                          setPlantMessage("");
                          setExpertToken("");
                          setSeverityScanId("");
                          setSeverityMessage("");
                        }}
                      >
                        <option value="">No plant selected</option>

                        {plants.map((plant) => (
                          <option key={plant.id} value={plant.id}>
                            {plant.plant_name} — {plant.crop} (ID: {plant.id})
                          </option>
                        ))}
                      </select>
                    </label>

                    <p className="quality-separation">
                      Accepted predictions matching the selected crop will
                      automatically appear in its health timeline.
                      Low-confidence predictions will not be assigned.
                    </p>
                  </div>

                  <label
                    className={`upload-zone ${dragActive ? "is-dragging" : ""}`}
                    htmlFor="leaf-image-input"
                    onDragEnter={(event) => {
                      event.preventDefault();
                      setDragActive(true);
                    }}
                    onDragOver={(event) => {
                      event.preventDefault();
                      setDragActive(true);
                    }}
                    onDragLeave={(event) => {
                      event.preventDefault();
                      setDragActive(false);
                    }}
                    onDrop={dropImage}
                  >
                    {preview ? (
                      <img
                        src={preview}
                        alt="Selected plant leaf"
                        className="image-preview"
                      />
                    ) : (
                      <>
                        <div className="upload-icon">
                          <ImagePlus size={31} />
                        </div>
                        <h3>Drop your leaf image here</h3>
                        <p>or click to browse your computer</p>
                        <span>JPG, JPEG or PNG</span>
                      </>
                    )}
                  </label>

                  {selectedFile && (
                    <p className="file-name">
                      <CheckCircle2 size={16} /> {selectedFile.name}
                    </p>
                  )}

                  {selectedFile && (
                    <div className="upload-file-actions">
                      <button
                        className="outline-button quality-retake-button"
                        type="button"
                        onClick={() => fileInputRef.current?.click()}
                      >
                        Retake or replace photo
                      </button>
                      <button
                        className="text-button upload-remove-button"
                        type="button"
                        onClick={removeSelectedImage}
                      >
                        <X size={15} /> Remove image
                      </button>
                    </div>
                  )}

                  {loading && uploadProgress !== null && (
                    <div className="upload-progress" role="status">
                      <div className="upload-progress-copy">
                        <span>Uploading image</span>
                        <strong>{uploadProgress}%</strong>
                      </div>
                      <progress
                        max="100"
                        value={uploadProgress}
                        aria-label="Image upload progress"
                      />
                    </div>
                  )}

                  {qualityChecking && (
                    <div className="quality-message" role="status">
                      Checking photo brightness and focus...
                    </div>
                  )}

                  {quality && quality.warnings.length > 0 && (
                    <div
                      className="quality-message quality-warning"
                      role="alert"
                    >
                      <strong>Retake recommended</strong>

                      {quality.warnings.map((warning) => (
                        <p key={warning}>{warning}</p>
                      ))}

                      <p className="quality-separation">
                        Photo quality checks are separate from the model
                        confidence score.
                      </p>
                    </div>
                  )}

                  {quality && quality.warnings.length === 0 && (
                    <div
                      className="quality-message quality-good"
                      role="status"
                    >
                      Photo brightness and focus look suitable. This quality
                      check is separate from model confidence.
                    </div>
                  )}

                  {qualityError && (
                    <div
                      className="quality-message quality-warning"
                      role="alert"
                    >
                      {qualityError}
                    </div>
                  )}

                  <button
                    className="primary-button full-button"
                    disabled={
                      !selectedFile ||
                      loading ||
                      qualityChecking ||
                      Boolean(qualityError) ||
                      Boolean(quality?.warnings.length)
                    }
                    onClick={predictDisease}
                  >
                    {loading ? (
                      <>
                        <LoaderCircle className="spin" size={19} />
                        {uploadProgress !== null && uploadProgress < 100
                          ? `Uploading image ${uploadProgress}%...`
                          : "Analyzing Image..."}
                      </>
                    ) : (
                      <>
                        <ScanSearch size={19} />
                        Analyze Leaf Image
                      </>
                    )}
                  </button>

                  <p className="upload-note">
                    <ShieldCheck size={15} />
                    Your image is processed by the CropCare AI model.
                  </p>
                </div>

                <div className="panel result-panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Analysis Results</h3>
                      <p>AI prediction information</p>
                    </div>
                    <div className="result-symbol">
                      <Activity size={21} />
                    </div>
                  </div>

                  {result ? (
                    <div className="result-content">
                      {result.low_confidence ? (
                        <>
                          <div className="result-status diseased">
                            <AlertTriangle size={21} />
                            Uncertain Prediction
                          </div>
                          <h2>Unable to identify reliably</h2>
                          <p>
                            This image may contain an unsupported crop or
                            disease. Please upload a clear image of a
                            supported crop.
                          </p>
                        </>
                      ) : (
                        <>
                          <div
                            className={
                              result.is_healthy
                                ? "result-status healthy"
                                : "result-status diseased"
                            }
                          >
                            {result.is_healthy ? (
                              <CheckCircle2 size={21} />
                            ) : (
                              <AlertTriangle size={21} />
                            )}
                            {result.is_healthy
                              ? "Healthy Classification"
                              : "Disease Classification"}
                          </div>

                          <span className="result-label">
                            IDENTIFIED CROP
                          </span>
                          <h2>{result.crop}</h2>

                          <span className="result-label">
                            PREDICTED CONDITION
                          </span>
                          <h3>{result.disease}</h3>
                        </>
                      )}

                      <div className="confidence-box">
                        <div>
                          <span>Model confidence</span>
                          <strong>
                            {Number(result.confidence).toFixed(2)}%
                          </strong>
                        </div>

                        <div className="confidence-track">
                          <span
                            style={{
                              width: `${Math.min(
                                100,
                                Math.max(0, Number(result.confidence))
                              )}%`
                            }}
                          />
                        </div>
                      </div>

                      {explainability && (
                        <section className="gradcam-box">
                          <h4>Grad-CAM model evidence (not segmentation)</h4>

                          <div className="gradcam-prediction">
                            <span className="result-label">
                              EXPLAINED PREDICTION
                            </span>
                            <strong>{explainability.predictedClass}</strong>
                            <span>
                              Model confidence: {explainability.confidence}
                            </span>
                          </div>

                          <p className="gradcam-note">
                            {explainability.description}
                          </p>

                          <div
                            className={`gradcam-images ${
                              explainability.overlayUrl
                                ? ""
                                : "gradcam-images-single"
                            }`}
                            role="group"
                            aria-label={`Image comparison for ${explainability.predictedClass}`}
                          >
                            <figure>
                              <figcaption>Original uploaded image</figcaption>
                              <img
                                src={explainability.originalImageUrl}
                                alt="Original plant leaf used for this prediction"
                              />
                            </figure>

                            {explainability.overlayUrl ? (
                              <figure>
                                <figcaption>Grad-CAM evidence overlay</figcaption>
                                <img
                                  src={explainability.overlayUrl}
                                  alt={`Grad-CAM overlay showing relative model evidence for ${explainability.predictedClass}, not a disease boundary`}
                                />
                              </figure>
                            ) : (
                              <p
                                className="gradcam-unavailable"
                                role="status"
                              >
                                {explainability.unavailableMessage}
                              </p>
                            )}
                          </div>
                        </section>
                      )}

                      {result.low_confidence && (
                        <p className="warning-note">
                          <AlertTriangle size={16} />
                          Low confidence prediction. Consider taking another
                          clear image.
                        </p>
                      )}

                      {!result.low_confidence && result.information && (
                        <div className="information-box">
                          <h4>Plant Health Information</h4>

                          {typeof result.information === "string" ? (
                            <p>{result.information}</p>
                          ) : (
                            <>
                              {result.information.description && (
                                <p>
                                  <strong>Description:</strong>{" "}
                                  {result.information.description}
                                </p>
                              )}

                              {result.information.symptoms && (
                                <p>
                                  <strong>Symptoms:</strong>{" "}
                                  {result.information.symptoms}
                                </p>
                              )}

                              {result.information.care && (
                                <p>
                                  <strong>Care:</strong>{" "}
                                  {result.information.care}
                                </p>
                              )}

                              {result.information.prevention && (
                                <p>
                                  <strong>Prevention:</strong>{" "}
                                  {result.information.prevention}
                                </p>
                              )}
                            </>
                          )}
                        </div>
                      )}

                      <button
                        type="button"
                        className="report-download-btn"
                        onClick={downloadScanReport}
                      >
                        <Download size={17} />
                        Download scan report (PDF)
                      </button>

                      <p className="disclaimer">
                        This AI result is an educational aid, not a
                        professional agricultural diagnosis.
                      </p>
                    </div>
                  ) : (
                    <div className="empty-result">
                      <div className="empty-result-icon">
                        <ScanSearch size={35} />
                      </div>

                      <h3>Waiting for an image</h3>
                      <p>
                        Upload a plant leaf image and click Analyze to see
                        the prediction here.
                      </p>

                      <div className="result-steps">
                        <span><b>01</b> Upload leaf image</span>
                        <span><b>02</b> AI model analysis</span>
                        <span><b>03</b> View prediction</span>
                      </div>
                    </div>
                  )}
                </div>
              </section>
            </>
          )}

          {page === "history" && (
            <>
              <section className="page-heading history-heading">
                <div>
                  <div className="eyebrow">
                    <span /> YOUR ACTIVITY
                  </div>
                  <h1>Scan <span>History</span></h1>
                  <p>Review your previously analyzed plant images.</p>
                  {diseaseAlertsOnly && (
                    <p className="history-filter-note" role="status">
                      Showing disease-classified scans.
                      <button
                        type="button"
                        onClick={() => setDiseaseAlertsOnly(false)}
                      >
                        Show all scans
                      </button>
                    </p>
                  )}
                </div>

                <div className="history-actions">
                  <button
                    className="outline-button"
                    onClick={exportHistory}
                  >
                    <Download size={17} /> Export CSV
                  </button>

                  <button
                    className="danger-button"
                    onClick={clearHistory}
                  >
                    <Trash2 size={17} /> Clear History
                  </button>
                </div>
              </section>

              <section className="panel history-full-panel">
                {historyError && (
                  <DataLoadNotice
                    message={historyError}
                    onRetry={loadHistory}
                  />
                )}
                <div className="panel-heading">
                  <div>
                    <h3>
                      {diseaseAlertsOnly
                        ? "Disease-classified scans"
                        : normalizedSearch
                          ? "Search results"
                          : "All Predictions"}
                    </h3>
                    <p>
                      {diseaseAlertsOnly
                        ? `${filteredHistory.length} disease-classified ${
                          filteredHistory.length === 1 ? "scan" : "scans"
                        }`
                        : normalizedSearch
                          ? `${filteredHistory.length} matching scans`
                          : `${history.length} recorded scans`}
                    </p>
                  </div>
                  <div className="history-count">
                    <History size={18} /> {filteredHistory.length}
                  </div>
                </div>

                {historyLoading && history.length === 0 ? (
                  <DataLoadingNotice message="Loading scan history…" />
                ) : !historyError || history.length > 0 ? (
                  <HistoryTable
                    records={filteredHistory}
                    emptyMessage={
                      normalizedSearch || diseaseAlertsOnly
                        ? "No scans match these filters."
                        : undefined
                    }
                  />
                ) : null}
              </section>
            </>
          )}

          {page === "comparison" && (
            <PlantHealthComparison
              history={history}
              currentResult={result}
              preview={preview}
            />
          )}

          {page === "calendar" && <CropCareCalendar />}
          {page === "notifications" && (
            <NotificationCenter
              onUnreadCountChange={setNotificationUnreadCount}
            />
          )}
          {page === "assistant" && (
            <AgricultureAssistant
              key={assistantPrompt}
              history={history}
              initialQuestion={assistantPrompt}
            />
          )}
          {page === "analytics" && (
            <DiseaseAnalytics history={history} />
          )}
          {page === "settings" && <UserSettings />}

          {page === "outbreak" && <OutbreakIntelligence />}

          {page === "plants" && (
            <>
              <section className="page-heading">
                <div className="eyebrow">
                  <span /> PLANT HEALTH MONITORING
                </div>
                <h1>Plant <span>Tracking</span></h1>
                <p>
                  Create plant profiles and monitor their health across
                  multiple scans.
                </p>
              </section>

              {plantMessage && (
                <div className="quality-message quality-good" role="status">
                  {plantMessage}
                </div>
              )}

              <section className="dashboard-grid">
                <div className="panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Create Plant Profile</h3>
                      <p>Register a plant to start tracking its health.</p>
                    </div>
                    <div className="quick-icon">
                      <Plus size={20} />
                    </div>
                  </div>

                  <form
                    onSubmit={createPlantProfile}
                    style={{ display: "grid", gap: "14px" }}
                  >
                    <label>
                      <strong>Plant name</strong>
                      <input
                        ref={plantNameInputRef}
                        className="plant-input"
                        value={plantName}
                        onChange={(event) =>
                          setPlantName(event.target.value)
                        }
                        placeholder="Example: Plant 02"
                        required
                      />
                    </label>

                    <label>
                      <strong>Crop type</strong>
                      <input
                        className="plant-input"
                        value={plantCrop}
                        onChange={(event) =>
                          setPlantCrop(event.target.value)
                        }
                        placeholder="Example: Ladies finger"
                        required
                      />
                    </label>

                    <button
                      className="primary-button"
                      type="submit"
                      disabled={plantLoading}
                    >
                      {plantLoading ? (
                        "Creating..."
                      ) : (
                        <>
                          <Plus size={18} /> Create Plant
                        </>
                      )}
                    </button>
                  </form>
                </div>

                <div className="panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Your Plant Profiles</h3>
                      <p>{plants.length} registered plants</p>
                    </div>
                    <div className="quick-icon">
                      <Sprout size={20} />
                    </div>
                  </div>

                  {plantsError && (
                    <DataLoadNotice
                      message={plantsError}
                      onRetry={loadPlants}
                    />
                  )}
                  {plantsDataLoading && plants.length === 0 ? (
                    <DataLoadingNotice message="Loading plant profiles…" />
                  ) : plants.length === 0 && !plantsError ? (
                    <div className="empty-history">
                      <Leaf size={30} />
                      <h3>No plant profiles yet</h3>
                      <p>
                        Create your first plant profile to begin tracking.
                      </p>
                    </div>
                  ) : plants.length > 0 ? (
                    <div style={{ display: "grid", gap: "10px" }}>
                      {plants.map((plant) => (
                        <div
                          key={plant.id}
                          style={{
                            display: "flex",
                            alignItems: "stretch",
                            gap: "8px"
                          }}
                        >
                          <button
                            type="button"
                            className="outline-button"
                            style={{
                              justifyContent: "space-between",
                              width: "100%",
                              flex: 1,
                              border:
                                selectedPlant?.id === plant.id
                                  ? "2px solid #39875d"
                                  : undefined
                            }}
                            onClick={() => openPlantTimeline(plant)}
                          >
                            <span>
                              <Leaf size={17} />
                              {plant.plant_name} — {plant.crop}
                              <small style={{ marginLeft: "8px" }}>
                                (ID: {plant.id})
                              </small>
                            </span>
                            <ArrowRight size={17} />
                          </button>

                          <button
                            type="button"
                            className="outline-button"
                            title={`Delete ${plant.plant_name}`}
                            aria-label={`Delete ${plant.plant_name}, plant ID ${plant.id}`}
                            disabled={plantLoading}
                            onClick={() => deletePlantProfile(plant)}
                            style={{
                              color: "#c0392b",
                              borderColor: "#e5b8b5",
                              padding: "10px 14px",
                              flexShrink: 0
                            }}
                          >
                            <Trash2 size={17} />
                            Delete
                          </button>
                        </div>
                      ))}
                    </div>
                  ) : null}
                </div>
              </section>

              {selectedPlant && (
                <section
                  className="panel"
                  style={{ marginTop: "22px" }}
                >
                  <div className="panel-heading">
                    <div>
                      <h3>
                        {selectedPlant.plant_name} — Digital Health Record
                      </h3>
                      <p>
                        {selectedPlant.crop} · Plant ID {selectedPlant.id}
                      </p>
                    </div>

                    <div className="quick-icon">
                      <CalendarDays size={20} />
                    </div>
                  </div>

                  <p className="quality-separation">
                    This record keeps scans, evidence-based recommendation
                    history, and actions you actually performed separate. AI
                    predictions are not confirmed diagnoses.
                  </p>

                  <div
                    className="stats-grid"
                    style={{ marginTop: "14px" }}
                  >
                    <div className="stat-card">
                      <h4>Severity assessments</h4>
                      <p>
                        {plantRecord?.severity_assessments?.length || 0} recorded
                      </p>
                    </div>
                    <div className="stat-card">
                      <h4>Environmental observations</h4>
                      <p>
                        {plantRecord?.environmental_observations?.length || 0} recorded
                      </p>
                    </div>
                    <div className="stat-card">
                      <h4>Environmental risk assessments</h4>
                      <p>
                        {plantRecord?.environmental_risk_assessments?.length || 0} recorded
                      </p>
                    </div>
                    <div className="stat-card">
                      <h4>Recommendations</h4>
                      <p>
                        {plantRecord?.recommendations?.length || 0} recorded
                      </p>
                    </div>
                  </div>

                  <EnvironmentalRiskPanel
                    plantRecord={plantRecord}
                    latitude={environmentLatitude}
                    onLatitudeChange={setEnvironmentLatitude}
                    longitude={environmentLongitude}
                    onLongitudeChange={setEnvironmentLongitude}
                    scanId={environmentScanId}
                    onScanIdChange={setEnvironmentScanId}
                    consent={environmentConsent}
                    onConsentChange={setEnvironmentConsent}
                    saving={environmentSaving}
                    message={environmentMessage}
                    onSubmit={addEnvironmentalAssessment}
                  />

                  <TreatmentRecommendations
                    plantRecord={plantRecord}
                    scanId={recommendationScanId}
                    onScanIdChange={setRecommendationScanId}
                    onRequest={requestTreatmentRecommendations}
                    loading={recommendationLoading}
                    result={recommendationResult}
                  />

                  <section className="severity-record-panel">
                    <div>
                      <h3>Manual disease severity assessments</h3>
                      <p className="quality-separation">
                        Assessments are recorded by an authorized expert and
                        remain separate from the AI disease classification.
                        No affected-area percentage or automatic threshold is
                        inferred.
                      </p>
                    </div>

                    <p className="severity-ai-unavailable" role="status">
                      AI severity estimation not yet available.
                    </p>

                    {plantRecord?.severity_assessments?.length ? (
                      <div className="severity-assessment-list">
                        {plantRecord.severity_assessments.map((assessment) => (
                          <article
                            className="severity-assessment-card"
                            key={assessment.id}
                          >
                            <div className="severity-assessment-heading">
                              <strong>
                                {severityLabel(assessment.severity)}
                              </strong>
                              <span>
                                {severitySourceLabel(assessment.source)}
                              </span>
                            </div>
                            <p>
                              Scan #{assessment.scan_id} · Assessor:{" "}
                              {assessment.assessor || "Unknown"}
                            </p>
                            <p>
                              Method: {assessment.method} ·{" "}
                              {validationStatusLabel(
                                assessment.validation_status
                              )}
                            </p>
                            <time dateTime={assessment.assessed_at_utc}>
                              {assessment.assessed_at_utc}
                            </time>
                          </article>
                        ))}
                      </div>
                    ) : (
                      <p className="severity-empty">
                        No severity assessments are recorded for this plant.
                      </p>
                    )}

                    <form
                      className="severity-assessment-form"
                      onSubmit={addManualSeverityAssessment}
                    >
                      <label>
                        <strong>Scan to assess</strong>
                        <select
                          className="plant-input"
                          value={severityScanId}
                          onChange={(event) =>
                            setSeverityScanId(event.target.value)
                          }
                          required
                        >
                          <option value="">Select a scan</option>
                          {(plantRecord?.scans || []).map((scan) => (
                            <option key={scan.id} value={scan.id}>
                              Scan #{scan.id} — {scan.disease} ({scan.date_time})
                            </option>
                          ))}
                        </select>
                      </label>
                      <label>
                        <strong>Expert assessment</strong>
                        <select
                          className="plant-input"
                          value={severityValue}
                          onChange={(event) =>
                            setSeverityValue(event.target.value)
                          }
                        >
                          {severityOptions.map((option) => (
                            <option key={option.value} value={option.value}>
                              {option.label}
                            </option>
                          ))}
                        </select>
                      </label>
                      <label>
                        <strong>Expert access token</strong>
                        <input
                          className="plant-input"
                          type="password"
                          autoComplete="off"
                          value={expertToken}
                          onChange={(event) =>
                            setExpertToken(event.target.value)
                          }
                          required
                        />
                      </label>
                      <button
                        className="primary-button"
                        type="submit"
                        disabled={severitySaving}
                      >
                        {severitySaving ? "Saving..." : "Record assessment"}
                      </button>
                    </form>

                    <p className="severity-form-note">
                      The server verifies the token and supplies the assessor
                      identity. The token is cleared after submission.
                    </p>
                    {severityMessage && (
                      <p className="severity-message" role="status">
                        {severityMessage}
                      </p>
                    )}
                  </section>

                  <div className="dashboard-grid" style={{ marginTop: "18px" }}>
                    <div className="stat-card">
                      <h3>Record a treatment</h3>
                      <p className="quality-separation">
                        Manually log an action already taken. This form does
                        not recommend or prescribe treatment.
                      </p>
                      <form
                        onSubmit={addTreatmentRecord}
                        style={{ display: "grid", gap: "12px", marginTop: "12px" }}
                      >
                        <label>
                          <strong>Treatment or action</strong>
                          <input
                            className="plant-input"
                            value={treatmentName}
                            onChange={(event) =>
                              setTreatmentName(event.target.value)
                            }
                            maxLength={200}
                            required
                          />
                        </label>
                        <label>
                          <strong>Details</strong>
                          <textarea
                            className="plant-input"
                            value={treatmentDetails}
                            onChange={(event) =>
                              setTreatmentDetails(event.target.value)
                            }
                            rows={3}
                            maxLength={4000}
                            required
                          />
                        </label>
                        <label>
                          <strong>Related scan (optional)</strong>
                          <select
                            className="plant-input"
                            value={treatmentScanId}
                            onChange={(event) =>
                              setTreatmentScanId(event.target.value)
                            }
                          >
                            <option value="">No linked scan</option>
                            {(plantRecord?.scans || [])
                              .filter(
                                (scan) =>
                                  normalizeCrop(scan.crop) ===
                                  normalizeCrop(selectedPlant.crop)
                              )
                              .map((scan) => (
                                <option key={scan.id} value={scan.id}>
                                  Scan #{scan.id} — {scan.disease}
                                </option>
                              ))}
                          </select>
                        </label>
                        <button
                          className="primary-button"
                          type="submit"
                          disabled={plantLoading}
                        >
                          {plantLoading ? "Saving..." : "Save record"}
                        </button>
                      </form>
                    </div>

                    <div className="stat-card">
                      <h3>Treatment history</h3>
                      {plantRecord?.treatments?.length ? (
                        <div style={{ display: "grid", gap: "12px", marginTop: "12px" }}>
                          {plantRecord.treatments.map((treatment) => (
                            <article
                              key={treatment.id}
                              style={{
                                borderBottom: "1px solid #e3ebe3",
                                paddingBottom: "10px"
                              }}
                            >
                              <strong>{treatment.treatment_name}</strong>
                              <p style={{ marginTop: "5px" }}>
                                {treatment.details}
                              </p>
                              {treatment.outcome && (
                                <p style={{ marginTop: "5px" }}>
                                  Outcome: {treatment.outcome}
                                </p>
                              )}
                              {treatment.scan_id && (
                                <p style={{ marginTop: "5px" }}>
                                  Related scan: #{treatment.scan_id}
                                </p>
                              )}
                              <small>{treatment.applied_at_utc}</small>
                            </article>
                          ))}
                        </div>
                      ) : (
                        <p style={{ marginTop: "10px" }}>
                          No treatment records have been entered for this plant.
                        </p>
                      )}
                    </div>
                  </div>

                  <div
                    style={{
                      display: "flex",
                      gap: "10px",
                      flexWrap: "wrap",
                      alignItems: "center",
                      marginBottom: "20px"
                    }}
                  >
                    <select
                      className="plant-input"
                      style={{ flex: "1 1 220px" }}
                      value={assignScanId}
                      onChange={(event) =>
                        setAssignScanId(event.target.value)
                      }
                    >
                      <option value="">
                        Select an existing scan to assign
                      </option>

                      {history
                        .filter(
                          (scan) =>
                            normalizeCrop(scan.crop) ===
                            normalizeCrop(selectedPlant.crop)
                        )
                        .map((scan) => (
                          <option key={scan.id} value={scan.id}>
                            Scan #{scan.id} — {scan.disease} (
                            {scan.date_time})
                          </option>
                        ))}
                    </select>

                    <button
                      className="primary-button"
                      type="button"
                      onClick={assignScan}
                      disabled={plantLoading || !assignScanId}
                    >
                      Assign Scan
                    </button>
                  </div>

                  <PlantHealthProgress
                    plantId={selectedPlant.id}
                    api={API}
                    refreshToken={plantProgressRefreshToken}
                  />
                </section>
              )}
            </>
          )}
          </Suspense>

          <footer className="footer">
            <span>© 2026 CropCare AI</span>
            <span>
              Built for smarter and healthier agriculture <Leaf size={14} />
            </span>
          </footer>
        </div>
      </main>
    </div>
  );
}

function StatCard({
  icon,
  label,
  value,
  note,
  sparklineData,
  sparklineKey,
  sparklineColor
}) {
  return (
    <div className="stat-card">
      <div className="stat-top">
        <div className="stat-icon">{icon}</div>
        <span className="stat-indicator"><span /></span>
      </div>
      <h2>{value}</h2>
      <h4>{label}</h4>
      <p>{note}</p>
      {sparklineData?.length > 1 && sparklineKey && (
        <div className="stat-trend">
          <div className="stat-sparkline" aria-hidden="true">
            <Suspense fallback={null}>
              <DashboardCharts
                variant="sparkline"
                data={sparklineData}
                dataKey={sparklineKey}
                color={sparklineColor}
              />
            </Suspense>
          </div>
          <span>Recent {sparklineData.length} scan days</span>
        </div>
      )}
    </div>
  );
}

function DataLoadNotice({ message, onRetry }) {
  return (
    <div className="data-load-notice" role="alert">
      <AlertTriangle size={18} aria-hidden="true" />
      <span>{message}</span>
      <button
        className="outline-button"
        type="button"
        onClick={onRetry}
      >
        Retry
      </button>
    </div>
  );
}

function DataLoadingNotice({ message }) {
  return (
    <div className="data-load-loading" role="status">
      <LoaderCircle size={18} className="spin" aria-hidden="true" />
      <span>{message}</span>
    </div>
  );
}

function HistoryTable({ records, emptyMessage }) {
  if (!records.length) {
    return (
      <div className="empty-history">
        <History size={30} />
        <h3>{emptyMessage ? "No matching scans" : "No scans yet"}</h3>
        <p>
          {emptyMessage || "Your plant disease detection history will appear here."}
        </p>
      </div>
    );
  }

  return (
    <div className="table-wrapper">
      <table>
        <thead>
          <tr>
            <th>Date & Time</th>
            <th>Crop</th>
            <th>Prediction</th>
            <th>Confidence</th>
          </tr>
        </thead>

        <tbody>
          {records.map((item, index) => {
            const condition = String(item.disease).toLowerCase();
            const healthy =
              condition.includes("healthy") ||
              condition.includes("healty");

            return (
              <tr key={item.id || index}>
                <td>{item.date_time}</td>
                <td className="crop-cell">
                  <span><Leaf size={15} /></span>
                  {item.crop}
                </td>
                <td>
                  <span
                    className={
                      healthy
                        ? "table-badge healthy-badge"
                        : "table-badge disease-badge"
                    }
                  >
                    {item.disease}
                  </span>
                </td>
                <td className="confidence-cell">
                  {item.confidence}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default App;