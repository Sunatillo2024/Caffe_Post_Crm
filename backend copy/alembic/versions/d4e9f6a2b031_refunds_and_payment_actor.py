"""refunds: payment link, shift/business date, receipt, actor, restock

Refunds existed as a table but were unused. Supporting auditable refunds needs
the shift/business date for cash reconciliation, an optional payment link to
know the original method, a receipt number for the refund slip, the acting user
and a restock flag. Payments also gain `created_by` so payment history can show
the cashier.

All columns are additive and nullable (except a defaulted integer), so existing
data is preserved.

Revision ID: d4e9f6a2b031
Revises: c3d8e5f1a920
Create Date: 2026-12-02
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "d4e9f6a2b031"
down_revision = "c3d8e5f1a920"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("payments") as batch:
        batch.add_column(sa.Column("created_by", sa.String(length=32), nullable=True))

    with op.batch_alter_table("refunds") as batch:
        batch.add_column(sa.Column("payment_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("shift_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("restock", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("receipt_number", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("business_date", sa.String(length=10), nullable=True))
        batch.add_column(sa.Column("created_by", sa.String(length=32), nullable=True))
        batch.create_index("ix_refunds_order", ["order_id"])
        batch.create_index("ix_refunds_business_date", ["business_date"])


def downgrade() -> None:
    with op.batch_alter_table("refunds") as batch:
        batch.drop_index("ix_refunds_business_date")
        batch.drop_index("ix_refunds_order")
        batch.drop_column("created_by")
        batch.drop_column("business_date")
        batch.drop_column("receipt_number")
        batch.drop_column("restock")
        batch.drop_column("shift_id")
        batch.drop_column("payment_id")

    with op.batch_alter_table("payments") as batch:
        batch.drop_column("created_by")
