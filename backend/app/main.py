"""FastAPI sidecar entrypoint (ARCHITECTURE.md §4).

Run in development:  `uvicorn app.main:app`
Run as sidecar:      `python -m app.main` (prints the ready handshake line)
"""

from __future__ import annotations

import json
import logging
import socket
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import config
from app.api.v1 import (
    admin,
    auth,
    backups,
    cash,
    catalog,
    expenses,
    inventory,
    orders,
    owner,
    printing,
    reports,
    system,
    tables,
    telegram,
)
from app.api.v1 import settings as settings_api
from app.core.errors import DomainError
from app.db.migrations import run_migrations
from app.db.transactions import install_commit_middleware
from app.services.backup_scheduler import scheduler as backup_scheduler

log = logging.getLogger("cafepos")

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.settings.ensure_dirs()
    if app.state.run_migrations:
        log.info("running database migrations")
        run_migrations()
    app.state.shutdown_requested = False
    backup_scheduler.start()
    yield
    backup_scheduler.stop()
    # The shell performs the process-level shutdown; nothing durable is left
    # buffered here (every write is committed per request).


def create_app(*, run_migrations_on_start: bool = True) -> FastAPI:
    app = FastAPI(
        title="CafePOS API",
        version=config.APP_VERSION,
        docs_url="/docs",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    app.state.run_migrations = run_migrations_on_start

    # Commit each request's transaction before its response is sent, not in
    # dependency teardown (which FastAPI runs after the response).
    install_commit_middleware(app)

    @app.middleware("http")
    async def _security_headers(request: Request, call_next):
        response = await call_next(request)
        # Uploaded images must never be sniffed as another content type.
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response

    # Product photos are served read-only from the data directory. They are
    # non-sensitive menu artwork on a loopback-only server, so this mount is
    # outside the session guard; the upload/delete endpoints are guarded.
    app.mount(
        f"{API_PREFIX}/media/products",
        StaticFiles(directory=str(config.settings.image_dir), check_dir=False),
        name="product-images",
    )

    for router in (
        system.router,
        auth.router,
        admin.router,
        owner.router,
        tables.router,
        orders.router,
        printing.router,
        catalog.router,
        inventory.router,
        expenses.router,
        reports.router,
        telegram.router,
        cash.router,
        settings_api.router,
        backups.router,
    ):
        app.include_router(router, prefix=API_PREFIX)

    @app.exception_handler(DomainError)
    async def _domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status,
            content={
                "detail": exc.detail,
                "code": exc.code,
                "field_errors": exc.field_errors,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        field_errors = [
            {
                "field": ".".join(str(part) for part in err.get("loc", ())[1:]) or "body",
                "message": err.get("msg", "invalid value"),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "detail": "So'rov ma'lumotlari noto'g'ri",
                "code": "VALIDATION_ERROR",
                "field_errors": field_errors,
            },
        )

    return app


app = create_app()


def _pick_port(requested: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", requested))
        return int(sock.getsockname()[1])


def main() -> None:
    """Sidecar entrypoint: bind loopback, announce readiness on stdout."""
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    port = _pick_port(config.settings.port)
    payload: dict[str, Any] = {
        "event": "ready",
        "port": port,
        "version": config.APP_VERSION,
    }
    print(json.dumps(payload), flush=True)
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            log_level="info",
            access_log=False,
        )
    )
    # The Tauri shell calls POST /api/v1/shutdown on exit; uvicorn polls this
    # flag, finishes the in-flight request and closes SQLite/WAL cleanly.
    app.state.server = server
    server.run()


if __name__ == "__main__":
    main()
