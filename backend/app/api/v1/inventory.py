"""Inventory endpoints: levels, movement ledger, supplier purchases, adjustments."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_cafe_owner, require_token
from app.db.session import get_session
from app.models.auth import User
from app.schemas.schemas import (
    PurchaseIn,
    PurchaseOut,
    StockAdjustIn,
    StockLevelOut,
    StockMovementOut,
)
from app.services import audit_service, inventory_service

router = APIRouter(
    prefix="/inventory",
    tags=["inventory"],
    dependencies=[Depends(require_token), Depends(require_cafe_owner)],
)


@router.get("/levels", response_model=list[StockLevelOut])
def levels(session: Session = Depends(get_session)) -> list[StockLevelOut]:
    return inventory_service.list_levels(session)


@router.get("/movements", response_model=list[StockMovementOut])
def movements(
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[StockMovementOut]:
    return inventory_service.list_movements(session, limit=limit)


@router.post("/purchases", response_model=PurchaseOut, status_code=201)
def create_purchase(
    data: PurchaseIn,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> PurchaseOut:
    purchase = inventory_service.create_purchase(session, data, actor=user.username)
    audit_service.record(
        session,
        "inventory.purchase_created",
        entity_type="supplier_purchase",
        entity_id=purchase.id,
        payload={
            "supplier": purchase.supplier,
            "total_minor": purchase.total_minor,
            "lines": len(purchase.items),
        },
        actor=user.username,
    )
    session.flush()
    return purchase


@router.post("/adjustments", response_model=StockMovementOut, status_code=201)
def adjust_stock(
    data: StockAdjustIn,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> StockMovementOut:
    movement = inventory_service.adjust_stock(session, data, actor=user.username)
    audit_service.record(
        session,
        "inventory.adjusted",
        entity_type="product",
        entity_id=data.product_id,
        payload=data.model_dump(mode="json"),
        actor=user.username,
    )
    session.flush()
    return movement
