"""Application configuration — environment-driven.

In production the Tauri shell injects every variable on sidecar spawn
(see ARCHITECTURE.md §4). Dev defaults keep `uvicorn app.main:app` runnable
without setup.
"""

from __future__ import annotations

import os
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

APP_VERSION = "0.4.1"


class Settings(BaseSettings):
    """Runtime settings. Overridable via environment (CAFEPOS_*)."""

    model_config = SettingsConfigDict(env_prefix="CAFEPOS_", extra="ignore")

    # Data layout
    data_dir: str = "./data"
    log_dir: str = "./logs"
    port: int = 0  # 0 = OS-assigned (sidecar protocol)
    host: str = "127.0.0.1"

    # Security
    api_token: str = "dev-token"  # injected by the shell in production
    admin_pin_hash: str | None = None  # set via /settings/pos (PBKDF2)
    session_ttl_hours: int = 12  # login session lifetime (PIN auth)
    login_max_attempts: int = 5  # consecutive wrong PINs before a temporary lock
    login_lockout_seconds: int = 60  # lock duration after too many failures

    # Backup
    backup_interval_hours: float = 4.0
    backup_retention: int = 14

    @property
    def db_path(self) -> Path:
        return Path(self.data_dir) / "cafepos.db"

    @property
    def backup_dir(self) -> Path:
        return Path(self.data_dir) / "backups"

    @property
    def print_dir(self) -> Path:
        """Durable ESC/POS spool: a job survives a crash and can be retried."""
        return Path(self.data_dir) / "print_queue"

    @property
    def image_dir(self) -> Path:
        """Locally stored product photos (survives reinstall, works offline)."""
        return Path(self.data_dir) / "images" / "products"

    def ensure_dirs(self) -> None:
        Path(self.data_dir).mkdir(parents=True, exist_ok=True)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.image_dir.mkdir(parents=True, exist_ok=True)
        self.print_dir.mkdir(parents=True, exist_ok=True)
        Path(self.log_dir).mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    s = Settings()
    # Allow tests to point the whole app at a temp dir via one env var.
    override = os.environ.get("CAFEPOS_DATA_DIR")
    if override:
        s.data_dir = override
    return s


settings = load_settings()
