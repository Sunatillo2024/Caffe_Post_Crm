"""Shared test fixtures.

Environment is pointed at a throw-away data directory *before* the app package
is imported, so the module-level settings/engine always target test data.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import pytest

_TMP_ROOT = Path(tempfile.mkdtemp(prefix="cafepos-tests-"))
os.environ["CAFEPOS_DATA_DIR"] = str(_TMP_ROOT / "data")
os.environ["CAFEPOS_LOG_DIR"] = str(_TMP_ROOT / "logs")
os.environ["CAFEPOS_API_TOKEN"] = "test-token"

from fastapi.testclient import TestClient

from app.config import settings
from app.db import session as db_session
from app.main import create_app

TOKEN = "test-token"


def pytest_sessionfinish(session, exitstatus):
    db_session.engine.dispose()
    shutil.rmtree(_TMP_ROOT, ignore_errors=True)


def _reset_storage() -> None:
    db_session.engine.dispose()
    data = Path(settings.data_dir)
    shutil.rmtree(data, ignore_errors=True)
    settings.ensure_dirs()


@pytest.fixture()
def client():
    _reset_storage()
    test_app = create_app(run_migrations_on_start=True)
    with TestClient(test_app) as c:
        c.headers.update({"X-CafePOS-Token": TOKEN})
        yield c
    db_session.engine.dispose()


@pytest.fixture()
def pos_client():
    """Authenticated cafe-owner client: transport token + PIN session."""
    _reset_storage()
    test_app = create_app(run_migrations_on_start=True)
    with TestClient(test_app) as c:
        c.headers.update({"X-CafePOS-Token": TOKEN})
        login = c.post("/api/v1/auth/login", json={"pin": "1010"})
        assert login.status_code == 200, login.text
        c.headers.update({"Authorization": f"Bearer {login.json()['access_token']}"})
        yield c
    db_session.engine.dispose()


@pytest.fixture()
def anon_client():
    """Client without the token header, for auth tests."""
    _reset_storage()
    with TestClient(create_app(run_migrations_on_start=True)) as c:
        yield c
    db_session.engine.dispose()


@pytest.fixture()
def auth() -> dict[str, str]:
    return {"X-CafePOS-Token": TOKEN}


@pytest.fixture()
def product_factory(pos_client):
    def _create(name: str, **overrides) -> dict:
        payload = {
            "name": name,
            "selling_price_minor": 1000,
            "cost_price_minor": 500,
            "stock_mode": "none",
            **overrides,
        }
        response = pos_client.post("/api/v1/products", json=payload)
        assert response.status_code == 201, response.text
        return response.json()

    return _create
