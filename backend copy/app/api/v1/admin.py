"""Admin-only endpoints: cafes, owners, users, platform statistics.

Every route requires the launch token AND an active `admin` session
(RBAC is enforced server-side — never from client-supplied roles).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import require_admin, require_token
from app.db.session import get_session
from app.models.auth import ROLE_CAFE_OWNER, User
from app.schemas.schemas import (
    AdminCafeStatsOut,
    AdminStatsOut,
    CafeCreate,
    CafeOut,
    CafeUpdate,
    OwnerCreate,
    UserOut,
    UserUpdate,
)
from app.services import audit_service, auth_service

router = APIRouter(
    prefix="/admin",
    tags=["admin"],
    dependencies=[Depends(require_token), Depends(require_admin)],
)


@router.get("/stats", response_model=AdminStatsOut)
def stats(session: Session = Depends(get_session)) -> AdminStatsOut:
    return auth_service.admin_stats(session)


@router.get("/cafes", response_model=list[CafeOut])
def list_cafes(session: Session = Depends(get_session)) -> list[CafeOut]:
    return [auth_service.cafe_out(session, c) for c in auth_service.list_cafes(session)]


@router.get("/cafes/stats", response_model=list[AdminCafeStatsOut])
def cafe_stats(session: Session = Depends(get_session)) -> list[AdminCafeStatsOut]:
    """Orders/revenue per cafe, without merging financial records."""
    return auth_service.admin_cafe_stats(session)


@router.post("/cafes", response_model=CafeOut, status_code=201)
def create_cafe(
    data: CafeCreate,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
) -> CafeOut:
    cafe = auth_service.create_cafe(session, data)
    audit_service.record(
        session,
        "cafe.created",
        entity_type="cafe",
        entity_id=cafe.id,
        payload={"name": cafe.name, "owner_username": data.owner_username},
        actor=admin.username,
    )
    session.flush()
    return auth_service.cafe_out(session, cafe)


@router.patch("/cafes/{cafe_id}", response_model=CafeOut)
def update_cafe(
    cafe_id: int,
    data: CafeUpdate,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
) -> CafeOut:
    cafe = auth_service.update_cafe(session, cafe_id, data)
    audit_service.record(
        session,
        "cafe.updated",
        entity_type="cafe",
        entity_id=cafe.id,
        payload=data.model_dump(exclude_unset=True, mode="json"),
        actor=admin.username,
    )
    session.flush()
    return auth_service.cafe_out(session, cafe)


@router.get("/users", response_model=list[UserOut])
def list_users(session: Session = Depends(get_session)) -> list[UserOut]:
    return [auth_service.user_out(u) for u in auth_service.list_users(session)]


@router.post("/owners", response_model=UserOut, status_code=201)
def create_owner(
    data: OwnerCreate,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
) -> UserOut:
    owner = auth_service.create_owner(session, data.username, data.pin, data.cafe_id)
    audit_service.record(
        session,
        "owner.created",
        entity_type="user",
        entity_id=owner.id,
        payload={"username": owner.username, "cafe_id": owner.cafe_id},
        actor=admin.username,
    )
    session.flush()
    return auth_service.user_out(owner)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    data: UserUpdate,
    admin: User = Depends(require_admin),
    session: Session = Depends(get_session),
) -> UserOut:
    user = auth_service.update_user(session, user_id, data)
    audit_service.record(
        session,
        "user.updated",
        entity_type="user",
        entity_id=user.id,
        payload={"fields": [k for k in data.model_dump(exclude_unset=True) if k != "pin"]},
        actor=admin.username,
    )
    session.flush()
    return auth_service.user_out(user)


@router.get("/owners/{owner_id}", response_model=UserOut)
def get_owner(owner_id: int, session: Session = Depends(get_session)) -> UserOut:
    owner = auth_service.get_user(session, owner_id)
    if owner.role != ROLE_CAFE_OWNER:
        from app.core.errors import NotFoundError

        raise NotFoundError("Владелец кафе")
    return auth_service.user_out(owner)
