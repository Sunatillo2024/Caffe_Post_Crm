"""Time helpers. Business dates are Asia/Bishkek local dates (UTC+6)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Kyrgyzstan is UTC+6 all year (no DST). Windows has no system tz database,
# so the packaged app relies on the `tzdata` wheel. Keep a fixed-offset
# fallback so a missing/incomplete tzdata bundle can never stop the sidecar
# from starting; business dates remain correct for Bishkek either way.
try:
    BIZ_TZ = ZoneInfo("Asia/Bishkek")
except (ZoneInfoNotFoundError, ValueError, OSError):
    BIZ_TZ = timezone(timedelta(hours=6), name="Asia/Bishkek")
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
