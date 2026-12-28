from conftest import SITE, OTHER_SITE


def test_edit_vehicle(admin, guard, other_admin):
    path = f"/sites/{SITE}/vehicles"
    vehicle = admin.get(path).json()[0]
    url = f"{path}/{vehicle['id']}"
    body = {"plate": "ts 99 aa 1234", "role": "blacklisted", "owner_name": "Updated"}
    assert guard.c.put(url, headers=guard.h, json=body).status_code == 403
    assert other_admin.c.put(url.replace(SITE, OTHER_SITE), headers=other_admin.h, json=body).status_code == 404
    assert admin.c.put(url, headers=admin.h, json={**body, "plate": "TS10EF9999"}).status_code == 409
    result = admin.c.put(url, headers=admin.h, json=body)
    assert result.status_code == 200
    assert result.json()["plate"] == "TS99AA1234"
    assert result.json()["role"] == "blacklisted"
