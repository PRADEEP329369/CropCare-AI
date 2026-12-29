import { useEffect, useRef, useState } from "react";
import axios from "axios";
import {
  LayoutDashboard,
  ScanSearch,
  History,
  Leaf,
  Sprout,
  Upload,
  Activity,
  ShieldCheck,
  AlertTriangle,
  Trash2,
  Download,
  Menu,
  X,
  CheckCircle2,
  LoaderCircle,
  ImagePlus,
  ArrowRight,
} from "lucide-react";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";
import "./index.css";

const API = "http://127.0.0.1:8000";
const MIN_AVERAGE_BRIGHTNESS = 55;
const MIN_LAPLACIAN_VARIANCE = 70;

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

        const context = canvas.getContext("2d", { willReadFrequently: true });
        if (!context) {
          throw new Error("Canvas is unavailable.");
        }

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

        const laplacianMean = sampleCount ? laplacianTotal / sampleCount : 0;
        const blurScore = sampleCount
          ? laplacianSquaredTotal / sampleCount - laplacianMean ** 2
          : 0;
        const warnings = [];

        if (averageBrightness < MIN_AVERAGE_BRIGHTNESS) {
          warnings.push(
            "This photo is too dark to inspect clearly. Move the plant into brighter, even light, avoid strong shadows, then retake or replace the photo."
          );
        }
        if (blurScore < MIN_LAPLACIAN_VARIANCE) {
          warnings.push(
            "This photo looks blurry. Hold your phone steady, tap the leaf to focus, and retake or replace the photo."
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
  const [connected, setConnected] = useState(false);
  const [stats, setStats] = useState({});
  const [history, setHistory] = useState([]);
  const [selectedFile, setSelectedFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [quality, setQuality] = useState(null);
  const [qualityChecking, setQualityChecking] = useState(false);
  const [qualityError, setQualityError] = useState("");
  const fileInputRef = useRef(null);
  const qualityCheckId = useRef(0);

  const checkBackend = async () => {
    try {
      await axios.get(`${API}/api/health`);
      return true;
    } catch {
      return false;
    }
  };

  const loadDashboard = async () => {
    try {
      const response = await axios.get(`${API}/api/dashboard`);
      setStats(response.data);
    } catch (err) {
      console.error("Dashboard error:", err);
    }
  };

  const loadHistory = async () => {
    try {
      const response = await axios.get(`${API}/api/history`);
      const records = Array.isArray(response.data)
        ? response.data
        : response.data.records || [];
      setHistory(records);
    } catch (err) {
      console.error("History error:", err);
    }
  };

  useEffect(() => {
    Promise.resolve().then(() => {
      checkBackend().then(setConnected);
      loadDashboard();
      loadHistory();
    });
  }, []);

  useEffect(() => {
    return () => {
      if (preview) URL.revokeObjectURL(preview);
    };
  }, [preview]);

  const chooseImage = async (event) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    if (!file.type.startsWith("image/")) {
      setError("Please select a valid image file.");
      return;
    }

    setSelectedFile(file);
    setPreview(URL.createObjectURL(file));
    setResult(null);
    setError("");
    setQuality(null);
    setQualityError("");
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
          "The photo quality could not be checked. Please choose or retake another image."
        );
      }
    } finally {
      if (qualityCheckId.current === checkId) {
        setQualityChecking(false);
      }
    }
  };

  const predictDisease = async () => {
    if (!selectedFile) {
      setError("Please upload a leaf image first.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);

    try {
      const formData = new FormData();
      formData.append("file", selectedFile);

      const response = await axios.post(
        `${API}/api/predict`,
        formData
      );

      setResult(response.data);
      await loadDashboard();
      await loadHistory();
    } catch (err) {
      setError(
        err.response?.data?.detail ||
          "Prediction failed. Please check whether the Python backend is running."
      );
    } finally {
      setLoading(false);
    }
  };

  const clearHistory = async () => {
    if (!window.confirm("Are you sure you want to clear all scan history?")) {
      return;
    }

    try {
      await axios.delete(`${API}/api/history`);
      setHistory([]);
      await loadDashboard();
    } catch {
      setError("Unable to clear history.");
    }
  };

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
        item.confidence,
      ]),
    ];

    const csv = rows
      .map((row) =>
        row.map((value) => `"${String(value ?? "").replace(/"/g, '""')}"`).join(",")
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

  const changePage = (nextPage) => {
    setPage(nextPage);
    setMobileMenu(false);
    setError("");
  };

  const getValue = (...keys) => {
    for (const key of keys) {
      if (stats[key] !== undefined && stats[key] !== null) {
        return stats[key];
      }
    }
    return 0;
  };

  const total = getValue("total_predictions", "total_scans", "total");
  const healthy = getValue("healthy_predictions", "healthy_count", "healthy");
  const diseased = getValue("disease_predictions", "diseased_count", "diseased");

  const chartData = [...history]
    .slice(0, 7)
    .reverse()
    .map((item, index) => ({
      scan: `Scan ${index + 1}`,
      confidence: Number(String(item.confidence).replace("%", "")) || 0,
    }));

  return (
    <div className="app-shell">
      {mobileMenu && (
        <div className="mobile-overlay" onClick={() => setMobileMenu(false)} />
      )}

      <aside className={`sidebar ${mobileMenu ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-icon"><Sprout size={25} /></div>
          <div>
            <h2>CropCare<span> AI</span></h2>
            <p>SMART AGRICULTURE</p>
          </div>
          <button className="mobile-close" onClick={() => setMobileMenu(false)}>
            <X size={20} />
          </button>
        </div>

        <div className="nav-label">WORKSPACE</div>
        <nav className="navigation">
          <button className={page === "overview" ? "nav-item active" : "nav-item"} onClick={() => changePage("overview")}>
            <LayoutDashboard size={19} /> Overview
          </button>
          <button className={page === "detection" ? "nav-item active" : "nav-item"} onClick={() => changePage("detection")}>
            <ScanSearch size={19} /> AI Detection
          </button>
          <button className={page === "history" ? "nav-item active" : "nav-item"} onClick={() => changePage("history")}>
            <History size={19} /> Scan History
          </button>
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-tip">
            <div className="tip-icon"><Leaf size={19} /></div>
            <h4>Grow healthier</h4>
            <p>Early detection helps protect crops and improve plant health.</p>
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
          <button className="menu-button" onClick={() => setMobileMenu(true)}>
            <Menu size={22} />
          </button>
          <div className="breadcrumb">
            Workspace <span>/</span> {page === "overview" ? "Overview" : page === "detection" ? "AI Detection" : "Scan History"}
          </div>
          <div className={`connection ${connected ? "online" : "offline"}`}>
            <span className="status-dot" />
            {connected ? "AI System Online" : "Backend Offline"}
          </div>
        </header>

        <div className="content">
          {error && (
            <div className="error-message">
              <AlertTriangle size={18} /> {error}
              <button onClick={() => setError("")}><X size={16} /></button>
            </div>
          )}

          {page === "overview" && (
            <>
              <section className="welcome-section">
                <div>
                  <div className="eyebrow"><span /> PLANT HEALTH INTELLIGENCE</div>
                  <h1>Good day, <span>Grower.</span></h1>
                  <p>Monitor crop health and detect plant diseases using artificial intelligence.</p>
                </div>
                <button className="primary-button" onClick={() => changePage("detection")}>
                  <ScanSearch size={18} /> Start Detection <ArrowRight size={17} />
                </button>
              </section>

              <section className="stats-grid">
                <StatCard icon={<Activity />} label="Total Scans" value={total} note="All recorded predictions" />
                <StatCard icon={<ShieldCheck />} label="Healthy Results" value={healthy} note="Plants classified as healthy" />
                <StatCard icon={<AlertTriangle />} label="Disease Detected" value={diseased} note="Disease classifications" />
                <StatCard icon={<Leaf />} label="Crop Categories" value="7" note="Supported crop groups" />
              </section>

              <section className="dashboard-grid">
                <div className="panel chart-panel">
                  <div className="panel-heading">
                    <div>
                      <h3>Prediction Activity</h3>
                      <p>Confidence scores from recent scans</p>
                    </div>
                    <span className="panel-tag">RECENT</span>
                  </div>
                  {chartData.length > 0 ? (
                    <div className="chart-area">
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={chartData}>
                          <defs>
                            <linearGradient id="confidenceFill" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="0%" stopColor="#3d9567" stopOpacity={0.25} />
                              <stop offset="95%" stopColor="#3d9567" stopOpacity={0} />
                            </linearGradient>
                          </defs>
                          <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#e9eee9" />
                          <XAxis dataKey="scan" tickLine={false} axisLine={false} />
                          <YAxis domain={[0, 100]} tickLine={false} axisLine={false} />
                          <Tooltip />
                          <Area type="monotone" dataKey="confidence" stroke="#39875d" strokeWidth={3} fill="url(#confidenceFill)" />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>
                  ) : (
                    <div className="empty-chart">
                      <Activity size={30} />
                      <p>Your prediction chart will appear here.</p>
                      <span>Upload your first leaf image to begin.</span>
                    </div>
                  )}
                </div>

                <div className="panel quick-panel">
                  <div className="panel-heading">
                    <div><h3>Quick Detection</h3><p>Start a new plant scan</p></div>
                    <div className="quick-icon"><ImagePlus size={21} /></div>
                  </div>
                  <div className="quick-illustration"><Sprout size={65} strokeWidth={1.2} /></div>
                  <h4>Check your crop health</h4>
                  <p>Upload a clear photo of a plant leaf and let the AI model analyze it.</p>
                  <button className="outline-button" onClick={() => changePage("detection")}>
                    Open AI Detection <ArrowRight size={17} />
                  </button>
                </div>
              </section>

              <section className="panel recent-panel">
                <div className="panel-heading">
                  <div><h3>Recent Scans</h3><p>Your latest plant health predictions</p></div>
                  <button className="text-button" onClick={() => changePage("history")}>
                    View all <ArrowRight size={15} />
                  </button>
                </div>
                <HistoryTable records={history.slice(0, 5)} />
              </section>
            </>
          )}

          {page === "detection" && (
            <>
              <section className="page-heading">
                <div className="eyebrow"><span /> AI-POWERED ANALYSIS</div>
                <h1>Plant Disease <span>Detection</span></h1>
                <p>Upload a leaf image to identify possible plant diseases.</p>
              </section>

              <section className="detection-layout">
                <div className="panel upload-panel">
                  <div className="panel-heading">
                    <div><h3>Upload Leaf Image</h3><p>Select a clear image for analysis</p></div>
                    <div className="quick-icon"><Upload size={20} /></div>
                  </div>

                  <label className="upload-zone" htmlFor="leaf-image-input">
                    {preview ? (
                      <img src={preview} alt="Selected plant leaf" className="image-preview" />
                    ) : (
                      <>
                        <div className="upload-icon"><ImagePlus size={31} /></div>
                        <h3>Drop your leaf image here</h3>
                        <p>or click to browse your computer</p>
                        <span>JPG, JPEG or PNG</span>
                      </>
                    )}
                  </label>
                  <input
                    id="leaf-image-input"
                    ref={fileInputRef}
                    type="file"
                    accept="image/png,image/jpeg,image/jpg"
                    onChange={chooseImage}
                    hidden
                  />

                  {selectedFile && <p className="file-name"><CheckCircle2 size={16} /> {selectedFile.name}</p>}

                  {qualityChecking && (
                    <div className="quality-message" role="status">
                      Checking photo brightness and focus...
                    </div>
                  )}
                  {quality && quality.warnings.length > 0 && (
                    <div className="quality-message quality-warning" role="alert">
                      <strong>Retake recommended</strong>
                      {quality.warnings.map((warning) => <p key={warning}>{warning}</p>)}
                      <p className="quality-separation">
                        Photo quality checks are separate from the model confidence score.
                      </p>
                    </div>
                  )}
                  {quality && quality.warnings.length === 0 && (
                    <div className="quality-message quality-good" role="status">
                      Photo brightness and focus look suitable. This quality check is separate from model confidence.
                    </div>
                  )}
                  {qualityError && (
                    <div className="quality-message quality-warning" role="alert">
                      {qualityError}
                    </div>
                  )}
                  {selectedFile && (
                    <button
                      className="outline-button quality-retake-button"
                      type="button"
                      onClick={() => fileInputRef.current?.click()}
                    >
                      Retake or replace photo
                    </button>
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
                    {loading
                      ? <><LoaderCircle className="spin" size={19} /> Analyzing Image...</>
                      : <><ScanSearch size={19} /> Analyze Leaf Image</>}
                  </button>
                  <p className="upload-note"><ShieldCheck size={15} /> Your image is processed by the CropCare AI model.</p>
                </div>

                <div className="panel result-panel">
                  <div className="panel-heading">
                    <div><h3>Analysis Results</h3><p>AI prediction information</p></div>
                    <div className="result-symbol"><Activity size={21} /></div>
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
                            This image may contain an unsupported crop or disease.
                            Please upload a clear image of a supported crop.
                          </p>
                        </>
                      ) : (
                        <>
                          <div className={result.is_healthy ? "result-status healthy" : "result-status diseased"}>
                            {result.is_healthy ? <CheckCircle2 size={21} /> : <AlertTriangle size={21} />}
                            {result.is_healthy ? "Healthy Classification" : "Disease Classification"}
                          </div>
                          <span className="result-label">IDENTIFIED CROP</span>
                          <h2>{result.crop}</h2>
                          <span className="result-label">PREDICTED CONDITION</span>
                          <h3>{result.disease}</h3>
                        </>
                      )}

                      <div className="confidence-box">
                        <div><span>Model confidence</span><strong>{Number(result.confidence).toFixed(2)}%</strong></div>
                        <div className="confidence-track">
                          <span style={{ width: `${Math.min(100, Math.max(0, Number(result.confidence)))}%` }} />
                        </div>
                      </div>

                      {!result.low_confidence && (
                        <section className="gradcam-box">
                          <h4>Grad-CAM model explanation</h4>
                          <p className="gradcam-note">
                            The highlighted areas influenced this prediction. They are not confirmed disease locations or a measure of disease severity.
                          </p>
                          {result.gradcam_overlay ? (
                            <div className="gradcam-images">
                              <figure>
                                <figcaption>Original image</figcaption>
                                <img src={preview} alt="Original plant leaf used for prediction" />
                              </figure>
                              <figure>
                                <figcaption>Heatmap overlay</figcaption>
                                <img src={result.gradcam_overlay} alt="Grad-CAM heatmap over the plant leaf" />
                              </figure>
                            </div>
                          ) : (
                            <p className="gradcam-unavailable" role="status">
                              {result.gradcam_error || "The Grad-CAM heatmap is unavailable for this scan."}
                            </p>
                          )}
                        </section>
                      )}

                      {result.low_confidence && (
                        <p className="warning-note">
                          <AlertTriangle size={16} /> Low confidence prediction. Consider taking another clear image.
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
                                <p><strong>Description:</strong> {result.information.description}</p>
                              )}
                              {result.information.symptoms && (
                                <p><strong>Symptoms:</strong> {result.information.symptoms}</p>
                              )}
                              {result.information.care && (
                                <p><strong>Care:</strong> {result.information.care}</p>
                              )}
                              {result.information.prevention && (
                                <p><strong>Prevention:</strong> {result.information.prevention}</p>
                              )}
                            </>
                          )}
                        </div>
                      )}

                      <p className="disclaimer">This AI result is an educational aid, not a professional agricultural diagnosis.</p>
                    </div>
                  ) : (
                    <div className="empty-result">
                      <div className="empty-result-icon"><ScanSearch size={35} /></div>
                      <h3>Waiting for an image</h3>
                      <p>Upload a plant leaf image and click Analyze to see the prediction here.</p>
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
                  <div className="eyebrow"><span /> YOUR ACTIVITY</div>
                  <h1>Scan <span>History</span></h1>
                  <p>Review your previously analyzed plant images.</p>
                </div>
                <div className="history-actions">
                  <button className="outline-button" onClick={exportHistory}><Download size={17} /> Export CSV</button>
                  <button className="danger-button" onClick={clearHistory}><Trash2 size={17} /> Clear History</button>
                </div>
              </section>
              <section className="panel history-full-panel">
                <div className="panel-heading">
                  <div><h3>All Predictions</h3><p>{history.length} recorded scans</p></div>
                  <div className="history-count"><History size={18} /> {history.length}</div>
                </div>
                <HistoryTable records={history} />
              </section>
            </>
          )}

          <footer className="footer">
            <span>© 2026 CropCare AI</span>
            <span>Built for smarter and healthier agriculture <Leaf size={14} /></span>
          </footer>
        </div>
      </main>
    </div>
  );
}

function StatCard({ icon, label, value, note }) {
  return (
    <div className="stat-card">
      <div className="stat-top">
        <div className="stat-icon">{icon}</div>
        <span className="stat-indicator"><span /></span>
      </div>
      <h2>{value}</h2>
      <h4>{label}</h4>
      <p>{note}</p>
    </div>
  );
}

function HistoryTable({ records }) {
  if (!records.length) {
    return (
      <div className="empty-history">
        <History size={30} />
        <h3>No scans yet</h3>
        <p>Your plant disease detection history will appear here.</p>
      </div>
    );
  }

  return (
    <div className="table-wrapper">
      <table>
        <thead>
          <tr><th>Date & Time</th><th>Crop</th><th>Prediction</th><th>Confidence</th></tr>
        </thead>
        <tbody>
          {records.map((item, index) => {
            const condition = String(item.disease).toLowerCase();
            const healthy = condition.includes("healthy") || condition.includes("healty");
            return (
              <tr key={item.id || index}>
                <td>{item.date_time}</td>
                <td className="crop-cell"><span><Leaf size={15} /></span>{item.crop}</td>
                <td><span className={healthy ? "table-badge healthy-badge" : "table-badge disease-badge"}>{item.disease}</span></td>
                <td className="confidence-cell">{item.confidence}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export default App;