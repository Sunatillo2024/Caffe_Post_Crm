"""align tenant constraints with the ORM metadata

The data migration `f1a2b3c4d5e6` deliberately used additive columns for the
nullable audit/telegram owners and kept the old shift date index. This
follow-up adds the missing foreign keys and the composite shift index without
touching any row values.

Revision ID: g2b3c4d5e6f7
Revises: f1a2b3c4d5e6
"""

from __future__ import annotations

from alembic import op

revision = "g2b3c4d5e6f7"
down_revision = "f1a2b3c4d5e6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index("ix_cash_shifts_business_date", table_name="cash_shifts")
    op.create_index(
        "ix_cash_shifts_cafe_date", "cash_shifts", ["cafe_id", "business_date"]
    )

    with op.batch_alter_table("audit_log") as batch:
        batch.create_foreign_key(
            "fk_audit_log_cafe_id_cafes", "cafes", ["cafe_id"], ["id"]
        )
    with op.batch_alter_table("telegram_outbox") as batch:
        batch.create_foreign_key(
            "fk_telegram_outbox_cafe_id_cafes", "cafes", ["cafe_id"], ["id"]
        )


def downgrade() -> None:
    with op.batch_alter_table("telegram_outbox") as batch:
        batch.drop_constraint("fk_telegram_outbox_cafe_id_cafes", type_="foreignkey")
    with op.batch_alter_table("audit_log") as batch:
        batch.drop_constraint("fk_audit_log_cafe_id_cafes", type_="foreignkey")
    op.drop_index("ix_cash_shifts_cafe_date", table_name="cash_shifts")
    op.create_index(
        "ix_cash_shifts_business_date", "cash_shifts", ["business_date"]
    )
