"""Tables endpoints (BUSINESS_RULES §2 — derived status)."""

from __future__ import annotations


def test_list_tables_seeded_available(pos_client):
    response = pos_client.get("/api/v1/tables")
    assert response.status_code == 200
    tables = response.json()
    assert len(tables) == 10
    assert {t["number"] for t in tables} == set(range(1, 11))
    assert all(t["status"] == "available" for t in tables)
    assert all(t["active_order_id"] is None for t in tables)


def test_table_detail_and_update(pos_client):
    table = pos_client.get("/api/v1/tables/1").json()
    assert table["number"] == 1

    response = pos_client.put("/api/v1/tables/1", json={"name": "Deraza yonida", "sort": 0})
    assert response.status_code == 200
    assert response.json()["name"] == "Deraza yonida"

    assert pos_client.get("/api/v1/tables/1").json()["name"] == "Deraza yonida"


def test_table_order_history_empty(pos_client):
    body = pos_client.get("/api/v1/tables/1/orders").json()
    assert body == {"items": [], "total": 0}


def test_table_not_found(pos_client):
    response = pos_client.get("/api/v1/tables/999")
    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_table_update_is_audited(pos_client):
    pos_client.put("/api/v1/tables/2", json={"name": "Eshik yonida"})
    entries = pos_client.get("/api/v1/audit", params={"action": "table.updated"}).json()
    assert entries["total"] == 1
    assert entries["items"][0]["entity_type"] == "table"
