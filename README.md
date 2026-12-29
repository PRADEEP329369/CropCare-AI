# 🌱 CropCare AI

**An AI-powered plant disease classification and crop health management platform.**

CropCare AI is a full-stack application that uses deep learning to classify plant diseases from leaf images. It combines a React web interface, FastAPI backend, TensorFlow/Keras MobileNetV2 model, Streamlit interface, and SQLite database.

The platform also provides explainability visualizations, plant health records, historical scan analysis, environmental observations, crop-care tasks, and disease analytics.

## ✨ Key Features

- **Plant Disease Classification:** Classifies plant-leaf images using a trained MobileNetV2 model.
- **Explainable AI:** Uses Grad-CAM visualizations to highlight image regions influencing model predictions.
- **Digital Plant Health Records:** Maintains plant profiles, scan history, and manually entered treatment records.
- **Historical Health Analysis:** Compares linked plant scans when reliable timestamps are available.
- **Crop Care Calendar:** Supports persistent crop-care tasks.
- **Environmental Risk Assessment:** Retrieves current weather observations through Open-Meteo and applies documented rules where evidence is available.
- **Disease Analytics:** Displays aggregate prediction observations and a separately labelled synthetic research demonstration.
- **Notification Center:** Tracks notifications derived from scan history and scheduled care tasks.
- **Search and Quick Actions:** Searches scans, plant profiles, symptom information, and treatment records. Press `Ctrl + K` to open the search interface.
- **Reporting and Export:** Supports scan reports through browser print-to-PDF and CSV export.

## 🖥️ Application Interfaces

| Interface | Technology | Purpose |
|---|---|---|
| Primary web application | React + Vite | Main user interface |
| Backend API | FastAPI | Prediction and application services |
| Retained interface | Streamlit | Alternative application interface |
| Machine learning model | TensorFlow/Keras | Plant-leaf classification |
| Database | SQLite | Persistent application records |

The React interface communicates with the API at `http://127.0.0.1:8000`.

The backend loads the saved MobileNetV2 model from `models/` and the corresponding class mapping from `models/class_names.json`.

## 🏗️ Architecture

```text
              User
               |
       React + Vite Frontend
               |
          FastAPI Backend
               |
      +--------+---------+
      |        |         |
  MobileNetV2 SQLite  Open-Meteo
   Model     Database   Weather API
      |
  Classification
      |
  Grad-CAM
  Explainability

       Alternative Interface
             Streamlit
```

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Frontend | React, Vite, JavaScript, CSS |
| Backend | Python, FastAPI |
| Machine Learning | TensorFlow, Keras, MobileNetV2 |
| Explainable AI | Grad-CAM |
| Database | SQLite |
| Data Visualization | Recharts |
| Alternative UI | Streamlit |
| Weather Provider | Open-Meteo |
| Testing | Python unittest, Node.js test runner |
| Version Control | Git, GitHub |

## 📁 Project Components

- `frontend/` – React and Vite application.
- `backend/main.py` – FastAPI application.
- `app.py` – Retained Streamlit interface.
- `models/` – Saved classification model and class mapping.
- `requirements.txt` – Direct Python dependencies.
- `tests/` – Backend and application tests.
- `database_migrations.py` – Explicit database migration utility.

The project also contains the source dataset, split CSV files, model-training and evaluation scripts, and generated reports.

## 🚀 Installation and Setup

### Prerequisites

- Python 3.14.0 for the inspected Windows environment.
- Node.js and npm.
- Git.

Other operating systems and Python versions have not been independently validated.

### 1. Clone the repository

```bash
git clone https://github.com/PRADEEP329369/CropCare-AI.git
cd CropCare-AI
```

### 2. Set up the Python environment

```bash
python -m venv .venv
```

Activate the environment in Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install Python dependencies:

```bash
python -m pip install -r requirements.txt
```

### 3. Install frontend dependencies

```bash
cd frontend
npm ci
```

## ▶️ Running the Applications

The React frontend and Python applications run as separate processes.

### FastAPI backend

From the project root:

```bash
python -m uvicorn backend.main:app --reload
```

API documentation:

`http://127.0.0.1:8000/docs`

### React frontend

From `frontend/`:

```bash
npm run dev
```

### Streamlit interface

From the project root:

```bash
python -m streamlit run app.py
```

## 🔬 Research Demonstrations and Technical Limitations

### 1. Disease Outbreak Intelligence

The outbreak-intelligence feature is a research demonstration, not a disease surveillance or outbreak-detection system.

The real-data API:
- Groups AI-predicted observations by exact crop and model class.
- Applies the existing 60% prediction-confidence cutoff.
- Reports timestamp and geographic coverage.

Predictions are not confirmed disease cases or prevalence estimates. The application does not generate real outbreak alerts or predictions.

The current database does not provide suitable disease-surveillance geography or reliable timezone-aware dates for every scan. Therefore, real-data results display:

**Insufficient geographic and temporal data for outbreak analysis.**

A separate view uses a fixed synthetic dataset. It is persistently labelled:

**SYNTHETIC DEMONSTRATION – NOT REAL DATA**

Synthetic records are never stored in or queried from the real database. Neither interface exposes grower identities, exact addresses, GPS coordinates, or individual-farm maps.

### 2. Manual Severity Assessments

Expert-entered severity assessments are stored separately from AI predictions.

The API requires expert bearer tokens configured through the server-side `CROPCARE_EXPERT_TOKENS` environment variable. Tokens must be unique and at least 32 bytes.

Generate a token using:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Configure the environment variable with a JSON object mapping tokens to stable assessor IDs. Never commit real tokens.

