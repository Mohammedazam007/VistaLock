# VistaLock

Vehicle access management with a FastAPI/PostgreSQL backend, React/Vite dashboard, and a YOLO + EasyOCR plate-recognition pipeline.

## Quick start: full app with Docker (Windows PowerShell)

Install Docker Desktop with Docker Compose. From the repository root, run `./Start-VistaLock.ps1` in PowerShell. It starts Docker Desktop if needed, keeps the existing database and checks the dashboard-to-API connection. Use `./Start-VistaLock.ps1 -Rebuild` after code changes.

With Docker running, the equivalent manual commands are

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d --build --wait
docker compose ps
```

Open <http://localhost:5173> and choose **Admin**, **Security** or **Resident** for local demo access. You can also sign in with `admin@sunrise.test` / `admin123`, `guard@sunrise.test` / `guard123`, or `ravi@sunrise.test` / `resident123`. The API health check is at <http://localhost:8000/health>.

Compose starts PostgreSQL, FastAPI, a private CPU recognition service and the production-built React dashboard. The initial build downloads the Python dependencies and English EasyOCR weights, so allow several minutes. If you already have EasyOCR installed, you can put `craft_mlt_25k.pth` and `english_g2.pth` in `cv/ocr/` before building to reuse the local weights. PostgreSQL runs its initialization SQL only when creating an empty data volume. Existing volumes do not re-run schema or seed files. The API startup step adds the operator and video audit fields and, in local demo mode, creates missing demo users without resetting existing credentials. The separate `python -m app.seed_demo_users` command explicitly resets demo passwords.

### Test a video from the dashboard

1. Sign in as **Admin** or **Security** and open [Camera & video](http://localhost:5173/#camera). The page reports when the processor is ready.
2. Drop a clip onto the page, browse for a file, or select **Use camera** to record up to 60 seconds without audio. Browser camera access requires permission and localhost or HTTPS. Supported uploads include MP4, MOV, WebM, AVI and MKV up to 200 MiB, five minutes, 18,000 frames and 3840 × 2160. Use a short clear clip for the fastest CPU test.
3. Choose **Entry** or **Exit** and the matching gate. **Process video** applies the site's normal rules and writes actual events to this database. Choose the direction based on the footage. The system does not infer direction from motion. A gate configured for both directions uses the vehicle's existing visit.
4. Review the plate crop, recognition confidence and decision. A denied plate appears in **Decisions** and **Alerts**. If a visitor should have access, check the crop and use **Create pass** to fill in the detected plate. Approve the pass, return to the camera page and run Entry again. Blacklisted vehicles are still denied.
5. An allowed entry appears in **Overview** under **Currently inside**. For a local demonstration, keep the same clip, choose **Exit** and process again. Verify the closed visit, times and duration in [Entry / exit log](http://localhost:5173/#logs). An exit without an open visit raises an alert.

The included `cv/video2.mp4` sample reads as `AP9AX6044` on the demo model. Recognition depends on image quality. Check the exact plate before granting access. To test without changing your normal data use the isolated preview described under Verification.

Dashboard replays use the site date and time at upload, once per distinct confirmed plate in a clip. The position within the clip is shown separately. For archival footage requiring original timestamps, use the command-line capture-start option below. The in-memory queue belongs to the single API process and accepts up to three jobs, one per operator. Keep the tab open until the upload finishes. The browser keeps the selected file while navigating between dashboard tabs. Temporary server copies close after processing. Only the uploader can retrieve the short-lived results and crops, which expire after 30 minutes or sooner if the results cache fills or the API restarts. Committed decisions and visits persist. After an interruption check Decisions before uploading again.

### Using VistaLock

- **Admins** can register and edit vehicles, including changing their access role or blacklisting them. Search by plate, owner or unit. Changes affect subsequent access checks. Past records keep the plate and role recorded at the time.
- **Admins and security staff** can inspect the occupancy table, look up visits, export CSV, review gate decisions, resolve alerts, create and revoke passes and check peak hours. The overview shows the seven days up to the most recent recorded activity by default. Select the last 7 or 14 days to end on today's site date. Current occupancy and today's totals are independent of the chart period.
- **Residents** can approve visitor plates and revoke passes for their own unit. Pass times and log date filters use the site's timezone.
- **Record plate** logs a real observation if a camera misses a vehicle. Choose the actual gate. The server applies the same entry and exit rules as the camera and records the signed-in operator. Check the decision and any alerts before acting. VistaLock records decisions and visits. It has no physical barrier controller.
- Repeated reads at the same gate within 30 seconds reuse the previous decision unless an intervening gate event occurred or the entry permission changed. Captures older than the latest decision for that plate are acknowledged as `ignore / out_of_order` and cannot overwrite current occupancy.

A fresh demo starts with the Sunrise Apartments site, two gates, registered plates and a sample visitor pass. The optional simulator creates more records and should only be used on demo data.

To stop the app while preserving its database, use `docker compose down`. To remove the local database and all its data, use `docker compose down -v`.

## Local development setup (Windows PowerShell)

Prerequisites: Python 3.12, Node.js 22.12 or newer (or Node.js 24+), and Docker Desktop with Docker Compose. The CV pipeline needs the included YOLO model `cv/models/best.pt` and may download EasyOCR model files on first run.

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
python -m app.initialize --demo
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

For a live camera, `read_video.py` accepts a webcam index or an RTSP URL and can send voted plates to the API as they are recognized. Set `CV_SITE_ID`, `CV_GATE_ID`, and `CV_API_KEY` in the root `.env`. For a camera URL with credentials, put it in `CV_CAMERA_SOURCE` in that ignored local file so the password stays out of shell history. Then run one of these from `cv`:

```powershell
python read_video.py 0 --send --show --gate-id aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa
python read_video.py --send
```

The second command uses `CV_CAMERA_SOURCE` from `.env`.

For a video file sent directly while it is processed, include its timezone-aware capture start time:

```powershell
python read_video.py .\video2.mp4 --send --gate-id aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa --capture-start "2026-11-19T10:00:00+05:30"
```

Use the actual site and gate UUIDs for your camera. Live sources use elapsed capture time from when the reader starts; file sources require `--capture-start` so access windows use the footage’s real time. The reader moves any previous nonempty JSONL file to a timestamped backup before recording. A live vehicle with consistent votes can be reported while still in view. The reader prints its capture start, retries temporary API connection failures, and records delivery status in the JSONL output. If a send fails, restore API connectivity and run `send_detections.py` against that output with the printed capture start, gate, and site; it skips detections already delivered.

`--image` values are paths on the CV machine. The API stores those paths as metadata; it does not upload or host image files. For a multi-machine deployment, add shared object storage or an image upload endpoint before relying on dashboard image display.

## Verification

The reproducible Docker checks use an isolated project, a temporary PostgreSQL database in memory and no published ports. They run API, CV unit and dashboard integration tests. They also build the production dashboard, create demo users and run the gate simulator. Use the explicit project name to keep the checks separate from the working stack. Run the cleanup command even if a check fails.

```powershell
docker compose -p vistalock-checks -f compose.test.yml up --build --abort-on-container-exit --exit-code-from dashboard
docker compose -p vistalock-checks -f compose.test.yml down
```

For a disposable local dashboard with real recognition, run the following after stopping the other check stack. Open <http://localhost:5174/#camera>, try a video with a demo account and then run the second command to discard the test data. Only this preview uses port 5174.

```powershell
docker compose -p vistalock-checks -f compose.test.yml -f compose.video-test.yml up -d --build --wait preview
docker compose -p vistalock-checks -f compose.test.yml -f compose.video-test.yml --profile preview down
```

For local development outside Compose, point the API's `VIDEO_WORKER_URL` at the private recognition service (default `http://127.0.0.1:8090`). Use the supplied Compose setup to keep the worker isolated. A single sample cannot establish accuracy on new camera placements or lighting conditions.

### Individual checks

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

The backend pytest suite requires a dedicated PostgreSQL database named `gs_api_test` on localhost port 5432. Create it once in the local Compose database with:

```powershell
docker compose exec db sh -c 'createdb -U "$POSTGRES_USER" gs_api_test'
```

Set `TEST_DATABASE_URL` to that isolated database before running `python -m pytest -q` from `backend`; use the same credentials as `DATABASE_URL` and change only the final database name to `gs_api_test`. The fixture drops and recreates its `public` schema. Do not point it at a working or production database.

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

The included Compose stack is for local development. For a non-demo setup set `VISTALOCK_DEMO=false` and rebuild. This disables automatic account creation and the bundled sign-in shortcuts. It does not remove existing accounts or stop the development database from loading example site data on first creation. Provision a separate database with the schema, users migration, actual site and gates for real use. Run `python -m app.initialize` before starting the API outside Compose. The CLI `python -m app.create_user --help` describes account provisioning.

The local stack is restricted to the host. Its published ports bind to localhost, and its health checks wait for PostgreSQL and the API before marking services healthy. For deployment, replace demo secrets, configure TLS and a public web server, restrict database exposure, and provision secrets through the deployment environment. Do not expose the development Compose defaults to the internet.
