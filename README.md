# VistaLock

Vehicle access management with a FastAPI/PostgreSQL backend, React/Vite dashboard, and a YOLO + EasyOCR plate-recognition pipeline.

## Quick start: full app with Docker (Windows PowerShell)

Prerequisite: Docker Desktop with Docker Compose. From the repository root:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d --build
docker compose ps
docker compose exec api python -m app.seed_demo_users
```

Open <http://localhost:5173> and sign in with `admin@sunrise.test` / `admin123`, `guard@sunrise.test` / `guard123`, or `ravi@sunrise.test` / `resident123`. The API health check is at <http://localhost:8000/health>.

Compose starts PostgreSQL, FastAPI, and the production-built React dashboard. PostgreSQL runs its initialization SQL only when creating an empty data volume. Existing volumes do not re-run schema or seed files. The demo-user command resets demo passwords when re-run; use these accounts only in a local development database.

To stop the app while preserving its database, use `docker compose down`. To remove the local database and all its data, use `docker compose down -v`.

## Local development setup (Windows PowerShell)

Prerequisites: Python 3.12, Node.js/npm, and Docker Desktop with Docker Compose. The CV pipeline needs the included YOLO model `cv/models/best.pt` and may download EasyOCR model files on first run.

### 1. Start only the database

From the repository root:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d db
docker compose ps
```

Wait until PostgreSQL is healthy. Existing data volumes do not re-run the initialization SQL.

### 2. Install and run the API

In a second terminal, from the repository root:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m app.seed_demo_users
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Confirm the API and database connection at <http://localhost:8000/health>.

### 3. Run the dashboard

In another terminal:

```powershell
cd dashboard
npm ci
npm run dev
```

Open <http://localhost:5173>. Vite proxies `/api` requests to the API at `http://localhost:8000`.

### 4. Run a video through CV and send detections to the API

In a separate terminal, from the repository root:

```powershell
cd cv
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python read_video.py .\video2.mp4 --verbose
```

The detector writes voted plate reads and plate crops under `cv/output/`. To submit those reads, provide the video’s actual timezone-aware capture start time. The sender uses `CV_API_KEY` from the root `.env`, posts each record to `/detections`, and reports the API decision:

```powershell
python send_detections.py --input output/reads.jsonl --gate entry --video-start "2026-10-24T21:28:36+05:30"
```

Use `--dry-run` to validate and inspect the payloads without sending them. Choose `--gate exit` for an exit camera, or pass `--site-id` and `--gate-id` for a different configured site/gate. The demo UUID defaults match `db/seed.sql`. A video’s timestamps must match its real capture time for pass-window, visit, and debounce decisions to be meaningful.

`--image` values are paths on the CV machine. The API stores those paths as metadata; it does not upload or host image files. For a multi-machine deployment, add shared object storage or an image upload endpoint before relying on dashboard image display.

## Useful checks

Run CV unit tests:

```powershell
cd cv
python -m pytest -q
```

Build the dashboard:

```powershell
cd dashboard
npm run build
```

The backend pytest suite requires a dedicated PostgreSQL database named `gs_api_test` on localhost port 5432. Set `TEST_DATABASE_URL` to that isolated database before running `python -m pytest -q` from `backend`; the fixture drops and recreates its `public` schema. Do not point it at a working or production database.

The dashboard `npm run test:e2e` suite is an integration suite, not an offline component test. Start the API and demo users, then create the expected sample visits and alerts:

```powershell
cd cv
.venv\Scripts\python.exe simulate.py
cd ..\dashboard
npm run test:e2e
```

The simulator writes persistent demo visits and alerts through the real API. Use a fresh local database if you want a clean scenario.

## Configuration and deployment

`.env.example` contains local-development defaults. The default signing key and CV API key are public demo values; replace both, plus the database password, before exposing the service. Never commit `.env` or distribute archives containing it.

The included Compose stack is for local development. For deployment, replace demo secrets, configure TLS and a public web server, restrict database exposure, and provision secrets through the deployment environment. Do not expose the development Compose defaults to the internet.
