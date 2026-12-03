"""Response-boundary transaction commit.

FastAPI runs dependency teardown *after* the response has been sent. If the
request transaction is committed there, a client can receive a success response
and immediately issue a follow-up request on another connection that cannot yet
see the row. That read-after-write race showed up as an intermittent
``404 Buyurtma topilmadi`` when the real-server concurrency suite created an
order and immediately added an item under load.

The middleware below commits the session registered by
``app.db.session.get_session`` before the response leaves the process. Error
responses are left alone: the dependency teardown rolls those transactions back.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response


async def commit_before_send(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    response = await call_next(request)
    session = getattr(request.state, "db_session", None)
    if session is not None and response.status_code < 400:
        try:
            session.commit()
        except Exception:
            session.rollback()
            raise
    return response


def install_commit_middleware(app: FastAPI) -> None:
    """Commit the request transaction before the response is sent."""
    app.middleware("http")(commit_before_send)
