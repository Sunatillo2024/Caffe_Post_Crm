"""Multi-user accounts, cafes and login sessions.

Roles (TASKS Phase 4.5 — authentication):
- `admin`      — platform operator: manages cafes, owners and PINs.
- `cafe_owner` — runs one cafe: POS, catalog, its own dashboard.

PINs are never stored in plain text; `users.pin_hash` holds a PBKDF2 digest
(see `app.core.security`). Session tokens are stored as SHA-256 digests, so a
database copy cannot be replayed against the API.
"""

from __future__ import annotations

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

ROLE_ADMIN = "admin"
ROLE_CAFE_OWNER = "cafe_owner"
ROLES = (ROLE_ADMIN, ROLE_CAFE_OWNER)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (Index("ix_users_role_active", "role", "is_active"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    pin_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    is_active: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    cafe_id: Mapped[int | None] = mapped_column(
        ForeignKey("cafes.id", name="fk_users_cafe_id_cafes"), nullable=True, index=True
    )
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)


class Cafe(Base):
    __tablename__ = "cafes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    owner_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", name="fk_cafes_owner_id_users"), nullable=True, index=True
    )
    is_active: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)


class AuthSession(Base):
    """One issued session token (stored hashed, revocable, expiring)."""

    __tablename__ = "auth_sessions"
    __table_args__ = (Index("ix_auth_sessions_user_id", "user_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[str] = mapped_column(Text, nullable=False)
    revoked_at: Mapped[str | None] = mapped_column(Text, nullable=True)
