"""Settings endpoints (API_CONTRACT §2.11) — secrets are write-only."""

from __future__ import annotations


def test_get_and_merge_section(pos_client):
    cafe = pos_client.get("/api/v1/settings/cafe").json()
    assert cafe["name"] == "Choyxona"

    updated = pos_client.put(
        "/api/v1/settings/cafe", json={"values": {"name": "Nur", "phone": "+996555000111"}}
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Nur"
    assert updated.json()["phone"] == "+996555000111"
    # partial update keeps untouched keys
    assert updated.json()["address"] == ""
    assert pos_client.get("/api/v1/settings/cafe").json()["name"] == "Nur"


def test_unknown_section(pos_client):
    assert pos_client.get("/api/v1/settings/nope").status_code == 404
    assert pos_client.get("/api/v1/settings/telegram").status_code == 404  # Phase 7


def test_pin_is_hashed_and_redacted(pos_client):
    response = pos_client.put("/api/v1/settings/pos", json={"values": {"pin": "1234"}})
    assert response.status_code == 200
    body = response.json()
    assert body["pin_set"] is True
    assert "pin_hash" not in body
    assert "pin" not in body  # raw pin never echoed

    fetched = pos_client.get("/api/v1/settings/pos").json()
    assert fetched["pin_set"] is True
    assert "pin_hash" not in fetched

    cleared = pos_client.put("/api/v1/settings/pos", json={"values": {"pin": ""}})
    assert cleared.json()["pin_set"] is False


def test_settings_mutation_audited_without_pin(pos_client):
    pos_client.put("/api/v1/settings/pos", json={"values": {"pin": "9876", "allow_negative_stock": True}})
    entries = pos_client.get("/api/v1/audit", params={"action": "settings.pos.changed"}).json()
    assert entries["total"] == 1
    payload = entries["items"][0]["payload_json"]
    assert "9876" not in payload
    assert "allow_negative_stock" in payload
