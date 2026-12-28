"""Run with compose.video-test.yml in the disposable API container only."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import base64
import os
import time

import httpx


def check():
    if (os.environ.get("DATABASE_URL") != "postgresql://postgres:local-test@127.0.0.1:5432/postgres"
            or os.environ.get("VIDEO_WORKER_URL") != "http://recognition:8090"):
        raise RuntimeError("Run only on the disposable video preview stack.")
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=30) as client:
        session = client.post("/auth/login", json={
            "email": "guard@sunrise.test", "password": "guard123",
        }).raise_for_status().json()
        client.headers["Authorization"] = "Bearer " + session["access_token"]
        base = "/sites/" + session["user"]["site_id"]
        gates = {g["direction"]: g["id"] for g in client.get(base + "/gates").raise_for_status().json()}
        sample = Path("/cv/video2.mp4").read_bytes()
        start = datetime.now(timezone.utc)
        client.post(base + "/passes", json={
            "plate": "AP9AX6044", "visitor_name": "Video test",
            "valid_from": start.isoformat(),
            "valid_until": (start + timedelta(hours=1)).isoformat(),
        }).raise_for_status()

        def scan(direction):
            response = client.post(base + "/video-jobs", params={"gate_id": gates[direction]},
                                   content=sample, headers={"Content-Type": "video/mp4"})
            job = response.raise_for_status().json()
            last_progress = -1
            deadline = time.monotonic() + 480
            while job["status"] in {"processing", "queued"} and time.monotonic() < deadline:
                time.sleep(2)
                job = client.get(base + "/video-jobs/" + job["id"]).raise_for_status().json()
                if job["progress"] // 20 != last_progress:
                    last_progress = job["progress"] // 20
                    print(direction, job["progress"], "%", flush=True)
            assert job["status"] == "completed", job["error"]
            assert len(job["results"]) == 1, "Expected one confirmed plate"
            result = job["results"][0]
            print(direction, result["plate"], result["confidence"], result["decision"], result["reason"])
            assert result["plate"] == "AP9AX6044" and result["decision"] == "allow"
            assert base64.b64decode(result["crop"]).startswith(b"\xff\xd8")
            return result["visit_id"]

        visit_id = scan("entry")
        assert any(v["id"] == visit_id for v in client.get(base + "/inside").json())
        assert scan("exit") == visit_id
        assert all(v["id"] != visit_id for v in client.get(base + "/inside").json())
        visit = next(v for v in client.get(base + "/visits").json() if v["id"] == visit_id)
        assert visit["status"] == "closed" and visit["duration_seconds"] > 0
        print("Verified a complete entry and exit from the sample video.")


if __name__ == "__main__":
    check()
