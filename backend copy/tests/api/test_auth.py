"""Auth & RBAC tests: PIN login, roles, isolation, logout, expiry."""

from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.time import iso, now_local
from app.db import session as db_session
from app.models.auth import AuthSession

LOGIN = "/api/v1/auth/login"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def login(client, pin: str) -> dict:
    response = client.post(LOGIN, json={"pin": pin})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture()
def admin_token(client) -> str:
    return login(client, "0000")["access_token"]


@pytest.fixture()
def owner_token(client) -> str:
    return login(client, "1010")["access_token"]


# ---------------- Login ----------------


def test_admin_login_returns_admin_role(client):
    body = login(client, "0000")
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["expires_at"]
    assert body["user"]["role"] == "admin"
    assert body["user"]["cafe_id"] is None
    assert "pin_hash" not in body["user"]

    me = client.get("/api/v1/auth/me", headers=bearer(body["access_token"]))
    assert me.status_code == 200
    assert me.json()["username"] == "admin"


def test_owner_login_returns_cafe_binding(client):
    body = login(client, "1010")
    assert body["user"]["role"] == "cafe_owner"
    assert body["user"]["cafe_id"] == 1


def test_incorrect_pin_is_rejected(client):
    response = client.post(LOGIN, json={"pin": "9999"})
    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_PIN"


def test_malformed_pin_is_rejected(client):
    for bad in ["12", "12345", "abcd"]:
        response = client.post(LOGIN, json={"pin": bad})
        assert response.status_code == 422, bad


def test_login_requires_launch_token(anon_client):
    response = anon_client.post(LOGIN, json={"pin": "0000"})
    assert response.status_code == 401


def test_inactive_user_is_rejected(client, admin_token):
    users = client.get("/api/v1/admin/users", headers=bearer(admin_token)).json()
    owner = next(u for u in users if u["username"] == "owner")

    patched = client.patch(
        f"/api/v1/admin/users/{owner['id']}",
        json={"is_active": False},
        headers=bearer(admin_token),
    )
    assert patched.status_code == 200

    # An inactive account must look exactly like an unknown PIN (no enumeration).
    response = client.post(LOGIN, json={"pin": "1010"})
    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_PIN"


# ---------------- RBAC ----------------


def test_admin_routes_forbid_owner(client, owner_token):
    for path in ["/api/v1/admin/stats", "/api/v1/admin/cafes", "/api/v1/admin/users"]:
        response = client.get(path, headers=bearer(owner_token))
        assert response.status_code == 403, path
        assert response.json()["code"] == "FORBIDDEN"


def test_owner_routes_forbid_admin(client, admin_token):
    for path in ["/api/v1/owner/dashboard", "/api/v1/owner/cafe"]:
        response = client.get(path, headers=bearer(admin_token))
        assert response.status_code == 403, path


def test_routes_require_session(client):
    # Launch token present, but no session token.
    assert client.get("/api/v1/admin/stats").status_code == 401
    assert client.get("/api/v1/owner/dashboard").status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401


def test_session_does_not_grant_launch_token_bypass(anon_client):
    # A session token alone is not enough: the transport token is still required.
    assert anon_client.get("/api/v1/tables", headers=bearer("anything")).status_code == 401


# ---------------- Cross-cafe isolation ----------------


def test_cross_cafe_isolation(client, admin_token):
    created = client.post(
        "/api/v1/admin/cafes",
        json={
            "name": "Ikkinchi choyxona",
            "address": "Chuy 12",
            "owner_username": "owner2",
            "owner_pin": "2020",
        },
        headers=bearer(admin_token),
    )
    assert created.status_code == 201, created.text
    cafe2 = created.json()
    assert cafe2["owner_username"] == "owner2"

    owner2 = login(client, "2020")
    assert owner2["user"]["cafe_id"] == cafe2["id"]

    dash2 = client.get("/api/v1/owner/dashboard", headers=bearer(owner2["access_token"]))
    assert dash2.status_code == 200
    assert dash2.json()["cafe"]["id"] == cafe2["id"]
    assert dash2.json()["cafe"]["name"] == "Ikkinchi choyxona"

    # The first owner still sees only the first cafe.
    owner1 = login(client, "1010")
    dash1 = client.get("/api/v1/owner/dashboard", headers=bearer(owner1["access_token"]))
    assert dash1.json()["cafe"]["id"] == 1
    assert dash1.json()["cafe"]["name"] != "Ikkinchi choyxona"

    # An owner cannot reach the admin surface that could read other cafes.
    assert client.get("/api/v1/admin/cafes", headers=bearer(owner2["access_token"])).status_code == 403

    # The admin sees both cafes.
    cafes = client.get("/api/v1/admin/cafes", headers=bearer(admin_token)).json()
    assert {c["id"] for c in cafes} >= {1, cafe2["id"]}


def test_create_cafe_is_atomic_on_duplicate_owner(client, admin_token):
    response = client.post(
        "/api/v1/admin/cafes",
        json={
            "name": "Uchinchi",
            "address": "",
            "owner_username": "owner",  # already taken by the seed owner
            "owner_pin": "3030",
        },
        headers=bearer(admin_token),
    )
    assert response.status_code == 409
    assert response.json()["code"] == "DUPLICATE_USERNAME"

    cafes = client.get("/api/v1/admin/cafes", headers=bearer(admin_token)).json()
    assert all(c["name"] != "Uchinchi" for c in cafes)


# ---------------- Sessions ----------------


def test_logout_revokes_session(client):
    token = login(client, "1010")["access_token"]
    assert client.get("/api/v1/auth/me", headers=bearer(token)).status_code == 200

    logout = client.post("/api/v1/auth/logout", headers=bearer(token))
    assert logout.status_code == 200
    assert logout.json() == {"ok": True}

    assert client.get("/api/v1/auth/me", headers=bearer(token)).status_code == 401


def test_token_expiration(client):
    token = login(client, "1010")["access_token"]

    with db_session.SessionLocal() as session:
        row = session.scalar(select(AuthSession).order_by(AuthSession.id.desc()))
        assert row is not None
        row.expires_at = iso(now_local() - timedelta(minutes=1))
        session.commit()

    response = client.get("/api/v1/auth/me", headers=bearer(token))
    assert response.status_code == 401
    assert response.json()["code"] == "TOKEN_EXPIRED"


def test_admin_stats_and_user_creation(client, admin_token):
    stats = client.get("/api/v1/admin/stats", headers=bearer(admin_token)).json()
    assert stats["total_cafes"] == 1
    assert stats["active_cafes"] == 1
    assert stats["total_owners"] == 1
    assert stats["total_revenue_minor"] == 0

    created = client.post(
        "/api/v1/admin/owners",
        json={"username": "owner3", "pin": "4040", "cafe_id": 1},
        headers=bearer(admin_token),
    )
    assert created.status_code == 201
    assert created.json()["role"] == "cafe_owner"
    assert created.json()["cafe_id"] == 1

    assert login(client, "4040")["user"]["username"] == "owner3"
