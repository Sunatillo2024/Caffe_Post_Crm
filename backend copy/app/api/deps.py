"""HTTP dependencies: launch-token auth, session auth and the DB session.

Two layers protect the API:
1. `X-CafePOS-Token` — the per-launch transport token injected by the shell
   (unchanged from Phase 3).
2. `Authorization: Bearer <session>` — per-user login sessions issued by
   `POST /auth/login`, carrying the role and cafe binding used by RBAC.
"""

from __future__ import annotations

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.config import settings
from app.core import tenant
from app.core.errors import DomainError
from app.core.security import check_token
from app.db.session import get_session
from app.models.auth import ROLE_ADMIN, ROLE_CAFE_OWNER, User
from app.services import auth_service


def require_token(
    x_cafepos_token: str | None = Header(default=None, alias="X-CafePOS-Token"),
) -> None:
    """Every endpoint requires the per-launch token (D-017 / DP4)."""
    if not check_token(x_cafepos_token, settings.api_token):
        raise DomainError(
            "UNAUTHORIZED",
            "Неверный или отсутствующий API-токен",
            status=401,
        )


def bearer_token(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise DomainError("UNAUTHORIZED", "Требуется токен сессии — войдите снова", status=401)
    token = authorization.split(" ", 1)[1].strip()
    if not token:
        raise DomainError("UNAUTHORIZED", "Требуется токен сессии — войдите снова", status=401)
    return token


def current_user(
    token: str = Depends(bearer_token),
    session: Session = Depends(get_session),
) -> User:
    """Resolve the session token to an active user (401/403 on failure)."""
    return auth_service.resolve_session(session, token)


def require_role(*roles: str):
    def _dependency(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise DomainError("FORBIDDEN", "Нет прав на это действие", status=403)
        return user

    return _dependency


require_admin = require_role(ROLE_ADMIN)


def require_cafe_owner(
    user: User = Depends(require_role(ROLE_CAFE_OWNER)),
    session: Session = Depends(get_session),
) -> User:
    """Bind the session to the authenticated owner's cafe.

    The cafe id comes exclusively from the session account; a request body or
    path id can never widen the scope. Services read the binding from the
    session, which is the same object FastAPI injects into the endpoint.
    """
    if user.cafe_id is None:
        raise DomainError("NO_CAFE", "К этой учётной записи не привязано кафе", status=403)
    tenant.bind_cafe(session, user.cafe_id)
    return user
