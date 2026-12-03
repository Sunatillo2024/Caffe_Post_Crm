"""Catalog, product and recipe endpoints (API_CONTRACT §2.5)."""

from __future__ import annotations


def test_category_crud_and_duplicate(pos_client):
    created = pos_client.post("/api/v1/categories", json={"name": "Yangi", "sort": 9})
    assert created.status_code == 201
    category = created.json()
    assert category["name"] == "Yangi"
    assert category["is_archived"] is False

    duplicate = pos_client.post("/api/v1/categories", json={"name": "Yangi"})
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "DUPLICATE_CATEGORY"

    renamed = pos_client.patch(f"/api/v1/categories/{category['id']}", json={"name": "Yangilandi"})
    assert renamed.status_code == 200
    assert renamed.json()["name"] == "Yangilandi"

    archived = pos_client.patch(f"/api/v1/categories/{category['id']}", json={"is_archived": True})
    assert archived.json()["is_archived"] is True
    public = pos_client.get("/api/v1/categories").json()
    assert category["id"] not in {c["id"] for c in public}
    everyone = pos_client.get("/api/v1/categories", params={"include_archived": True}).json()
    assert category["id"] in {c["id"] for c in everyone}


def test_product_create_validation_and_filters(pos_client, product_factory):
    category = pos_client.post("/api/v1/categories", json={"name": "Ichimliklar2"}).json()
    product = product_factory(
        "Limon choy",
        category_id=category["id"],
        selling_price_minor=1500,
        stock_mode="simple",
        min_stock_milli=5000,
    )
    assert product["selling_price_minor"] == 1500
    assert product["stock_mode"] == "simple"

    negative = pos_client.post("/api/v1/products", json={"name": "X", "selling_price_minor": -1})
    assert negative.status_code == 422
    assert negative.json()["code"] == "VALIDATION_ERROR"

    bad_category = pos_client.post(
        "/api/v1/products",
        json={"name": "Y", "selling_price_minor": 100, "category_id": 9999},
    )
    assert bad_category.status_code == 422
    assert bad_category.json()["field_errors"][0]["field"] == "category_id"

    duplicate = pos_client.post(
        "/api/v1/products", json={"name": "Limon choy", "selling_price_minor": 100}
    )
    assert duplicate.status_code == 409

    found = pos_client.get("/api/v1/products", params={"q": "limon"}).json()
    assert [p["id"] for p in found] == [product["id"]]
    by_mode = pos_client.get("/api/v1/products", params={"stock_mode": "simple"}).json()
    assert product["id"] in {p["id"] for p in by_mode}
    low = pos_client.get("/api/v1/products", params={"low_stock": True}).json()
    assert product["id"] in {p["id"] for p in low}


def test_product_update_and_archive(pos_client, product_factory):
    product = product_factory("Tort")
    updated = pos_client.patch(
        f"/api/v1/products/{product['id']}",
        json={"selling_price_minor": 2500, "is_available": False},
    )
    assert updated.status_code == 200
    assert updated.json()["selling_price_minor"] == 2500
    assert updated.json()["is_available"] is False

    pos_client.patch(f"/api/v1/products/{product['id']}", json={"is_archived": True})
    assert product["id"] not in {p["id"] for p in pos_client.get("/api/v1/products").json()}
    assert pos_client.get(f"/api/v1/products/{product['id']}").status_code == 404


def test_recipe_cost_and_replace(pos_client, product_factory):
    ingredient = product_factory("Un", stock_mode="simple", cost_price_minor=250, unit="kg")
    drink = product_factory("Kofe", stock_mode="recipe")

    response = pos_client.put(
        f"/api/v1/products/{drink['id']}/recipe",
        json=[{"ingredient_id": ingredient["id"], "qty_milli": 250}],
    )
    assert response.status_code == 200
    body = response.json()
    assert body["items"] == [{"ingredient_id": ingredient["id"], "qty_milli": 250}]
    # 0.25 kg × 2.50 KGS = 0.625 KGS → 63 tyiyn (HALF_UP)
    assert body["recipe_cost_minor"] == 63

    removed = pos_client.put(f"/api/v1/products/{drink['id']}/recipe", json=[])
    assert removed.status_code == 200
    assert removed.json()["items"] == []


def test_recipe_requires_simple_ingredient(pos_client, product_factory):
    plain = product_factory("Salat", stock_mode="none")
    drink = product_factory("Choy", stock_mode="recipe")
    response = pos_client.put(
        f"/api/v1/products/{drink['id']}/recipe",
        json=[{"ingredient_id": plain["id"], "qty_milli": 100}],
    )
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"


def test_catalog_mutations_are_audited(pos_client):
    pos_client.post("/api/v1/categories", json={"name": "Audit"})
    entries = pos_client.get("/api/v1/audit", params={"action": "category.created"}).json()
    assert entries["total"] == 1
