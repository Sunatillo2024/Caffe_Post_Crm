"""Server-side RBAC matrix: only admin and cafe_owner exist (D-036)."""

from __future__ import annotations

from sqlalchemy import select

from app.db import session as db_session
from app.models.auth import User

LOGIN = "/api/v1/auth/login"


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def login(client, pin: str) -> dict:
    response = client.post(LOGIN, json={"pin": pin})
    assert response.status_code == 200, response.text
    return response.json()


def test_print_and_refund_surfaces_reject_admin(client):
    admin = login(client, "0000")["access_token"]
    for path in [
        "/api/v1/print/test",
        "/api/v1/print/jobs",
        "/api/v1/print/printers",
        "/api/v1/payments",
    ]:
        response = (
            client.get(path, headers=bearer(admin))
            if path.endswith(("jobs", "payments", "printers"))
            else client.post(path, headers=bearer(admin))
        )
        assert response.status_code == 403, path
        assert response.json()["code"] == "FORBIDDEN"

    refund = client.post(
        "/api/v1/orders/1/refunds",
        json={"uuid": "rbac-refund", "reason": "x", "amount_minor": 100},
        headers=bearer(admin),
    )
    assert refund.status_code == 403


def test_owner_cannot_use_admin_surface(client):
    owner = login(client, "1010")["access_token"]
    for path in [
        "/api/v1/admin/stats",
        "/api/v1/admin/cafes",
        "/api/v1/admin/users",
    ]:
        response = client.get(path, headers=bearer(owner))
        assert response.status_code == 403, path


def test_deactivated_user_session_is_revoked(client):
    admin = login(client, "0000")["access_token"]
    owner = login(client, "1010")

    # The existing session works before deactivation.
    assert client.get("/api/v1/owner/dashboard", headers=bearer(owner["access_token"])).status_code == 200

    users = client.get("/api/v1/admin/users", headers=bearer(admin)).json()
    row = next(u for u in users if u["username"] == "owner")
    patched = client.patch(
        f"/api/v1/admin/users/{row['id']}",
        json={"is_active": False},
        headers=bearer(admin),
    )
    assert patched.status_code == 200

    response = client.get("/api/v1/owner/dashboard", headers=bearer(owner["access_token"]))
    assert response.status_code == 401


def test_cashier_role_has_no_surface(client):
    # D-036: the only roles are admin and cafe_owner. If a stray role value
    # exists in the database, it must not authorize any surface.
    with db_session.SessionLocal() as session:
        owner = session.scalar(select(User).where(User.username == "owner"))
        assert owner is not None
        owner.role = "cashier"
        session.commit()

    response = client.post(LOGIN, json={"pin": "1010"})
    if response.status_code == 200:
        token = response.json()["access_token"]
        assert client.get("/api/v1/tables", headers=bearer(token)).status_code == 403
        assert client.get("/api/v1/admin/stats", headers=bearer(token)).status_code == 403
    else:
        assert response.status_code == 401
        assert response.json()["code"] == "INVALID_PIN"
