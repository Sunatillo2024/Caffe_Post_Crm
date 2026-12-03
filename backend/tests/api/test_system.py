"""System endpoints: auth, health, bootstrap, about, shutdown, validation."""

from __future__ import annotations


def test_health_requires_token(anon_client):
    response = anon_client.get("/api/v1/health")
    assert response.status_code == 401
    body = response.json()
    assert body["code"] == "UNAUTHORIZED"


def test_health_with_token(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"]
    assert body["schema_version"]
    assert body["data_dir"]


def test_bootstrap_seeded_state(pos_client):
    response = pos_client.get("/api/v1/bootstrap")
    assert response.status_code == 200
    body = response.json()
    assert len(body["tables"]) == 10
    assert len(body["categories"]) == 5
    assert len(body["payment_methods"]) == 3
    assert body["current_shift"] is None
    assert body["today"]["gross_sales_minor"] == 0
    assert body["today"]["net_sales_minor"] == 0
    assert "telegram" not in body["settings"]
    assert "pin_hash" not in body["settings"]["pos"]
    assert body["settings"]["pos"]["pin_set"] is False


def test_about(client):
    body = client.get("/api/v1/about").json()
    assert body["version"]
    assert body["schema_version"]
    assert body["db_path"].endswith("cafepos.db")
    assert body["backup_dir"]


def test_shutdown_sets_flag(client):
    assert client.post("/api/v1/shutdown").json() == {"ok": True}
    assert client.app.state.shutdown_requested is True


def test_request_validation_shape(pos_client):
    response = pos_client.post("/api/v1/categories", json={"name": ""})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["field_errors"]
    assert body["field_errors"][0]["field"] == "name"
