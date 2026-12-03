"""Cafe-owner endpoints: scoped strictly to the cafe bound to the session user."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_cafe_owner, require_token
from app.db.session import get_session
from app.models.auth import User
from app.schemas.schemas import CafeOut, OwnerDashboardOut
from app.services import auth_service

router = APIRouter(
    prefix="/owner",
    tags=["owner"],
    dependencies=[Depends(require_token), Depends(require_cafe_owner)],
)


@router.get("/dashboard", response_model=OwnerDashboardOut)
def dashboard(
    user: User = Depends(require_cafe_owner),
    session: Session = Depends(get_session),
) -> OwnerDashboardOut:
    """The cafe always comes from the session, never from the request."""
    return auth_service.owner_dashboard(session, user)


@router.get("/cafe", response_model=CafeOut)
def my_cafe(
    user: User = Depends(require_cafe_owner),
    session: Session = Depends(get_session),
) -> CafeOut:
    return auth_service.owner_dashboard(session, user).cafe
