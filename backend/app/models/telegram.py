"""Telegram outbox & delivery log (DATABASE_SCHEMA §2.8)."""

from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

OUTBOX_PENDING = "pending"
OUTBOX_SENDING = "sending"
OUTBOX_SENT = "sent"
OUTBOX_FAILED = "failed"


class TelegramOutbox(Base):
    __tablename__ = "telegram_outbox"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cafe_id: Mapped[int | None] = mapped_column(
        ForeignKey("cafes.id", name="fk_telegram_outbox_cafe_id_cafes"), nullable=True, index=True
    )
    uuid: Mapped[str] = mapped_column(String(36), nullable=False, unique=True)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=OUTBOX_PENDING)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    sent_at: Mapped[str | None] = mapped_column(Text, nullable=True)

    delivery_attempts: Mapped[list["TelegramDeliveryLog"]] = relationship(back_populates="outbox")


class TelegramDeliveryLog(Base):
    __tablename__ = "telegram_delivery_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    outbox_id: Mapped[int] = mapped_column(ForeignKey("telegram_outbox.id"), nullable=False)
    attempted_at: Mapped[str] = mapped_column(Text, nullable=False)
    ok: Mapped[int] = mapped_column(Integer, nullable=False)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    outbox: Mapped[TelegramOutbox] = relationship(back_populates="delivery_attempts")
