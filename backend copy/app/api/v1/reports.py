"""Reporting and dashboard endpoints (BUSINESS_RULES §7)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_cafe_owner, require_token
from app.core.time import today_business_date
from app.db.session import get_session
from app.schemas.schemas import (
    CashReportRowOut,
    DashboardOut,
    ProductStatOut,
    ReportSummaryOut,
    StockFlowRowOut,
)
from app.services import report_service

router = APIRouter(
    tags=["reports"],
    dependencies=[Depends(require_token), Depends(require_cafe_owner)],
)


def _range(date_from: str | None, date_to: str | None) -> tuple[str, str]:
    today = today_business_date().isoformat()
    return date_from or today, date_to or (date_from or today)


@router.get("/reports/summary", response_model=ReportSummaryOut)
def summary(
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    session: Session = Depends(get_session),
) -> ReportSummaryOut:
    start, end = _range(date_from, date_to)
    return report_service.summary(session, start, end)


@router.get("/reports/products", response_model=list[ProductStatOut])
def products(
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    session: Session = Depends(get_session),
) -> list[ProductStatOut]:
    start, end = _range(date_from, date_to)
    return report_service.product_stats(session, start, end)


@router.get("/reports/inventory", response_model=list[StockFlowRowOut])
def inventory(
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    session: Session = Depends(get_session),
) -> list[StockFlowRowOut]:
    start, end = _range(date_from, date_to)
    return report_service.inventory_flow(session, start, end)


@router.get("/reports/cash", response_model=list[CashReportRowOut])
def cash(
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    session: Session = Depends(get_session),
) -> list[CashReportRowOut]:
    start, end = _range(date_from, date_to)
    return report_service.cash_report(session, start, end)


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(session: Session = Depends(get_session)) -> DashboardOut:
    return report_service.dashboard(session)
