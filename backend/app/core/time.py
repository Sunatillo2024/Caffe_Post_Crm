"""Time helpers. Business dates are Asia/Bishkek local dates (UTC+6)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

BIZ_TZ = ZoneInfo("Asia/Bishkek")
BIZ_OFFSET = "+06:00"


def now_local() -> datetime:
    """Current wall-clock time in Asia/Bishkek, tz-aware."""
    return datetime.now(BIZ_TZ)


def today_business_date() -> date:
    return now_local().date()


def iso(dt: datetime) -> str:
    """ISO-8601 with offset, e.g. 2026-12-01T09:15:00+06:00."""
    return dt.isoformat()


def parse_iso(value: str) -> datetime:
    """Parse an ISO-8601 string; fall back to UTC if naive."""
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(BIZ_TZ)


def format_clock(dt: datetime | None = None) -> str:
    return (dt or now_local()).strftime("%H:%M")
