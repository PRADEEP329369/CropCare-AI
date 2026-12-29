# CropCare AI

CropCare AI is a plant-leaf disease classification project with a React + Vite
web interface, a FastAPI backend, a Streamlit interface, a TensorFlow/Keras
model, and SQLite persistence.

## Application interfaces

- **Primary interface:** React + Vite in `frontend/`.
- **API:** FastAPI in `backend/main.py`.
- **Retained interface:** Streamlit in `app.py`. It remains available with
  plant-linked historical health analysis and the global prediction history.

The React interface currently calls the API at `http://127.0.0.1:8000`. The
backend loads the MobileNetV2 model from `models/` and its output mapping from
`models/class_names.json`.

## Crop disease outbreak intelligence research demonstration

The outbreak-intelligence view is a research demonstration, not a disease
surveillance or outbreak-detection system. Its real-data API reports aggregate
AI-predicted observations grouped by the exact crop and model class, applies the
existing 60% prediction-confidence cutoff, and reports timestamp and geographic
coverage. Predictions are not confirmed disease cases or prevalence estimates.
The application does not produce real outbreak alerts or predictions.

The current schema does not provide disease-surveillance geography or reliable
timezone-aware dates for all scans. Weather-request locations are not used as
disease-surveillance locations. Real results therefore display
“Insufficient geographic and temporal data for outbreak analysis”.

The separate demonstration view uses a fixed synthetic dataset, is persistently
labelled **SYNTHETIC DEMONSTRATION – NOT REAL DATA**, and is never stored in or
queried from the real database. It illustrates aggregate display only; its
fictional areas and dates are not evidence of disease activity. Neither
interface exposes grower identities, exact addresses, GPS coordinates, or
individual-farm maps. No real-data surveillance contribution or consent
workflow is implemented.

## Python dependencies

The root `requirements.txt` records the direct Python dependencies used by the
API, both interfaces, and the existing model-training/evaluation scripts. Its
versions reflect the inspected Python 3.14.0 Windows environment. Other
operating systems and Python versions have not been independently validated.

Create and activate a virtual environment, then install the manifest:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

The frontend has its own `package.json` and lockfile. From `frontend/`, install
the locked JavaScript dependencies with `npm ci`.

## Running the applications

**Database safety:** Python application startup checks the configured schema
read-only and refuses to start if a migration is needed. It does not create or
modify the database. The default database path is `cropcare.db` relative to the
process working directory; set `CROPCARE_DB_PATH` to select another database.

To explicitly migrate a database, first stop application processes, then run
the migration command from the project root:

```powershell
python -m database_migrations --database "cropcare.db"
```

The command requires an existing database, creates a uniquely named
pre-migration backup beside it using SQLite's backup API, applies the
transactional migration, and verifies database integrity. If migration fails,
the transaction rolls back and the backup is retained. The migration command
does not merge or replace `cropcare_backup.db`. Test upgrades against a
disposable copy before migrating any original database.

After the selected database has been migrated, the usual application commands
are:

```powershell
# From the project root: FastAPI development server
python -m uvicorn backend.main:app --reload

# From the project root: retained Streamlit interface
python -m streamlit run app.py

# From frontend/: React development server
npm run dev
```

The FastAPI interactive documentation is served at `/docs` while the API is
running. The React and Python applications are separate processes.

Plant records are available through `GET /api/plants/{plant_id}/record`.
Read-only historical analysis is available through
`GET /api/plants/{plant_id}/progress`.
Grower-entered treatment history is added through
`POST /api/plants/{plant_id}/treatments`. Existing plant, history, assignment,
and timeline routes remain available.

The global search endpoint (`GET /api/search?query=...`) searches recorded
scans, plant profiles, the bundled symptom catalog, and grower-entered
treatment records. Treatment results are saved records, not treatment advice.
In the React interface, **Ctrl+K** (or **Cmd+K** on macOS) opens search and
quick actions for image upload, scan history, adding a plant, and comparing
scans.

## Manual severity assessments

Schema version 2 introduced expert-entered severity assessments linked to a
plant and scan. Apply the documented explicit database migration before using
the new endpoint; application startup remains read-only and will not migrate
the database automatically.

The API accepts only expert bearer tokens configured in the server-side
`CROPCARE_EXPERT_TOKENS` environment variable. Set it to a JSON object mapping
each unique token (at least 32 bytes) to a stable assessor ID, for example
`{"<expert-token>":"expert-001"}`. Generate real tokens with
`python -c "import secrets; print(secrets.token_urlsafe(32))"`. Never commit
real tokens. The React form holds a token in memory only and clears it after
submission; use HTTPS when the API is accessed remotely.

Manual records store the reviewer, method, UTC timestamp, and
`expert_reviewed` status. They do not calculate affected-area percentages.
AI severity estimation is not available until a separate model has suitable
labels and independent validation; Grad-CAM is not used as a severity mask.

## Environmental observations and risk rules

Schema version 3 adds weather provenance, coarse optional location metadata,
assessment status, and explicit links from environmental risk assessments to
the weather observations that support them. Migrate a disposable copy first;
application startup does not apply migrations automatically.

