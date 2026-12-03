"""Operating expense endpoints (BUSINESS_RULES §7 / E1–E3)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_cafe_owner, require_token
from app.db.session import get_session
from app.models.auth import User
from app.schemas.schemas import ExpenseCategoryOut, ExpenseIn, ExpenseOut
from app.services import audit_service, expense_service

router = APIRouter(
    tags=["expenses"],
    dependencies=[Depends(require_token), Depends(require_cafe_owner)],
)


@router.get("/expense-categories", response_model=list[ExpenseCategoryOut])
def list_categories(session: Session = Depends(get_session)) -> list[ExpenseCategoryOut]:
    return expense_service.list_categories(session)


@router.get("/expenses", response_model=list[ExpenseOut])
def list_expenses(
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[ExpenseOut]:
    return expense_service.list_expenses(
        session, date_from=date_from, date_to=date_to, limit=limit
    )


@router.post("/expenses", response_model=ExpenseOut, status_code=201)
def create_expense(
    data: ExpenseIn,
    session: Session = Depends(get_session),
    user: User = Depends(require_cafe_owner),
) -> ExpenseOut:
    expense = expense_service.create_expense(session, data, actor=user.username)
    audit_service.record(
        session,
        "expense.created",
        entity_type="expense",
        entity_id=expense.id,
        payload={
            "category_id": expense.category_id,
            "amount_minor": expense.amount_minor,
            "method": expense.method,
        },
        actor=user.username,
    )
    session.flush()
    return expense
