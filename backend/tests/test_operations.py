from conftest import SITE, ENTRY, EXIT, OTHER_GATE


def test_manual_access(admin, guard, other_admin, resident):
    path = f"/sites/{SITE}"
    gates = guard.get(f"{path}/gates").json()
    assert len(gates) == 3 and all("camera_source" not in g for g in gates)
    assert resident.get(f"{path}/gates").status_code == 403
    url = f"{path}/manual-reads"
    body = {"gate_id": ENTRY, "plate": "ts 09 ab 1234"}
    for account in (resident, other_admin):
        assert account.post(url, json=body).status_code == 403
    assert guard.post(url, json={**body, "gate_id": OTHER_GATE}).status_code == 404
    assert guard.post(url, json=body).json()["decision"] == "allow"
    assert admin.post(url, json=body).json()["duplicate"]
    logs = admin.get(f"{path}/access-logs").json()
    assert len(logs) == 1
    assert logs[0]["operator_email"] == "guard@test.io"
    assert logs[0]["gate_name"] == "Entry 1"
    assert admin.post(url, json={**body, "gate_id": EXIT}).json()["direction"] == "exit"
    assert guard.get(f"{path}/inside").json() == []
    assert guard.post(url, json={"gate_id": ENTRY, "plate": "TS10EF9999"}).json()["decision"] == "deny"
    assert resident.get(f"{path}/traffic").status_code == 403
    days = admin.get(f"{path}/traffic").json()
    assert len(days) == 7
    assert sum(d["entries"] for d in days) == sum(d["exits"] for d in days) == 1
    assert sum(d["denied"] for d in days) == 1


def test_latest_activity_can_show_older_history(cv, admin):
    result = cv.post("/detections", json={
        "site_id": SITE, "gate_id": ENTRY, "plate": "TS09AB1234",
        "captured_at": "2020-01-31T20:00:00Z",
    })
    assert result.status_code == 200
    days = admin.get(f"/sites/{SITE}/traffic?latest=true").json()
    assert days[-1]["day"] == "2020-02-01"
    assert days[-1]["entries"] == days[-1]["allowed"] == 1
    assert sum(d["entries"] for d in admin.get(f"/sites/{SITE}/traffic").json()) == 0
