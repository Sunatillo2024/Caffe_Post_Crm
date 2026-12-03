"""Regression: a request's writes must be committed before the response is sent.

FastAPI runs dependency teardown after the response, so a commit performed there
is too late for a client that immediately sends the next request. The real-server
concurrency suite exposed this as an intermittent 404 when an order was created
and its first item was added straight away.

These tests drive the ASGI app directly and read the database from a *separate*
connection at the moment the response starts. They are deterministic: on the old
teardown-commit behaviour the row is not visible yet.
"""

from __future__ import annotations

import asyncio
import sqlite3

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from app.db import session as db_session
from app.db.transactions import install_commit_middleware


def _scope(path: str) -> dict:
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }


async def _call(app: FastAPI, path: str, on_start) -> None:
    async def receive() -> dict:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict) -> None:
        if message["type"] == "http.response.start":
            on_start(message["status"])

    await app(_scope(path), receive, send)


def _app(tmp_path, monkeypatch) -> tuple[FastAPI, object, sqlite3.Connection]:
    db_path = tmp_path / "commit.db"
    engine = create_engine(f"sqlite:///{db_path}")
    with engine.begin() as connection:
        connection.execute(text("create table probe (id integer primary key, value text)"))
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(db_session, "SessionLocal", factory)

    app = FastAPI()
    install_commit_middleware(app)

    @app.post("/write")
    def write(session: Session = Depends(db_session.get_session)) -> dict:
        session.execute(text("insert into probe (value) values ('ok')"))
        session.flush()
        return {"ok": True}

    @app.post("/fail")
    def fail(session: Session = Depends(db_session.get_session)) -> dict:
        session.execute(text("insert into probe (value) values ('rolled-back')"))
        session.flush()
        raise HTTPException(status_code=409, detail="conflict")

    return app, engine, sqlite3.connect(db_path)


def test_success_is_committed_before_response_start(tmp_path, monkeypatch):
    app, engine, reader = _app(tmp_path, monkeypatch)
    seen: dict[str, int] = {}

    def on_start(status: int) -> None:
        # A different connection: exactly what a follow-up request would use.
        seen["status"] = status
        seen["rows"] = reader.execute("select count(*) from probe").fetchone()[0]

    try:
        asyncio.run(_call(app, "/write", on_start))
        assert seen == {"status": 200, "rows": 1}
    finally:
        reader.close()
        engine.dispose()


def test_error_is_not_committed(tmp_path, monkeypatch):
    app, engine, reader = _app(tmp_path, monkeypatch)
    seen: dict[str, int] = {}

    def on_start(status: int) -> None:
        seen["status"] = status
        seen["rows"] = reader.execute("select count(*) from probe").fetchone()[0]

    try:
        asyncio.run(_call(app, "/fail", on_start))
        assert seen == {"status": 409, "rows": 0}
    finally:
        reader.close()
        engine.dispose()
