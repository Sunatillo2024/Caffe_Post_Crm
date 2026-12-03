"""Operating expenses (BUSINESS_RULES §7 / E1–E3).

Only operating expenses live here; supplier purchases are inventory, never an
expense. A cash expense also writes a negative row to the cash ledger.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core import tenant
from app.core.errors import ValidationError
from app.core.time import iso, now_local
from app.models.cash import MOVE_EXPENSE, CashMovement
from app.models.expenses import EXPENSE_METHOD_CASH, Expense, ExpenseCategory
from app.schemas.schemas import ExpenseIn, ExpenseOut
from app.services import cash_service


def list_categories(session: Session) -> list[ExpenseCategory]:
    stmt = tenant.scoped(
        session,
        select(ExpenseCategory).where(ExpenseCategory.is_archived == 0),
        ExpenseCategory,
    ).order_by(ExpenseCategory.sort, ExpenseCategory.id)
    return list(session.scalars(stmt))


def expense_out(expense: Expense) -> ExpenseOut:
    return ExpenseOut(
        id=expense.id,
        category_id=expense.category_id,
        category_name=expense.category.name if expense.category else "—",
        amount_minor=expense.amount_minor,
        paid_at=expense.paid_at,
        description=expense.description,
        method=expense.method,
        created_at=expense.created_at,
    )


def list_expenses(
    session: Session,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    limit: int = 100,
) -> list[ExpenseOut]:
    stmt = tenant.scoped(
        session,
        select(Expense).options(joinedload(Expense.category)),
        Expense,
    ).order_by(Expense.id.desc()).limit(limit)
    if date_from:
        stmt = stmt.where(Expense.paid_at >= date_from)
    if date_to:
        stmt = stmt.where(Expense.paid_at <= f"{date_to}T23:59:59+06:00")
    return [expense_out(e) for e in session.scalars(stmt)]


def create_expense(session: Session, data: ExpenseIn, actor: str = "cashier") -> ExpenseOut:
    category = tenant.get_scoped_or_none(session, ExpenseCategory, data.category_id)
    if category is None or category.is_archived:
        raise ValidationError(
            "Категория расходов не найдена",
            [{"field": "category_id", "message": "категория не существует"}],
        )
    now = iso(now_local())
    expense = Expense(
        cafe_id=category.cafe_id,
        uuid=str(uuid.uuid4()),
        category_id=category.id,
        amount_minor=data.amount_minor,
        paid_at=data.paid_at or now,
        description=data.description,
        method=data.method,
        shift_id=None,
        created_at=now,
    )
    session.add(expense)
    session.flush()

    if data.method == EXPENSE_METHOD_CASH:
        shift = cash_service.require_open_shift(session)
        expense.shift_id = shift.id
        session.add(
            CashMovement(
                cafe_id=shift.cafe_id,
                shift_id=shift.id,
                type=MOVE_EXPENSE,
                amount_minor=-expense.amount_minor,
                expense_id=expense.id,
                reason=expense.description or category.name,
                created_at=now,
                created_by=actor,
            )
        )
        session.flush()

    expense.category = category
    return expense_out(expense)
