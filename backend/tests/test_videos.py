import asyncio
import time
from uuid import uuid4

import pytest

from app import video_jobs
from conftest import ENTRY, EXIT, OTHER_GATE, SITE

BASE = f"/sites/{SITE}"
JOBS = BASE + "/video-jobs"


def upload(account, gate=ENTRY, body=b"example clip"):
    return account.c.post(JOBS, headers={**account.h, "Content-Type": "application/octet-stream"},
                          params={"gate_id": gate}, content=body)


def complete(account, gate=ENTRY):
    response = upload(account, gate)
    assert response.status_code == 202, response.text
    path = JOBS + "/" + response.json()["id"]
    for _ in range(100):
        data = account.get(path).json()
        if data["status"] in ("completed", "failed"):
            return data
        time.sleep(0.01)
    pytest.fail("video queue did not finish")


def read(plate, confidence=0.96):
    return video_jobs.PlateRead(plate=plate, best_conf=confidence, votes=3, first_seen_s=1.4)


@pytest.fixture
def scanner(monkeypatch):
    state = {"reads": [read("TS09AB1234")], "ready": True}

    async def available():
        return state["ready"]

    async def recognize(job, clip):
        assert clip.read() == b"example clip"
        if "failure" in state:
            raise video_jobs.VideoError(state["failure"])
        job.progress = 70
        await asyncio.sleep(0.01)
        return state["reads"]

    monkeypatch.setattr(video_jobs, "available", available)
    monkeypatch.setattr(video_jobs, "recognize", recognize)
    return state


def test_gate_and_media_checks(scanner, admin, resident, anon, other_admin):
    assert upload(anon).status_code == 401
    assert upload(resident).status_code == 403
    assert upload(other_admin).status_code == 403
    assert upload(admin, OTHER_GATE).status_code == 404
    assert upload(admin, body=b"").status_code == 400
    assert admin.post(JOBS, params={"gate_id": ENTRY}, json={"file": "path"}).status_code == 415
    assert resident.get(JOBS + "/status").status_code == 403
    assert admin.get(JOBS + "/status").json() == {"ready": True}
    scanner["ready"] = False
    assert upload(admin).status_code == 503
    assert admin.get(JOBS + "/status").json() == {"ready": False}


def test_video_entry_exit_and_result_ownership(scanner, guard, admin, resident):
    scanner["reads"] += [read("TS09AB1234", 0.85), read("ZZ1234")]
    job = complete(guard)
    assert (job["status"], job["progress"]) == ("completed", 100)
    path = JOBS + "/" + job["id"]
    assert admin.get(path).status_code == 404
    assert resident.get(path).status_code == 403
    assert guard.get(JOBS + "/" + str(uuid4())).status_code == 404
    assert len(job["results"]) == 2
    rows = {r["plate"]: r for r in job["results"]}
    assert rows["TS09AB1234"]["confidence"] == 0.96
    assert rows["TS09AB1234"]["decision"] == "allow"
    assert rows["ZZ1234"]["decision"] == "deny"
    assert rows["ZZ1234"]["alerts"] == ["unknown_plate"]
    assert len(admin.get(BASE + "/inside").json()) == 1
    assert all(row["duplicate"] for row in complete(guard)["results"])
    logs = admin.get(BASE + "/access-logs").json()
    assert len(logs) == 2
    assert all(row["video_job_id"] == job["id"] and row["operator_email"] == "guard@test.io"
               for row in logs)
    scanner["reads"] = [read("TS09AB1234")]
    result = complete(admin, EXIT)["results"][0]
    assert result["visit_id"] == rows["TS09AB1234"]["visit_id"]
    assert admin.get(BASE + "/inside").json() == []
    assert admin.get(BASE + "/visits").json()[0]["status"] == "closed"


def test_no_reads_or_invalid_clip_never_writes(scanner, guard):
    scanner["reads"] = []
    empty = complete(guard)
    assert empty["status"] == "completed" and not empty["results"]
    scanner["failure"] = "Invalid video"
    failed = complete(guard)
    assert failed["status"] == "failed" and failed["error"] == scanner["failure"]
    assert guard.get(BASE + "/access-logs").json() == []


def test_oversize_stream_does_not_start_job(scanner, admin, monkeypatch):
    monkeypatch.setattr(video_jobs, "MAX_BYTES", 5)
    assert upload(admin).status_code == 413
    assert upload(admin, body=iter([b"123", b"456"])).status_code == 413
    assert admin.get(BASE + "/visits").json() == []


def test_retry_after_pass_approval_rechecks_access(scanner, admin):
    from datetime import datetime, timedelta, timezone

    scanner["reads"] = [read("AP9AX6044")]
    assert complete(admin)["results"][0]["decision"] == "deny"
    start = datetime.now(timezone.utc)
    assert admin.post(BASE + "/passes", json={
        "plate": "AP9AX6044", "valid_from": start.isoformat(),
        "valid_until": (start + timedelta(hours=1)).isoformat(),
    }).status_code == 201
    result = complete(admin)["results"][0]
    assert not result["duplicate"] and result["reason"] == "valid_pass"
    assert admin.get(BASE + "/inside").json()[0]["plate"] == "AP9AX6044"
