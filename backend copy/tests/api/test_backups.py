"""Backup & restore endpoints (BUSINESS_RULES B1–B5)."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import func, select

from app.config import settings
from app.db.session import SessionLocal
from app.models.system import AuditLog


def _audit_count(action: str) -> int:
    with SessionLocal() as session:
        return int(
            session.scalar(
                select(func.count(AuditLog.id)).where(AuditLog.action == action)
            )
            or 0
        )


def _as_admin(client) -> str:
    """Switch the client to an admin session; return the owner token."""
    owner = client.headers["Authorization"]
    login = client.post("/api/v1/auth/login", json={"pin": "0000"})
    assert login.status_code == 200, login.text
    client.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
    return owner


def _as_token(client, token: str) -> None:
    client.headers["Authorization"] = token


def test_create_list_and_verify_backup(pos_client):
    owner = _as_admin(pos_client)
    response = pos_client.post("/api/v1/backups")
    assert response.status_code == 201
    info = response.json()
    assert info["kind"] == "manual"
    assert info["name"].startswith("cafepos-")
    assert info["sha256"]
    assert (settings.backup_dir / info["name"]).exists()
    assert (settings.backup_dir / f"{info['name']}.json").exists()

    listed = pos_client.get("/api/v1/backups").json()
    assert [b["name"] for b in listed] == [info["name"]]

    _as_token(pos_client, owner)
    assert _audit_count("backup.created") == 1


def test_backups_are_admin_only(pos_client):
    assert pos_client.get("/api/v1/backups").status_code == 403
    assert pos_client.post("/api/v1/backups").status_code == 403


def test_restore_reverts_data(pos_client):
    owner = _as_admin(pos_client)
    pos_client.post("/api/v1/backups")
    _as_token(pos_client, owner)
    pos_client.post("/api/v1/categories", json={"name": "RestoreMe"})
    assert "RestoreMe" in {c["name"] for c in pos_client.get("/api/v1/categories").json()}

    _as_admin(pos_client)
    name = pos_client.get("/api/v1/backups").json()[0]["name"]
    restored = pos_client.post(f"/api/v1/backups/{name}/restore")
    assert restored.status_code == 200
    assert restored.json() == {"ok": True}

    _as_token(pos_client, owner)
    names = {c["name"] for c in pos_client.get("/api/v1/categories").json()}
    assert "RestoreMe" not in names
    assert "Choylar" in names
    pre_restore = list(Path(settings.data_dir).glob("cafepos.pre-restore-*.db"))
    assert pre_restore

    assert _audit_count("backup.restored") == 1


def test_restore_refused_while_shift_open(pos_client):
    owner = _as_admin(pos_client)
    pos_client.post("/api/v1/backups")
    name = pos_client.get("/api/v1/backups").json()[0]["name"]
    _as_token(pos_client, owner)
    pos_client.post("/api/v1/cash-shifts/open", json={"opening_balance_minor": 0})

    _as_admin(pos_client)
    response = pos_client.post(f"/api/v1/backups/{name}/restore")
    assert response.status_code == 409
    assert response.json()["code"] == "SHIFT_OPEN"


def test_restore_unknown_backup(pos_client):
    _as_admin(pos_client)
    response = pos_client.post("/api/v1/backups/cafepos-19700101-000000.db/restore")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"
