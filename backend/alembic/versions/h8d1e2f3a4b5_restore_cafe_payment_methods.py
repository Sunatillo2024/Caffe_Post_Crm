"""restore payment methods for cafes emptied by the tenant backfill

`f1a2b3c4d5e6` rebuilt `payment_methods` with a `cafe_id` column and pointed
every existing row at the single approved backfill target (the demo cafe).
Cafes that already existed but were not that target were therefore left with
no payment methods at all: they can open an order, but checkout offers
"Способы оплаты не настроены" and the payment endpoint rejects every attempt.

This repair seeds the standard three methods for every cafe that currently has
none. It is insert-only and idempotent; cafes that already have their own
methods (enabled, disabled or custom) are never touched.

Revision ID: h8d1e2f3a4b5
Revises: g2b3c4d5e6f7
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "h8d1e2f3a4b5"
down_revision = "g2b3c4d5e6f7"
branch_labels = None
depends_on = None

# Same defaults `auth_service.create_cafe` gives a new cafe.
STANDARD_METHODS = (
    ("Naqd", "cash", 1),
    ("Karta", "non_cash", 2),
    ("Pul o'tkazmasi", "non_cash", 3),
)

STORE_NAMES = {name for name, _kind, _sort in STANDARD_METHODS}


def _cafe_ids() -> list[int]:
    bind = op.get_bind()
    return [row[0] for row in bind.execute(sa.text("SELECT id FROM cafes ORDER BY id"))]


def upgrade() -> None:
    bind = op.get_bind()
    insert = sa.text(
        "INSERT INTO payment_methods (cafe_id, name, kind, is_enabled, sort) "
        "VALUES (:cafe_id, :name, :kind, 1, :sort)"
    )
    for cafe_id in _cafe_ids():
        existing = bind.execute(
            sa.text("SELECT COUNT(*) FROM payment_methods WHERE cafe_id = :cafe_id"),
            {"cafe_id": cafe_id},
        ).scalar_one()
        if existing:
            continue
        for name, kind, sort in STANDARD_METHODS:
            bind.execute(
                insert,
                {"cafe_id": cafe_id, "name": name, "kind": kind, "sort": sort},
            )


def downgrade() -> None:
    # Only remove what this repair can have added: a cafe left with exactly the
    # standard trio and no payment history on those methods. Deleting a method
    # that payments reference (or a customised set) would corrupt history.
    bind = op.get_bind()
    for cafe_id in _cafe_ids():
        rows = bind.execute(
            sa.text("SELECT id, name FROM payment_methods WHERE cafe_id = :cafe_id"),
            {"cafe_id": cafe_id},
        ).all()
        if {row[1] for row in rows} != STORE_NAMES:
            continue
        for method_id, _name in rows:
            used = bind.execute(
                sa.text("SELECT COUNT(*) FROM payments WHERE method_id = :method_id"),
                {"method_id": method_id},
            ).scalar_one()
            if used:
                continue
            bind.execute(
                sa.text("DELETE FROM payment_methods WHERE id = :method_id"),
                {"method_id": method_id},
            )
