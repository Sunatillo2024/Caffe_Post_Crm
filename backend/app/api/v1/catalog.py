"""Catalog & recipes endpoints (API_CONTRACT §2.5)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import require_cafe_owner, require_token
from app.db.session import get_session
from app.models.auth import User
from app.schemas.schemas import (
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    ProductCreate,
    ProductOut,
    ProductUpdate,
    RecipeItemIn,
    RecipeOut,
    StockMode,
)
from app.services import audit_service, catalog_service, image_service

router = APIRouter(
    tags=["catalog"],
    dependencies=[Depends(require_token), Depends(require_cafe_owner)],
)


# ---------------- Categories ----------------


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(
    include_archived: bool = False, session: Session = Depends(get_session)
) -> list[CategoryOut]:
    return catalog_service.list_categories(session, include_archived=include_archived)


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(
    data: CategoryCreate,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> CategoryOut:
    category = catalog_service.create_category(session, data)
    audit_service.record(
        session,
        "category.created",
        entity_type="category",
        entity_id=category.id,
        actor=user.username,
    )
    session.flush()
    return category


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(
    category_id: int,
    data: CategoryUpdate,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> CategoryOut:
    category = catalog_service.update_category(session, category_id, data)
    audit_service.record(
        session,
        "category.updated",
        entity_type="category",
        entity_id=category.id,
        payload=data.model_dump(exclude_unset=True, mode="json"),
        actor=user.username,
    )
    session.flush()
    return category


# ---------------- Products ----------------


@router.get("/products", response_model=list[ProductOut])
def list_products(
    category_id: int | None = None,
    available_only: bool = False,
    include_archived: bool = False,
    q: str | None = None,
    stock_mode: StockMode | None = None,
    low_stock: bool = False,
    session: Session = Depends(get_session),
) -> list[ProductOut]:
    return catalog_service.list_products(
        session,
        category_id=category_id,
        available_only=available_only,
        include_archived=include_archived,
        q=q,
        stock_mode=stock_mode,
        low_stock=low_stock,
    )


@router.post("/products", response_model=ProductOut, status_code=201)
def create_product(
    data: ProductCreate,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> ProductOut:
    product = catalog_service.create_product(session, data)
    audit_service.record(
        session,
        "product.created",
        entity_type="product",
        entity_id=product.id,
        actor=user.username,
    )
    session.flush()
    return product


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int, session: Session = Depends(get_session)) -> ProductOut:
    return catalog_service.get_product(session, product_id)


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int,
    data: ProductUpdate,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> ProductOut:
    product = catalog_service.update_product(session, product_id, data)
    audit_service.record(
        session,
        "product.updated",
        entity_type="product",
        entity_id=product.id,
        payload=data.model_dump(exclude_unset=True, mode="json"),
        actor=user.username,
    )
    session.flush()
    return product


# ---------------- Product images ----------------


@router.post("/products/{product_id}/image", response_model=ProductOut)
async def upload_product_image(
    product_id: int,
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> ProductOut:
    # Read at most one byte over the cap so an oversized upload is rejected
    # without buffering an unbounded file in memory.
    data = await file.read(image_service.MAX_IMAGE_BYTES + 1)
    product = image_service.save_product_image(session, product_id, data)
    audit_service.record(
        session,
        "product.image.updated",
        entity_type="product",
        entity_id=product.id,
        actor=user.username,
    )
    session.flush()
    return product


@router.delete("/products/{product_id}/image", response_model=ProductOut)
def delete_product_image(
    product_id: int,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> ProductOut:
    product = image_service.remove_product_image(session, product_id)
    audit_service.record(
        session,
        "product.image.removed",
        entity_type="product",
        entity_id=product.id,
        actor=user.username,
    )
    session.flush()
    return product


# ---------------- Recipes ----------------


@router.get("/products/{product_id}/recipe", response_model=RecipeOut)
def get_recipe(product_id: int, session: Session = Depends(get_session)) -> RecipeOut:
    items, cost = catalog_service.get_recipe(session, product_id)
    return RecipeOut(
        items=[RecipeItemIn(ingredient_id=i.ingredient_id, qty_milli=i.qty_milli) for i in items],
        recipe_cost_minor=cost,
    )


@router.put("/products/{product_id}/recipe", response_model=RecipeOut)
def set_recipe(
    product_id: int,
    items: list[RecipeItemIn],
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> RecipeOut:
    stored, cost = catalog_service.set_recipe(session, product_id, items)
    audit_service.record(
        session,
        "recipe.updated",
        entity_type="product",
        entity_id=product_id,
        payload={"items": [i.model_dump(mode="json") for i in items], "cost_minor": cost},
        actor=user.username,
    )
    session.flush()
    return RecipeOut(
        items=[RecipeItemIn(ingredient_id=i.ingredient_id, qty_milli=i.qty_milli) for i in stored],
        recipe_cost_minor=cost,
    )
