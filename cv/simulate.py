"""Seed a representative access scenario through the real VistaLock API.

Run after the database, API, and demo users are ready. This is for local demos and
the dashboard integration suite; it creates persistent access logs and alerts.
"""

import json
import os
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

API_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
SITE_ID = os.getenv("CV_SITE_ID", "11111111-1111-1111-1111-111111111111")
ENTRY_GATE = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
EXIT_GATE = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"


def call(path, body, headers=None):
    request = Request(
        API_URL + path,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    with urlopen(request, timeout=15) as response:
        content = response.read()
        return json.loads(content) if content else {}


def main():
    api_key = os.getenv("CV_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("CV_API_KEY is missing from the root .env file.")
    email = os.getenv("DEMO_ADMIN_EMAIL", "admin@sunrise.test")
    password = os.getenv("DEMO_ADMIN_PASSWORD", "admin123")

    try:
        login = call("/auth/login", {"email": email, "password": password})
        auth = {"Authorization": f"Bearer {login['access_token']}"}
        cv_auth = {"X-API-Key": api_key}
        now = datetime.now(timezone.utc)
        base = now - timedelta(hours=3)

        def detect(plate, gate, minutes, auth_key=cv_auth):
            return call("/detections", {
                "site_id": SITE_ID,
                "gate_id": gate,
                "plate": plate,
                "confidence": 0.95,
                "captured_at": (base + timedelta(minutes=minutes)).isoformat(),
            }, auth_key)

        # Closed staff visit, exactly 10 minutes long.
        detect("TS08CD5678", ENTRY_GATE, 0)
        detect("TS08CD5678", EXIT_GATE, 10)

        # One open resident visit and one double-entry alert.
        detect("TS09AB1234", ENTRY_GATE, 20)
        detect("TS09AB1234", ENTRY_GATE, 30)

        detect("TS10EF9999", ENTRY_GATE, 40)  # blacklisted
        detect("KA01A1234", ENTRY_GATE, 50)   # unknown plate
        detect("TS08CD5678", EXIT_GATE, 60)   # exit without an open visit

        visitor_plate = "KA05MM7777"
        call(f"/sites/{SITE_ID}/passes", {
            "plate": visitor_plate,
            "visitor_name": "Demo Visitor",
            "host_name": "Ravi Kumar",
            "host_unit": "A-101",
            "valid_from": (base + timedelta(minutes=65)).isoformat(),
            "valid_until": (base + timedelta(minutes=90)).isoformat(),
        }, auth)
        detect(visitor_plate, ENTRY_GATE, 70)
        detect(visitor_plate, EXIT_GATE, 100)  # pass expired before departure

    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"API returned HTTP {exc.code}: {detail}") from None
    except (URLError, TimeoutError, OSError, KeyError) as exc:
        raise SystemExit(f"Could not run the scenario against {API_URL}: {exc}") from None

    print("Demo scenario recorded: resident inside; staff visit closed; all five alert types created.")


if __name__ == "__main__":
    main()
