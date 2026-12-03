"""Import every model module so SQLAlchemy mappers register (used by Alembic)."""

from app.models import (
    auth,
    cash,
    catalog,
    expenses,
    orders,
    payments,
    purchases,
    stock,
    system,
    tables,
    telegram,
)

__all__ = [
    "auth",
    "cash",
    "catalog",
    "expenses",
    "orders",
    "payments",
    "purchases",
    "stock",
    "system",
    "tables",
    "telegram",
]
