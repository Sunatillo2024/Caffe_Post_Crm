"""orders: store the discount reason

The checkout screen shows why a discount was given, so the reason belongs on
the order row instead of only in the audit log.

Revision ID: c3d8e5f1a920
Revises: 9f2c7a1d4b60
Create Date: 2026-12-01
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "c3d8e5f1a920"
down_revision = "9f2c7a1d4b60"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("orders") as batch:
        batch.add_column(sa.Column("discount_reason", sa.String(length=255), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("orders") as batch:
        batch.drop_column("discount_reason")
