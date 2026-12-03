"""refunds: add the payment/shift foreign keys the model declares

`d4e9f6a2b031` added `payment_id`/`shift_id` as plain integers so the columns
were additive. The ORM declares them as foreign keys, and `alembic check`
correctly reported the drift. This revision recreates the table in batch mode
(SQLite) with both constraints; existing refund rows are preserved.

Revision ID: e7a1b2c3d4e5
Revises: d4e9f6a2b031
Create Date: 2026-12-02
"""

from __future__ import annotations

from alembic import op

revision = "e7a1b2c3d4e5"
down_revision = "d4e9f6a2b031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("refunds") as batch:
        batch.create_foreign_key(
            "fk_refunds_payment_id_payments", "payments", ["payment_id"], ["id"]
        )
        batch.create_foreign_key(
            "fk_refunds_shift_id_cash_shifts", "cash_shifts", ["shift_id"], ["id"]
        )


def downgrade() -> None:
    with op.batch_alter_table("refunds") as batch:
        batch.drop_constraint("fk_refunds_shift_id_cash_shifts", type_="foreignkey")
        batch.drop_constraint("fk_refunds_payment_id_payments", type_="foreignkey")