Manual assessments record the reviewer, method, UTC timestamp, and `expert_reviewed` status. They do not calculate affected-area percentages.

AI severity estimation is not available until a separate model has suitable labels and independent validation. Grad-CAM is not used as a severity mask.

### 3. Environmental Observations and Risk Rules

The Digital Health Record can request current weather through:

`POST /api/plants/{plant_id}/environmental-risk-assessments`

The user must enter approximate coordinates and explicitly consent. The backend rounds coordinates to a 0.1-degree grid before requesting weather. Only the coarse grid cell is stored; raw coordinates are not retained or returned.

The application does not use browser geolocation or IP-based location.

Open-Meteo provides gridded model estimates, not on-farm sensor measurements. The current implementation does not provide weather forecasts.

The versioned rule catalog currently has host-specific evidence only for bitter-gourd downy mildew. The provider does not measure leaf-wetness duration, and available sources do not establish a validated risk score or category for this application.

Consequently, the result is **Insufficient data**, not a disease-risk level. Other crop-disease combinations return **Rule unavailable** until host applicability and executable, validated rules are documented.

Open-Meteo's free endpoint is intended for non-commercial use. Commercial deployments require an appropriate paid service plan.

References:
- [Open-Meteo Terms](https://open-meteo.com/en/terms)
- [CC BY 4.0 Licence](https://creativecommons.org/licenses/by/4.0/)
- [First report on Momordica charantia](https://doi.org/10.1094/PDIS-03-14-0305-PDN)
- [NC State Extension – Cucurbit Downy Mildew](https://content.ces.ncsu.edu/cucurbit-downy-mildew)

### 4. Treatment Recommendations

Treatment recommendations use a shared, versioned backend catalog.

A recommendation requires:
- An exact crop and model-label match.
- Prediction confidence of at least 60%.
- Explicit review metadata.
- Supporting source citations.

The initial catalog is intentionally empty because no crop-disease recommendation has passed the project's evidence review.

Unsupported combinations display:

**No verified recommendation available**

The application does not replace missing evidence with generic or uncited treatment advice.

### 5. Plant Health Historical Analysis

Historical analysis uses scans currently linked to a plant.

Comparisons are ordered only when every scan has a distinct, timezone-aware recorded UTC timestamp. Legacy timestamps without timezone information are not used to establish chronology.

A changed prediction is described as **Predicted category changed**, not improvement or worsening.

Model confidence is displayed as model confidence, not a health score. Expert-reviewed severity assessments are shown separately from model predictions.

When reliable comparison is not possible, the application displays:

**Insufficient historical observations for comparison.**

The feature does not predict future disease progression or use Grad-CAM as a severity measurement.

## 🔌 API Highlights

| Endpoint | Description |
|---|---|
| `GET /api/plants/{plant_id}/record` | Retrieves a plant health record |
| `GET /api/plants/{plant_id}/progress` | Retrieves read-only historical analysis |
| `POST /api/plants/{plant_id}/treatments` | Adds grower-entered treatment history |
| `POST /api/plants/{plant_id}/environmental-risk-assessments` | Requests an environmental assessment |
| `GET /api/search?query=...` | Searches scans, plants, symptom catalog, and treatment records |

Existing plant, history, assignment, and timeline routes remain available.

## 🗄️ Database and Migration Safety

The application uses SQLite.

The default database path is `cropcare.db`, relative to the process working directory. Set `CROPCARE_DB_PATH` to select another database.

**Important:** Application startup checks the configured schema read-only. It does not create or modify the database and refuses to start when a migration is required.

To explicitly migrate an existing database, stop application processes and run this command from the project root:

```bash
python -m database_migrations --database "cropcare.db"
```

The migration utility:
- Requires an existing database.
- Creates a uniquely named pre-migration backup using SQLite's backup API.
- Applies transactional migrations.
- Verifies database integrity.
- Rolls back the transaction if migration fails.
- Retains the backup.

The command does not merge or replace `cropcare_backup.db`.

Test migrations against a disposable database copy before migrating an original database.

Schema history:
- **Version 2:** Expert-entered severity assessments.
- **Version 3:** Weather provenance, coarse location metadata, and environmental assessment links.
- **Version 4:** Persistent crop-care tasks.
- **Version 5:** Notification read and cleared states.
- **Version 6:** Local profile preferences and notification settings.

There is no account or password system. These preferences are shared by the local application installation.

## 🧪 Testing and Validation

### Backend tests

Run from the project root:

```bash
python -m unittest discover -s tests -v
```

### Frontend tests

Run from `frontend/`:

```bash
npm test
npm run lint
npm run build
```

The database, migration, and API route tests use temporary SQLite files. They do not connect to `cropcare.db` or `cropcare_backup.db`.

The frontend explainability tests use Node's built-in test runner. Python explainability tests use synthetic Keras models and mocked prediction dependencies.

The test suite does not modify the saved model, class labels, or original databases.

## 🔐 Data Preservation Notes

- `cropcare.db` is the active project database.
- `cropcare_backup.db` is a separate, older database.
- The application does not automatically merge or replace these databases.
- Before future migrations, create and verify a backup.
- Test migrations on a disposable copy.
- Compare record counts and identifiers before considering changes to the original database.

## 👨‍💻 Developer

**GitHub:** [PRADEEP329369](https://github.com/PRADEEP329369)

**Project Repository:** [CropCare AI](https://github.com/PRADEEP329369/CropCare-AI)

---

*CropCare AI is an academic software and research project. Its predictions, environmental assessments, and research demonstrations should not be treated as confirmed agricultural diagnoses or professional agronomic advice.*
