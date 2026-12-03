"""Authentication endpoints: login, logout, current user (PIN + session)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import bearer_token, current_user, require_token
from app.db.session import get_session
from app.models.auth import User
from app.schemas.schemas import LoginIn, LoginOut, UserOut
from app.services import audit_service, auth_service

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(require_token)])


@router.post("/login", response_model=LoginOut)
def login(data: LoginIn, session: Session = Depends(get_session)) -> LoginOut:
    user, token, expires_at = auth_service.login(session, data.pin)
    audit_service.record(
        session,
        "auth.login",
        actor=user.username,
        entity_type="user",
        entity_id=user.id,
    )
    session.flush()
    return LoginOut(
        access_token=token,
        expires_at=expires_at,
        user=auth_service.user_out(user),
    )


@router.post("/logout")
def logout(
    token: str = Depends(bearer_token),
    user: User = Depends(current_user),
    session: Session = Depends(get_session),
) -> dict[str, bool]:
    auth_service.revoke_session(session, token)
    audit_service.record(
        session, "auth.logout", actor=user.username, entity_type="user", entity_id=user.id
    )
    session.flush()
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)) -> UserOut:
    return auth_service.user_out(user)
