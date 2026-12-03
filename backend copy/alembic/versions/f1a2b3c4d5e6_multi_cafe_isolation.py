"""multi-cafe isolation: cafe_id on every business table

Historical ownership decision (approved): rows created before tenant support
are assigned to the newest cafe. On the live database that is "demo" (the
cafe the operator confirmed); on a fresh install it is the single seeded
cafe #1. Active cafes win over inactive ones, but the mapping never depends
on a cafe being enabled at migration time.

The migration never deletes or merges records. SQLite cannot add a NOT NULL
foreign key in place, so affected tables are rebuilt with the exact target
schema; alembic runs this migration with foreign_keys=OFF (its own engine does
not enable the pragma), so rebuilding referenced tables is safe.

Revision ID: f1a2b3c4d5e6
Revises: e7a1b2c3d4e5
Create Date: 2026-12-02
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op

revision = "f1a2b3c4d5e6"
down_revision = "e7a1b2c3d4e5"
branch_labels = None
depends_on = None


def _target_cafe(bind: sa.Connection) -> int:
    row = bind.execute(
        sa.text(
            "SELECT id FROM cafes ORDER BY is_active DESC, created_at DESC, id DESC LIMIT 1"
        )
    ).scalar()
    if row is None:
        raise RuntimeError(
            "A cafe must exist before business data can be tenant-scoped; "
            "create one through the admin dashboard first."
        )
    return int(row)


def _add_cafe(table: str, target: int) -> None:
    """Add a nullable column, backfill it, then rebuild as NOT NULL + FK."""
    op.add_column(table, sa.Column("cafe_id", sa.Integer(), nullable=True))
    op.execute(sa.text(f"UPDATE {table} SET cafe_id = :target").bindparams(target=target))
    with op.batch_alter_table(table) as batch:
        batch.alter_column("cafe_id", existing_type=sa.Integer(), nullable=False)
        batch.create_foreign_key(
            f"fk_{table}_cafe_id_cafes", "cafes", ["cafe_id"], ["id"]
        )
        batch.create_index(f"ix_{table}_cafe_id", ["cafe_id"])


def _rebuild_tables(target: int) -> None:
    op.create_table(
        "tables_new",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("cafe_id", sa.Integer(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False, server_default="4"),
        sa.Column("is_active", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(
            ["cafe_id"], ["cafes.id"], name="fk_tables_cafe_id_cafes"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_tables"),
        sa.UniqueConstraint("cafe_id", "number", name="uq_tables_cafe_number"),
    )
    op.execute(
        sa.text(
            "INSERT INTO tables_new (id, cafe_id, number, name, capacity, is_active, sort) "
            "SELECT id, :target, number, name, 4, is_active, sort FROM tables"
        ).bindparams(target=target)
    )
    op.drop_table("tables")
    op.rename_table("tables_new", "tables")
    op.create_index("ix_tables_cafe_id", "tables", ["cafe_id"])


def _rebuild_product_categories(target: int) -> None:
    op.create_table(
        "product_categories_new",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("cafe_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_archived", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(
            ["cafe_id"], ["cafes.id"], name="fk_product_categories_cafe_id_cafes"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_product_categories"),
        sa.UniqueConstraint("cafe_id", "name", name="uq_product_categories_cafe_name"),
    )
    op.execute(
        sa.text(
            "INSERT INTO product_categories_new (id, cafe_id, name, sort, is_archived) "
            "SELECT id, :target, name, sort, is_archived FROM product_categories"
        ).bindparams(target=target)
    )
    op.drop_table("product_categories")
    op.rename_table("product_categories_new", "product_categories")
    op.create_index(
        "ix_product_categories_cafe_id", "product_categories", ["cafe_id"]
    )


def _rebuild_payment_methods(target: int) -> None:
    op.create_table(
        "payment_methods_new",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("cafe_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False, server_default="cash"),
        sa.Column("is_enabled", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(
            ["cafe_id"], ["cafes.id"], name="fk_payment_methods_cafe_id_cafes"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_payment_methods"),
        sa.UniqueConstraint("cafe_id", "name", name="uq_payment_methods_cafe_name"),
    )
    op.execute(
        sa.text(
            "INSERT INTO payment_methods_new (id, cafe_id, name, kind, is_enabled, sort) "
            "SELECT id, :target, name, kind, is_enabled, sort FROM payment_methods"
        ).bindparams(target=target)
    )
    op.drop_table("payment_methods")
    op.rename_table("payment_methods_new", "payment_methods")
    op.create_index("ix_payment_methods_cafe_id", "payment_methods", ["cafe_id"])


def _rebuild_expense_categories(target: int) -> None:
    op.create_table(
        "expense_categories_new",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("cafe_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_archived", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(
            ["cafe_id"], ["cafes.id"], name="fk_expense_categories_cafe_id_cafes"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_expense_categories"),
        sa.UniqueConstraint("cafe_id", "name", name="uq_expense_categories_cafe_name"),
    )
    op.execute(
        sa.text(
            "INSERT INTO expense_categories_new (id, cafe_id, name, sort, is_archived) "
            "SELECT id, :target, name, sort, is_archived FROM expense_categories"
        ).bindparams(target=target)
    )
    op.drop_table("expense_categories")
    op.rename_table("expense_categories_new", "expense_categories")
    op.create_index("ix_expense_categories_cafe_id", "expense_categories", ["cafe_id"])


def _rebuild_suppliers(target: int) -> None:
    op.create_table(
        "suppliers_new",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("cafe_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column("is_archived", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(
            ["cafe_id"], ["cafes.id"], name="fk_suppliers_cafe_id_cafes"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_suppliers"),
        sa.UniqueConstraint("cafe_id", "name", name="uq_suppliers_cafe_name"),
    )
    op.execute(
        sa.text(
            "INSERT INTO suppliers_new (id, cafe_id, name, phone, note, is_archived) "
            "SELECT id, :target, name, phone, note, is_archived FROM suppliers"
        ).bindparams(target=target)
    )
    op.drop_table("suppliers")
    op.rename_table("suppliers_new", "suppliers")
    op.create_index("ix_suppliers_cafe_id", "suppliers", ["cafe_id"])


def _rebuild_app_settings(target: int) -> None:
    op.create_table(
        "app_settings_new",
        sa.Column("cafe_id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("value_json", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("cafe_id", "key", name="pk_app_settings"),
    )
    # `security` (login throttle) is platform state: cafe_id = 0.
    op.execute(
        sa.text(
            "INSERT INTO app_settings_new (cafe_id, key, value_json) "
            "SELECT CASE WHEN key = 'security' THEN 0 ELSE :target END, key, value_json "
            "FROM app_settings"
        ).bindparams(target=target)
    )
    op.drop_table("app_settings")
    op.rename_table("app_settings_new", "app_settings")


def _rebuild_counters(target: int) -> None:
    op.create_table(
        "counters_new",
        sa.Column("cafe_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("cafe_id", "name", name="pk_counters"),
    )
    op.execute(
        sa.text(
            "INSERT INTO counters_new (cafe_id, name, value) "
            "SELECT :target, name, value FROM counters"
        ).bindparams(target=target)
    )
    op.drop_table("counters")
    op.rename_table("counters_new", "counters")


def upgrade() -> None:
    bind = op.get_bind()
    target = _target_cafe(bind)

    # Tables whose uniqueness moves from global to per-cafe.
    _rebuild_tables(target)
    _rebuild_product_categories(target)
    _rebuild_payment_methods(target)
    _rebuild_expense_categories(target)
    _rebuild_suppliers(target)
    _rebuild_app_settings(target)
    _rebuild_counters(target)

    # Tables with a plain additive tenant column.
    for table in (
        "products",
        "recipe_items",
        "orders",
        "order_items",
        "payments",
        "refunds",
        "refund_items",
        "cash_shifts",
        "cash_movements",
        "expenses",
        "stock_levels",
        "stock_movements",
        "supplier_purchases",
        "supplier_purchase_items",
    ):
        _add_cafe(table, target)

    # Audit rows created by the platform admin have no cafe owner.
    op.add_column("audit_log", sa.Column("cafe_id", sa.Integer(), nullable=True))
    op.execute(
        sa.text("UPDATE audit_log SET cafe_id = :target WHERE cafe_id IS NULL").bindparams(
            target=target
        )
    )
    op.create_index("ix_audit_log_cafe_id", "audit_log", ["cafe_id"])

    op.add_column("telegram_outbox", sa.Column("cafe_id", sa.Integer(), nullable=True))
    op.execute(
        sa.text("UPDATE telegram_outbox SET cafe_id = :target").bindparams(target=target)
    )
    op.create_index("ix_telegram_outbox_cafe_id", "telegram_outbox", ["cafe_id"])

    # One open shift per cafe, not one globally.
    op.drop_index("uq_cash_shifts_one_open", table_name="cash_shifts")
    op.create_index(
        "uq_cash_shifts_one_open_per_cafe",
        "cash_shifts",
        ["cafe_id"],
        unique=True,
        sqlite_where=sa.text("status = 'open'"),
    )


def downgrade() -> None:
    """Best-effort rollback.

    Reverting to single-tenant schemas can fail if two cafes now share table
    numbers, category names or an open shift; that is intentional — merging
    such records automatically would be data loss. Restore a pre-migration
    backup (created automatically by alembic/env.py) instead of downgrading if
    the constraint conflicts.
    """
    op.drop_index("uq_cash_shifts_one_open_per_cafe", table_name="cash_shifts")
    op.create_index(
        "uq_cash_shifts_one_open",
        "cash_shifts",
        ["status"],
        unique=True,
        sqlite_where=sa.text("status = 'open'"),
    )

    op.drop_index("ix_telegram_outbox_cafe_id", table_name="telegram_outbox")
    op.drop_column("telegram_outbox", "cafe_id")
    op.drop_index("ix_audit_log_cafe_id", table_name="audit_log")
    op.drop_column("audit_log", "cafe_id")

    for table in (
        "supplier_purchase_items",
        "supplier_purchases",
        "stock_movements",
        "stock_levels",
        "expenses",
        "cash_movements",
        "cash_shifts",
        "refund_items",
        "refunds",
        "payments",
        "order_items",
        "orders",
        "recipe_items",
        "products",
    ):
        with op.batch_alter_table(table) as batch:
            batch.drop_index(f"ix_{table}_cafe_id")
            batch.drop_constraint(f"fk_{table}_cafe_id_cafes", type_="foreignkey")
            batch.drop_column("cafe_id")

    _restore_counters()
    _restore_app_settings()
    _restore_suppliers()
    _restore_expense_categories()
    _restore_payment_methods()
    _restore_product_categories()
    _restore_tables()


def _restore_tables() -> None:
    op.create_table(
        "tables_old",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Integer(), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_tables"),
        sa.UniqueConstraint("number", name="uq_tables_number"),
    )
    op.execute(
        sa.text(
            "INSERT INTO tables_old (id, number, name, is_active, sort) "
            "SELECT id, number, name, is_active, sort FROM tables"
        )
    )
    op.drop_table("tables")
    op.rename_table("tables_old", "tables")


def _restore_product_categories() -> None:
    op.create_table(
        "product_categories_old",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False),
        sa.Column("is_archived", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_product_categories"),
        sa.UniqueConstraint("name", name="uq_product_categories_name"),
    )
    op.execute(
        sa.text(
            "INSERT INTO product_categories_old (id, name, sort, is_archived) "
            "SELECT id, name, sort, is_archived FROM product_categories"
        )
    )
    op.drop_table("product_categories")
    op.rename_table("product_categories_old", "product_categories")


def _restore_payment_methods() -> None:
    op.create_table(
        "payment_methods_old",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("is_enabled", sa.Integer(), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_payment_methods"),
        sa.UniqueConstraint("name", name="uq_payment_methods_name"),
    )
    op.execute(
        sa.text(
            "INSERT INTO payment_methods_old (id, name, kind, is_enabled, sort) "
            "SELECT id, name, kind, is_enabled, sort FROM payment_methods"
        )
    )
    op.drop_table("payment_methods")
    op.rename_table("payment_methods_old", "payment_methods")


def _restore_expense_categories() -> None:
    op.create_table(
        "expense_categories_old",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False),
        sa.Column("is_archived", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_expense_categories"),
        sa.UniqueConstraint("name", name="uq_expense_categories_name"),
    )
    op.execute(
        sa.text(
            "INSERT INTO expense_categories_old (id, name, sort, is_archived) "
            "SELECT id, name, sort, is_archived FROM expense_categories"
        )
    )
    op.drop_table("expense_categories")
    op.rename_table("expense_categories_old", "expense_categories")


def _restore_suppliers() -> None:
    op.create_table(
        "suppliers_old",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column("is_archived", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_suppliers"),
        sa.UniqueConstraint("name", name="uq_suppliers_name"),
    )
    op.execute(
        sa.text(
            "INSERT INTO suppliers_old (id, name, phone, note, is_archived) "
            "SELECT id, name, phone, note, is_archived FROM suppliers"
        )
    )
    op.drop_table("suppliers")
    op.rename_table("suppliers_old", "suppliers")


def _restore_app_settings() -> None:
    op.create_table(
        "app_settings_old",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("value_json", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("key", name="pk_app_settings"),
    )
    op.execute(
        sa.text(
            "INSERT OR IGNORE INTO app_settings_old (key, value_json) "
            "SELECT key, value_json FROM app_settings WHERE cafe_id = 0 "
            "UNION ALL SELECT key, value_json FROM app_settings "
            "WHERE cafe_id = (SELECT MIN(cafe_id) FROM app_settings WHERE cafe_id > 0)"
        )
    )
    op.drop_table("app_settings")
    op.rename_table("app_settings_old", "app_settings")


def _restore_counters() -> None:
    op.create_table(
        "counters_old",
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("value", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("name", name="pk_counters"),
    )
    op.execute(
        sa.text(
            "INSERT OR REPLACE INTO counters_old (name, value) "
            "SELECT name, MAX(value) FROM counters GROUP BY name"
        )
    )
    op.drop_table("counters")
    op.rename_table("counters_old", "counters")
