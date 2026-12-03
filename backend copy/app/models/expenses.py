"""Expenses (DATABASE_SCHEMA §2.6). Inventory purchases are NOT expenses."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

EXPENSE_METHOD_CASH = "cash"
EXPENSE_METHOD_CARD = "card"
EXPENSE_METHOD_OTHER = "other"


class ExpenseCategory(Base):
    __tablename__ = "expense_categories"
    __table_args__ = (
        UniqueConstraint("cafe_id", "name", name="uq_expense_categories_cafe_name"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_expense_categories_cafe_id_cafes"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_archived: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Expense(Base):
    __tablename__ = "expenses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_expenses_cafe_id_cafes"), nullable=False, index=True
    )
    uuid: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("expense_categories.id"), nullable=False)
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    paid_at: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    method: Mapped[str] = mapped_column(String(16), nullable=False, default=EXPENSE_METHOD_CASH)
    shift_id: Mapped[int | None] = mapped_column(ForeignKey("cash_shifts.id"), nullable=True)
    reversed_of: Mapped[int | None] = mapped_column(ForeignKey("expenses.id"), nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)

    category: Mapped[ExpenseCategory] = relationship()