Schema version 4 adds persistent crop-care tasks. Back up the active database
and test the migration on a disposable copy before running
`python -m database_migrations --database "cropcare.db"`. The migration creates
a timestamped pre-migration backup and does not remove existing scans, plants,
or health records. Application startup remains read-only and requires the
database to be migrated explicitly.

Schema version 5 stores read and cleared states for notifications derived from
real scan history and scheduled care tasks. The same migration command applies
all pending schema changes and preserves the existing records.

Schema version 6 adds local profile preferences and notification settings.
There is no account or password system; these settings are shared by the local
application installation.

The React Digital Health Record can request current weather from the backend
through `POST /api/plants/{plant_id}/environmental-risk-assessments`. The user
must enter approximate coordinates and explicitly consent. The backend rounds
them to a 0.1-degree grid before requesting weather; only that coarse cell is
stored, the raw coordinates are not returned or retained, and the app does not
use browser geolocation or IP-based location. An optional scan association is
record context only: its predicted label is not used by the environmental
rules.

The replaceable provider adapter uses Open-Meteo. Its free endpoint is intended
for non-commercial use, including public research at public institutions; this
academic prototype must not be used commercially with the free endpoint. As
checked on 2026-12-27, the published free-service limits are fewer than 10,000
calls per day, 5,000 per hour, and 600 per minute; terms and limits can change,
so confirm the current
[Open-Meteo terms](https://open-meteo.com/en/terms) before deployment. API data
are licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), which requires
appropriate credit and a link to the licence. CropCare displays links to both
Open-Meteo and CC BY 4.0 next to weather information, and the API response
includes the same attribution. Use a paid service plan for commercial use.
Weather is a gridded model estimate rather than an on-farm sensor measurement,
has no project-level uptime guarantee, and may be rate-limited; API errors and
rate limits are reported rather than silently replaced with fabricated values.
An optional paid-plan API key is read only by the backend from
`CROPCARE_OPEN_METEO_API_KEY`.
Weather samples more than three hours old are marked stale as an operational
freshness safeguard; this cutoff is not a disease-risk threshold.

The versioned rule catalog currently has host-specific evidence only for
bitter-gourd downy mildew. Host applicability is supported by the
[first report on *Momordica charantia*](https://doi.org/10.1094/PDIS-03-14-0305-PDN);
the described favorable conditions are from
[NC State Extension](https://content.ces.ncsu.edu/cucurbit-downy-mildew).
However, the provider does not measure leaf-wetness duration, and the available
sources do not define a validated score or category for this application. The
result is therefore **Insufficient data**, not a risk level. Other
crop-disease combinations return **Rule unavailable** until exact host
applicability and executable, validated rules are documented. These results
describe neither disease presence nor diagnosis; no risk score, disease
boundary, or automatic disease claim is produced.

## Treatment recommendations

Treatment recommendations use the shared, versioned backend catalog
(`treatment-recommendations-v1`) and require an exact crop and model-label
match, a prediction confidence of at least 60%, explicit review metadata, and
source citations. The initial catalog is intentionally empty because no
crop-disease recommendation has yet passed the project's evidence review.
Unsupported pairs display **"No verified recommendation available"**; the
application does not fill gaps with generic or uncited advice.

Recommendations are not diagnoses, and environmental risk is not used to
trigger them. Recommendation snapshots are kept separate from the user's
manually recorded actions in the Digital Health Record. Optional links to
scans are checked against plant ownership.

## Plant health historical analysis

The read-only `GET /api/plants/{plant_id}/progress` endpoint and both
interfaces summarize scans currently linked to a plant. Comparisons are
ordered only when every scan has a distinct, timezone-aware recorded UTC
timestamp. Legacy timestamps without timezone information are displayed as
recorded but are not used to establish chronology. A changed predicted label
is described only as a **Predicted category changed** event; it is not called
improvement or worsening. Model confidence is displayed as model confidence,
not as a health score.

Expert-reviewed severity assessments are shown separately from model
predictions and are not converted to percentages or compared across diseases.
When the data cannot support comparison, the interfaces show
**"Insufficient historical observations for comparison."** Current scan
assignments are mutable and have no audit trail, so the application cannot
confirm historical plant ownership. This feature does not predict future
disease progression, persist generated analysis, use environmental risk as a
progression measure, or use Grad-CAM as a severity measurement.

## Dataset and model files

The active classifier is the saved MobileNetV2 model in `models/`; the class
ordering is defined by `models/class_names.json`. The project also contains
the source dataset, split CSVs, training/evaluation scripts, and generated
reports. Do not regenerate class labels or retrain/replace the saved model as
part of routine application setup.

## Tests and checks

The database, migration, and API route tests use temporary SQLite files and do
not connect to `cropcare.db` or `cropcare_backup.db`:

```powershell
python -m unittest discover -s tests -v
```

From `frontend/`, run the existing frontend checks:

```powershell
npm test
npm run lint
npm run build
```

The frontend explainability tests use Node's built-in test runner and require
no additional packages. Python explainability tests use synthetic Keras models
and mocked prediction dependencies; the existing model, class labels, and
original databases are not modified by the test suite. These checks do not
start either application.

## Data preservation

`cropcare.db` is the active project database. `cropcare_backup.db` is a
separate, older database and is not automatically merged or replaced. Before
any future schema migration, create and verify a timestamped backup, migrate a
disposable copy first, and compare record counts and identifiers before
considering the original database.
