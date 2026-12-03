"""System endpoints: auth, health, bootstrap, about, shutdown, validation."""

from __future__ import annotations

import pytest

# Origins the packaged desktop shell and the dev server use (see main.CORS_*).
DESKTOP_ORIGINS = [
    "http://tauri.localhost",
    "https://tauri.localhost",
    "tauri://localhost",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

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


@pytest.mark.parametrize("origin", DESKTOP_ORIGINS)
def test_cors_preflight_allows_desktop_origins(anon_client, origin):
    """The webview sends X-CafePOS-Token, so every call is preflighted."""
    response = anon_client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-cafepos-token",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    allowed = response.headers["access-control-allow-headers"].lower()
    assert "x-cafepos-token" in allowed
    assert "content-type" in allowed
    assert "POST" in response.headers["access-control-allow-methods"]
    # No token is needed for the preflight itself.
    assert response.headers.get("access-control-allow-credentials") is None


def test_cors_actual_request_gets_origin_header(client):
    response = client.get("/api/v1/health", headers={"Origin": "http://tauri.localhost"})
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://tauri.localhost"


def test_cors_preflight_answers_private_network(client):
    """Chromium may ask permission to reach 127.0.0.1 from the webview origin."""
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://tauri.localhost",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Private-Network": "true",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-private-network"] == "true"


def test_cors_rejects_foreign_origin(anon_client):
    response = anon_client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-cafepos-token",
        },
    )
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_request_validation_shape(pos_client):
    response = pos_client.post("/api/v1/categories", json={"name": ""})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert body["field_errors"]
    assert body["field_errors"][0]["field"] == "name"
