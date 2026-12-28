from datetime import datetime, timedelta, timezone

from conftest import ENTRY, ENTRY2, EXIT, SITE

RESIDENT = "TS09AB1234"
VISITOR = "MH12DE1433"


def detect(cv, gate, at, plate=RESIDENT):
    result = cv.post("/detections", json={
        "site_id": SITE, "gate_id": gate, "captured_at": at.isoformat(), "plate": plate,
    })
    assert result.status_code == 200, result.text
    return result.json()


def test_late_camera_records_cannot_rewrite_occupancy(admin, cv):
    now = datetime.now(timezone.utc)
    entry = detect(cv, ENTRY, now - timedelta(minutes=2))
    for gate in (EXIT, ENTRY2, ENTRY):
        late = detect(cv, gate, now - timedelta(minutes=2, seconds=5))
        assert (late["decision"], late["reason"]) == ("ignore", "out_of_order")
        assert "log_id" not in late
    inside = admin.get(f"/sites/{SITE}/inside").json()
    assert [v["id"] for v in inside] == [entry["visit_id"]]

    exit_read = detect(cv, EXIT, now)
    assert detect(cv, ENTRY, now - timedelta(minutes=1))["decision"] == "ignore"
    assert admin.get(f"/sites/{SITE}/inside").json() == []
    assert admin.get(f"/sites/{SITE}/alerts").json() == []
    logs = admin.get(f"/sites/{SITE}/access-logs").json()
    assert [r["id"] for r in logs] == [exit_read["log_id"], entry["log_id"]]


def test_rapid_reentry_after_exit_starts_a_fresh_visit(admin, cv):
    now = datetime.now(timezone.utc)
    first = detect(cv, ENTRY, now - timedelta(seconds=15))
    assert detect(cv, EXIT, now - timedelta(seconds=10))["visit_id"] == first["visit_id"]
    second = detect(cv, ENTRY, now - timedelta(seconds=5))
    assert second["decision"] == "allow" and not second["duplicate"]
    assert second["visit_id"] != first["visit_id"]
    repeat = detect(cv, ENTRY, now)
    assert repeat["duplicate"] and "log_id" not in repeat
    assert repeat["visit_id"] == second["visit_id"]
    assert len(admin.get(f"/sites/{SITE}/access-logs").json()) == 3


def test_revoked_visitor_pass_retains_original_overstay_deadline(admin, cv):
    now = datetime.now(timezone.utc)
    path = f"/sites/{SITE}/passes"
    # An unrelated old pass must not become the deadline after revocation.
    for hours_before in (6, 2):
        start = now - timedelta(hours=hours_before)
        end = start + timedelta(hours=1)
        result = admin.post(path, json={
            "plate": VISITOR, "valid_from": start.isoformat(), "valid_until": end.isoformat(),
        })
        assert result.status_code == 201
    entry = detect(cv, ENTRY, start + timedelta(minutes=10), VISITOR)
    assert entry["decision"] == "allow"
    assert admin.post(f"{path}/{result.json()['id']}/revoke").status_code == 200
    overdue = admin.get(f"/sites/{SITE}/overstays").json()
    assert len(overdue) == 1 and overdue[0]["visit_id"] == entry["visit_id"]
    assert datetime.fromisoformat(overdue[0]["valid_until"]) == end
    assert detect(cv, EXIT, now, VISITOR)["alerts"] == ["overstay"]
    assert admin.get(f"/sites/{SITE}/overstays").json() == []
