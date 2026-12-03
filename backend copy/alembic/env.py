"""Alembic environment.

The DB URL comes from app config (CAFEPOS_DATA_DIR). Before every upgrade we
create a safety backup (BUSINESS_RULES B1/B2).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import engine_from_config, pool

from alembic import context
from app import models  # noqa: F401  (register mappers)
from app.config import settings
from app.db.base import Base

config = context.config
# When upgrades run from inside the app (lifespan/tests), keep the app's own
# logging config: `fileConfig` defaults to disable_existing_loggers=True, which
# silently kills uvicorn and cafepos loggers for the rest of the process.
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _pre_migration_backup() -> None:
    """B1: create a backup before migrating (safety net for schema changes)."""
    db = Path(settings.db_path)
    if not db.exists() or db.stat().st_size == 0:
        return
    settings.ensure_dirs()
    backup = settings.backup_dir / f"cafepos-{_stamp()}-pre-migration.db"
    src = sqlite3.connect(str(db))
    dst = sqlite3.connect(str(backup))
    with dst:
        src.backup(dst)
    src.close()
    dst.close()
    digest = hashlib.sha256(backup.read_bytes()).hexdigest()
    manifest = {
        "created_at": _stamp(),
        "kind": "pre-migration",
        "sha256": digest,
    }
    backup.with_suffix(".json").write_text(json.dumps(manifest, indent=2))


def _stamp() -> str:
    from datetime import datetime

    return datetime.now().strftime("%Y%m%d-%H%M%S")


def run_migrations_offline() -> None:
    settings.ensure_dirs()
    _pre_migration_backup()
    url = f"sqlite:///{settings.db_path}"
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    settings.ensure_dirs()
    _pre_migration_backup()
    connectable = engine_from_config(
        {"sqlalchemy.url": f"sqlite:///{settings.db_path}"},
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
