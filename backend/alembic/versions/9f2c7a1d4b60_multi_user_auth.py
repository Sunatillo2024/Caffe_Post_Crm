"""multi-user auth: users, cafes, auth_sessions

Adds PIN-based login accounts with roles, a cafe entity and revocable
sessions. Seeds one admin (PIN 0000) and one cafe owner (PIN 1010) bound to a
demo cafe. PINs are stored only as PBKDF2 digests.

Revision ID: 9f2c7a1d4b60
Revises: 5bcc01173c2c
Create Date: 2026-12-01
"""

from __future__ import annotations

import sqlalchemy as sa

from alembic import op
from app.core.security import hash_pin
from app.core.time import iso, now_local

revision = "9f2c7a1d4b60"
down_revision = "5bcc01173c2c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # `cafes.owner_id` and `users.cafe_id` form a two-way link; SQLite allows a
    # forward reference at DDL time, and both tables exist before any insert.
    op.create_table(
        "cafes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("address", sa.String(length=255), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=True),
        sa.Column("is_active", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], name=op.f("fk_cafes_owner_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cafes")),
    )
    op.create_index(op.f("ix_cafes_owner_id"), "cafes", ["owner_id"], unique=False)

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("pin_hash", sa.Text(), nullable=False),
        sa.Column("role", sa.String(length=24), nullable=False),
        sa.Column("is_active", sa.Integer(), nullable=False),
        sa.Column("cafe_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["cafe_id"], ["cafes.id"], name=op.f("fk_users_cafe_id_cafes")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("username", name=op.f("uq_users_username")),
    )
    op.create_index(op.f("ix_users_cafe_id"), "users", ["cafe_id"], unique=False)
    op.create_index("ix_users_role_active", "users", ["role", "is_active"], unique=False)

    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.Text(), nullable=False),
        sa.Column("revoked_at", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_auth_sessions_user_id_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_auth_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_auth_sessions_token_hash")),
    )
    op.create_index(op.f("ix_auth_sessions_user_id"), "auth_sessions", ["user_id"], unique=False)

    _seed_accounts()


def _seed_accounts() -> None:
    now = iso(now_local())

    users_t = sa.table(
        "users",
        sa.column("id", sa.Integer),
        sa.column("username", sa.String),
        sa.column("pin_hash", sa.Text),
        sa.column("role", sa.String),
        sa.column("is_active", sa.Integer),
        sa.column("cafe_id", sa.Integer),
        sa.column("created_at", sa.Text),
        sa.column("updated_at", sa.Text),
    )
    cafes_t = sa.table(
        "cafes",
        sa.column("id", sa.Integer),
        sa.column("name", sa.String),
        sa.column("address", sa.String),
        sa.column("owner_id", sa.Integer),
        sa.column("is_active", sa.Integer),
        sa.column("created_at", sa.Text),
    )

    # 1. Platform admin (no cafe binding).
    op.bulk_insert(
        users_t,
        [
            {
                "id": 1,
                "username": "admin",
                "pin_hash": hash_pin("0000"),
                "role": "admin",
                "is_active": 1,
                "cafe_id": None,
                "created_at": now,
                "updated_at": now,
            }
        ],
    )

    # 2. Demo cafe, then its owner, then link them both ways.
    op.bulk_insert(
        cafes_t,
        [
            {
                "id": 1,
                "name": "Choyxona",
                "address": "",
                "owner_id": None,
                "is_active": 1,
                "created_at": now,
            }
        ],
    )
    op.bulk_insert(
        users_t,
        [
            {
                "id": 2,
                "username": "owner",
                "pin_hash": hash_pin("1010"),
                "role": "cafe_owner",
                "is_active": 1,
                "cafe_id": 1,
                "created_at": now,
                "updated_at": now,
            }
        ],
    )
    op.execute(cafes_t.update().where(cafes_t.c.id == 1).values(owner_id=2))


def downgrade() -> None:
    op.drop_index(op.f("ix_auth_sessions_user_id"), table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_index("ix_users_role_active", table_name="users")
    op.drop_index(op.f("ix_users_cafe_id"), table_name="users")
    op.drop_table("users")
    op.drop_index(op.f("ix_cafes_owner_id"), table_name="cafes")
    op.drop_table("cafes")
