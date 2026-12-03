"""System endpoints: health, shutdown, bootstrap, about, audit (API_CONTRACT §2.1)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.api.deps import require_cafe_owner, require_token
from app.core import tenant
from app.core.time import iso, now_local, today_business_date
from app.db.migrations import schema_version
from app.db.session import get_session
from app.models.auth import User
from app.models.payments import PaymentMethod
from app.schemas.schemas import AboutOut, AuditPage, BootstrapOut, HealthOut
from app.services import (
    audit_service,
    cash_service,
    report_service,
    settings_service,
    table_service,
)

router = APIRouter(tags=["system"], dependencies=[Depends(require_token)])


@router.get("/health", response_model=HealthOut)
def health(session: Session = Depends(get_session)) -> HealthOut:
    return HealthOut(
        status="ok",
        version=config.APP_VERSION,
        schema_version=schema_version(session),
        data_dir=str(config.settings.data_dir),
        time=iso(now_local()),
    )


@router.post("/shutdown")
def shutdown(request: Request) -> dict[str, bool]:
    """Ask the sidecar to stop cleanly (used by the Tauri shell on exit)."""
    request.app.state.shutdown_requested = True
    server = getattr(request.app.state, "server", None)
    if server is not None:
        # Uvicorn polls `should_exit`, finishes the request and closes
        # SQLite/WAL before returning from `server.run()`.
        server.should_exit = True
    return {"ok": True}


@router.get("/bootstrap", response_model=BootstrapOut)
def bootstrap(
    session: Session = Depends(get_session),
    _user: User = Depends(require_cafe_owner),
) -> BootstrapOut:
    methods = list(
        session.scalars(
            tenant.scoped(
                session, select(PaymentMethod), PaymentMethod
            ).order_by(PaymentMethod.sort, PaymentMethod.id)
        )
    )
    shift = cash_service.get_open_shift(session)
    totals = report_service.daily_totals(session, today_business_date())
    return BootstrapOut(
        version=config.APP_VERSION,
        tables=table_service.list_tables(session),
        categories=_active_categories(session),
        payment_methods=[
            {"id": m.id, "name": m.name, "kind": m.kind, "sort": m.sort} for m in methods
        ],
        current_shift=cash_service.shift_out(shift) if shift else None,
        today=totals.model_dump(mode="json"),
        settings=settings_service.get_all_public(session),
    )


def _active_categories(session: Session):
    from app.models.catalog import ProductCategory

    rows = list(
        session.scalars(
            tenant.scoped(
                session,
                select(ProductCategory).where(ProductCategory.is_archived == 0),
                ProductCategory,
            ).order_by(ProductCategory.sort, ProductCategory.id)
        )
    )
    return [
        {"id": r.id, "name": r.name, "sort": r.sort, "is_archived": bool(r.is_archived)}
        for r in rows
    ]


@router.get("/about", response_model=AboutOut)
def about(session: Session = Depends(get_session)) -> AboutOut:
    return AboutOut(
        version=config.APP_VERSION,
        schema_version=schema_version(session),
        data_dir=str(config.settings.data_dir),
        log_dir=str(config.settings.log_dir),
        db_path=str(config.settings.db_path),
        backup_dir=str(config.settings.backup_dir),
    )


@router.get("/audit", response_model=AuditPage)
def audit(
    entity_type: str | None = None,
    action: str | None = None,
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
    _user: User = Depends(require_cafe_owner),
) -> AuditPage:
    rows, total = audit_service.list_entries(
        session,
        entity_type=entity_type,
        action=action,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )
    return AuditPage(items=rows, total=total)
