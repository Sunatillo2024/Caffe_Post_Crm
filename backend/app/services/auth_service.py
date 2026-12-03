"""Authentication & multi-cafe accounts (roles, sessions, admin surfaces).

Security notes:
- PINs are verified against PBKDF2 digests; the plain PIN never touches the DB.
- Inactive users are rejected AFTER a correct PIN match, so the error message
  does not reveal which PINs exist.
- Session tokens are random, stored as SHA-256 digests, expire (config TTL) and
  are revocable on logout.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.errors import (
    TOO_MANY_ATTEMPTS,
    ConflictError,
    DomainError,
    NotFoundError,
    ValidationError,
)
from app.core.security import hash_pin, hash_token, new_session_token, verify_pin
from app.core.time import iso, now_local, parse_iso, today_business_date
from app.db import session as db_session
from app.models.auth import ROLE_ADMIN, ROLE_CAFE_OWNER, ROLES, AuthSession, Cafe, User
from app.models.cash import CashShift
from app.models.catalog import Product
from app.models.expenses import Expense, ExpenseCategory
from app.models.orders import Order
from app.models.payments import Payment, PaymentMethod
from app.models.tables import CafeTable
from app.schemas.schemas import (
    AdminCafeStatsOut,
    AdminStatsOut,
    CafeCreate,
    CafeOut,
    CafeUpdate,
    OwnerDashboardOut,
    RecentOrderOut,
    UserOut,
    UserUpdate,
)
from app.services import report_service

SESSION_INVALID = "SESSION_INVALID"

# Login throttle state lives outside the request transaction: a failed login
# raises (and rolls back), so attempts must be committed separately.
SECURITY_KEY = "security"


def _read_security() -> dict[str, Any]:
    with db_session.SessionLocal() as session:
        from app.models.system import AppSetting

        row = session.get(AppSetting, (0, SECURITY_KEY))
        if row is None:
            return {}
        try:
            value = json.loads(row.value_json)
        except json.JSONDecodeError:
            return {}
        return value if isinstance(value, dict) else {}


def _write_security(values: dict[str, Any]) -> None:
    from app.models.system import AppSetting

    with db_session.SessionLocal() as session:
        row = session.get(AppSetting, (0, SECURITY_KEY))
        payload = json.dumps(values, ensure_ascii=False)
        if row is None:
            session.add(AppSetting(cafe_id=0, key=SECURITY_KEY, value_json=payload))
        else:
            row.value_json = payload
        session.commit()


def _locked_until() -> datetime | None:
    state = _read_security()
    raw = state.get("locked_until")
    if not raw:
        return None
    try:
        until = parse_iso(str(raw))
    except ValueError:
        _write_security({})
        return None
    if until <= now_local():
        _write_security({})
        return None
    return until


def _register_failure() -> None:
    state = _read_security()
    failures = int(state.get("failed_attempts") or 0) + 1
    if failures >= settings.login_max_attempts:
        _write_security(
            {
                "failed_attempts": 0,
                "locked_until": iso(
                    now_local() + timedelta(seconds=settings.login_lockout_seconds)
                ),
            }
        )
    else:
        state["failed_attempts"] = failures
        state.pop("locked_until", None)
        _write_security(state)


def _clear_failures() -> None:
    if _read_security():
        _write_security({})


# ---------------- Serialisation helpers ----------------


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        role=user.role,  # type: ignore[arg-type]
        cafe_id=user.cafe_id,
        is_active=bool(user.is_active),
        created_at=user.created_at,
    )


def cafe_out(session: Session, cafe: Cafe) -> CafeOut:
    owner = session.get(User, cafe.owner_id) if cafe.owner_id else None
    return CafeOut(
        id=cafe.id,
        name=cafe.name,
        address=cafe.address,
        owner_id=cafe.owner_id,
        owner_username=owner.username if owner else None,
        is_active=bool(cafe.is_active),
        created_at=cafe.created_at,
    )


# ---------------- Sessions ----------------


def _find_user_by_pin(session: Session, pin: str) -> User | None:
    for user in session.scalars(select(User).order_by(User.id)):
        if user.pin_hash and verify_pin(pin, user.pin_hash):
            return user
    return None


def create_session(session: Session, user: User) -> tuple[str, str]:
    token = new_session_token()
    now: datetime = now_local()
    expires_at = iso(now + timedelta(hours=settings.session_ttl_hours))
    session.add(
        AuthSession(
            token_hash=hash_token(token),
            user_id=user.id,
            created_at=iso(now),
            expires_at=expires_at,
        )
    )
    session.flush()
    return token, expires_at


def login(session: Session, pin: str) -> tuple[User, str, str]:
    until = _locked_until()
    if until is not None:
        remaining = max(1, int((until - now_local()).total_seconds()) + 1)
        raise DomainError(
            TOO_MANY_ATTEMPTS,
            f"Слишком много попыток — повторите через {remaining} с",
            status=429,
        )

    user = _find_user_by_pin(session, pin)
    if user is None:
        _register_failure()
        # The message is identical for an unknown PIN and an inactive account,
        # so it never reveals which PINs exist.
        raise DomainError("INVALID_PIN", "Неверный PIN-код", status=401)
    if not user.is_active or user.role not in ROLES:
        # Same status/code as an unknown PIN: a different response would reveal
        # that this PIN belongs to an existing (but disabled) account. A role
        # outside D-036 (e.g. a leftover "cashier") has no surface either.
        _register_failure()
        raise DomainError("INVALID_PIN", "Неверный PIN-код", status=401)

    _clear_failures()
    token, expires_at = create_session(session, user)
    return user, token, expires_at


def resolve_session(session: Session, token: str) -> User:
    row = session.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(token)))
    if row is None or row.revoked_at is not None:
        raise DomainError("UNAUTHORIZED", "Сессия недействительна — войдите снова", status=401)
    if row.expires_at <= iso(now_local()):
        raise DomainError("TOKEN_EXPIRED", "Срок сессии истёк — войдите снова", status=401)
    user = session.get(User, row.user_id)
    if user is None:
        raise DomainError("UNAUTHORIZED", "Пользователь не найден", status=401)
    if not user.is_active:
        raise DomainError("ACCOUNT_INACTIVE", "Учётная запись отключена", status=403)
    if user.role not in ROLES:
        raise DomainError("FORBIDDEN", "Для этой роли нет доступа", status=403)
    return user


def revoke_session(session: Session, token: str) -> None:
    row = session.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(token)))
    if row is not None and row.revoked_at is None:
        row.revoked_at = iso(now_local())
        session.flush()


def revoke_user_sessions(session: Session, user_id: int) -> None:
    now = iso(now_local())
    for row in session.scalars(
        select(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
    ):
        row.revoked_at = now
    session.flush()


# ---------------- Users & cafes ----------------


def list_users(session: Session) -> list[User]:
    return list(session.scalars(select(User).order_by(User.id)))


def get_user(session: Session, user_id: int) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise NotFoundError("Пользователь")
    return user


def list_cafes(session: Session) -> list[Cafe]:
    return list(session.scalars(select(Cafe).order_by(Cafe.id)))


def get_cafe(session: Session, cafe_id: int) -> Cafe:
    cafe = session.get(Cafe, cafe_id)
    if cafe is None:
        raise NotFoundError("Кафе")
    return cafe


def create_owner(session: Session, username: str, pin: str, cafe_id: int | None = None) -> User:
    if session.scalar(select(User).where(User.username == username)):
        raise ConflictError("DUPLICATE_USERNAME", "Такой логин уже существует")
    if cafe_id is not None:
        get_cafe(session, cafe_id)
    now = iso(now_local())
    user = User(
        username=username,
        pin_hash=hash_pin(pin),
        role=ROLE_CAFE_OWNER,
        is_active=1,
        cafe_id=cafe_id,
        created_at=now,
        updated_at=now,
    )
    session.add(user)
    session.flush()
    if cafe_id is not None:
        cafe = get_cafe(session, cafe_id)
        cafe.owner_id = user.id
    return user


def create_cafe(session: Session, data: CafeCreate) -> Cafe:
    """Create an independent cafe, its owner and its own baseline setup.

    A new cafe starts with zero orders, revenue and payment history. Only the
    non-financial reference rows it needs to operate (payment methods, expense
    categories, settings) are created.
    """
    from app.services import settings_service

    owner = create_owner(session, data.owner_username, data.owner_pin)
    cafe = Cafe(
        name=data.name,
        address=data.address,
        owner_id=owner.id,
        is_active=1,
        created_at=iso(now_local()),
    )
    session.add(cafe)
    session.flush()
    owner.cafe_id = cafe.id
    settings_service.seed_cafe_defaults(session, cafe.id)
    for name, kind, sort in (
        ("Naqd", "cash", 1),
        ("Karta", "non_cash", 2),
        ("Pul o'tkazmasi", "non_cash", 3),
    ):
        session.add(
            PaymentMethod(
                cafe_id=cafe.id, name=name, kind=kind, is_enabled=1, sort=sort
            )
        )
    for sort, name in enumerate(("Ijara", "Maosh", "Kommunal", "Ta'mirlash", "Boshqa")):
        session.add(
            ExpenseCategory(cafe_id=cafe.id, name=name, sort=sort, is_archived=0)
        )
    session.flush()
    return cafe


def update_cafe(session: Session, cafe_id: int, data: CafeUpdate) -> Cafe:
    cafe = get_cafe(session, cafe_id)
    if data.name is not None:
        cafe.name = data.name
    if data.address is not None:
        cafe.address = data.address
    if data.is_active is not None:
        cafe.is_active = 1 if data.is_active else 0
    if data.owner_id is not None:
        owner = get_user(session, data.owner_id)
        if owner.role != ROLE_CAFE_OWNER:
            raise ValidationError("Владельцем кафе может быть только пользователь с ролью cafe_owner")
        cafe.owner_id = owner.id
        owner.cafe_id = cafe.id
    session.flush()
    return cafe


def update_user(session: Session, user_id: int, data: UserUpdate) -> User:
    user = get_user(session, user_id)
    if data.pin is not None:
        user.pin_hash = hash_pin(data.pin)
        revoke_user_sessions(session, user.id)
    if data.cafe_id is not None:
        get_cafe(session, data.cafe_id)
        user.cafe_id = data.cafe_id
    if data.is_active is not None:
        active = bool(data.is_active)
        if not active and user.role == ROLE_ADMIN:
            active_admins = session.scalar(
                select(func.count(User.id)).where(User.role == ROLE_ADMIN, User.is_active == 1)
            )
            if (active_admins or 0) <= 1 and user.is_active:
                raise ConflictError("LAST_ADMIN", "Нельзя отключить последнего администратора")
        user.is_active = 1 if active else 0
        if not active:
            revoke_user_sessions(session, user.id)
    user.updated_at = iso(now_local())
    session.flush()
    return user


# ---------------- Dashboards ----------------


def admin_stats(session: Session) -> AdminStatsOut:
    total_cafes = int(session.scalar(select(func.count(Cafe.id))) or 0)
    active_cafes = int(
        session.scalar(select(func.count(Cafe.id)).where(Cafe.is_active == 1)) or 0
    )
    total_owners = int(
        session.scalar(select(func.count(User.id)).where(User.role == ROLE_CAFE_OWNER)) or 0
    )
    total_revenue = int(session.scalar(select(func.coalesce(func.sum(Payment.amount_minor), 0))) or 0)
    total_orders = int(session.scalar(select(func.count(Order.id))) or 0)
    total_products = int(
        session.scalar(select(func.count(Product.id)).where(Product.is_archived == 0)) or 0
    )
    return AdminStatsOut(
        total_cafes=total_cafes,
        active_cafes=active_cafes,
        total_owners=total_owners,
        total_revenue_minor=total_revenue,
        total_orders=total_orders,
        total_products=total_products,
    )


def admin_cafe_stats(session: Session) -> list[AdminCafeStatsOut]:
    """Per-cafe totals for the admin dashboard; cafes are never mixed."""
    from app.models.payments import Refund as RefundModel

    rows: list[AdminCafeStatsOut] = []
    for cafe in list_cafes(session):
        orders_count = int(
            session.scalar(
                select(func.count(Order.id)).where(Order.cafe_id == cafe.id)
            )
            or 0
        )
        paid_orders = int(
            session.scalar(
                select(func.count(Order.id)).where(
                    Order.cafe_id == cafe.id, Order.status == "paid"
                )
            )
            or 0
        )
        revenue = int(
            session.scalar(
                select(func.coalesce(func.sum(Payment.amount_minor), 0)).where(
                    Payment.cafe_id == cafe.id
                )
            )
            or 0
        )
        refunds = int(
            session.scalar(
                select(func.coalesce(func.sum(RefundModel.total_minor), 0)).where(
                    RefundModel.cafe_id == cafe.id
                )
            )
            or 0
        )
        products_count = int(
            session.scalar(
                select(func.count(Product.id)).where(
                    Product.cafe_id == cafe.id, Product.is_archived == 0
                )
            )
            or 0
        )
        tables_count = int(
            session.scalar(
                select(func.count(CafeTable.id)).where(CafeTable.cafe_id == cafe.id)
            )
            or 0
        )
        rows.append(
            AdminCafeStatsOut(
                cafe_id=cafe.id,
                name=cafe.name,
                is_active=bool(cafe.is_active),
                orders_count=orders_count,
                paid_orders=paid_orders,
                revenue_minor=revenue,
                refunds_minor=refunds,
                products_count=products_count,
                tables_count=tables_count,
            )
        )
    return rows


def owner_dashboard(session: Session, user: User) -> OwnerDashboardOut:
    if user.cafe_id is None:
        raise DomainError("NO_CAFE", "К этой учётной записи не привязано кафе", status=403)
    cafe = get_cafe(session, user.cafe_id)
    day: date = today_business_date()
    totals = report_service.daily_totals(session, day)

    orders_today = int(
        session.scalar(
            select(func.count(Order.id))
            .join(CashShift, Order.shift_id == CashShift.id)
            .where(CashShift.business_date == day.isoformat(), Order.cafe_id == cafe.id)
        )
        or 0
    )
    expenses_today = int(
        session.scalar(
            select(func.coalesce(func.sum(Expense.amount_minor), 0)).where(
                func.substr(Expense.paid_at, 1, 10) == day.isoformat(),
                Expense.cafe_id == cafe.id,
            )
        )
        or 0
    )
    products_count = int(
        session.scalar(
            select(func.count(Product.id)).where(
                Product.is_archived == 0, Product.cafe_id == cafe.id
            )
        )
        or 0
    )
    recent = list(
        session.scalars(
            select(Order)
            .where(Order.cafe_id == cafe.id)
            .order_by(Order.id.desc())
            .limit(5)
        )
    )

    return OwnerDashboardOut(
        cafe=cafe_out(session, cafe),
        today=totals,
        orders_today=orders_today,
        expenses_today_minor=expenses_today,
        net_profit_minor=totals.net_sales_minor - expenses_today,
        products_count=products_count,
        recent_orders=[RecentOrderOut.model_validate(o) for o in recent],
    )
