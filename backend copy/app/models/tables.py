"""Tables entity (DATABASE_SCHEMA §2.2). Status is DERIVED, never stored."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class CafeTable(Base):
    __tablename__ = "tables"
    __table_args__ = (
        # Different cafes may both have table #1; duplicates within one cafe
        # are rejected by this constraint.
        UniqueConstraint("cafe_id", "number", name="uq_tables_cafe_number"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int] = mapped_column(
        ForeignKey("cafes.id", name="fk_tables_cafe_id_cafes"), nullable=False, index=True
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    is_active: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
