"""Migration entry points used by the app lifespan and tests."""

from __future__ import annotations

import sys
from pathlib import Path

from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.orm import Session

from alembic import command

# In a PyInstaller onedir build alembic.ini and the migrations live inside the
# bundle root (`sys._MEIPASS` / the `_internal` directory), not next to the
# source tree.
BACKEND_DIR = (
    Path(sys._MEIPASS)  # type: ignore[attr-defined]
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parents[2]
)


def alembic_config() -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    # Do not let alembic.ini re-configure logging: doing so disables the
    # existing uvicorn/cafepos loggers, so the server runs but stays silent.
    config.attributes["configure_logger"] = False
    return config


def run_migrations() -> None:
    """Upgrade to head. alembic/env.py creates a pre-migration backup (B1)."""
    command.upgrade(alembic_config(), "head")


def schema_version(session: Session) -> str | None:
    try:
        return session.scalar(text("SELECT version_num FROM alembic_version"))
    except Exception:  # noqa: BLE001 — unmigrated/empty DB
        return None
