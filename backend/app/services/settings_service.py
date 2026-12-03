"""Key-value settings service (DATABASE_SCHEMA §2.7)."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.core import tenant
from app.core.errors import ValidationError
from app.core.security import (
    DISCOUNT_PIN_MAX_LENGTH,
    DISCOUNT_PIN_MIN_LENGTH,
    hash_pin,
    validate_discount_pin,
)
from app.models.system import AppSetting

DEFAULTS: dict[str, dict[str, Any]] = {
    "cafe": {"name": "Choyxona", "address": "", "phone": ""},
    "currency": {"code": "KGS", "decimals": 2},
    "language": {"code": "ru"},
    "printer": {
        # `transport` selects who sends the job to the printer:
        #   browser → the workstation's browser print dialog (works over Wi-Fi
        #             when the backend runs on another machine),
        #   native  → ESC/POS straight to the Windows spooler from the backend
        #             process (only meaningful when the backend runs on the
        #             Windows machine that owns the printer).
        "transport": "browser",
        "enabled": False,
        "auto_print": False,
        "queue_name": "",
        "width_mm": 80,
        "copies": 1,
    },
    "receipt": {"footer": "СПАСИБО! Приходите ещё.", "show_tax": False},
    "telegram": {"bot_token_enc": "", "owner_chat_id": "", "report_time": "21:00", "enabled": False},
    "backup": {"interval_hours": 4, "retention_days": 14},
    "pos": {
        "allow_negative_stock": False,
        "discount_pin_enabled": True,
        "pin_hash": None,
        "pin_length": None,
    },
}

PUBLIC_SECTIONS = {"cafe", "currency", "language", "printer", "receipt", "backup", "pos"}


# ------------------------------------------------------------
# Per-section allow-list (audit H-11): only known keys with valid types may
# be written. Unknown keys and secret material such as `pin_hash` are rejected
# instead of being merged into the stored JSON.
# ------------------------------------------------------------


def _as_str(max_len: int, *, allow_empty: bool = True) -> Callable[[Any], str]:
    def check(value: Any) -> str:
        if not isinstance(value, str):
            raise TypeError("должно быть текстом")
        value = value.strip()
        if not allow_empty and not value:
            raise ValueError("не может быть пустым")
        if len(value) > max_len:
            raise ValueError(f"слишком длинно (максимум {max_len})")
        return value

    return check


def _as_int(minimum: int, maximum: int) -> Callable[[Any], int]:
    def check(value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError("должно быть целым числом")
        if not minimum <= value <= maximum:
            raise ValueError(f"должно быть в диапазоне {minimum}..{maximum}")
        return value

    return check


def _as_number(minimum: float, maximum: float) -> Callable[[Any], float]:
    def check(value: Any) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError("должно быть числом")
        if not minimum <= float(value) <= maximum:
            raise ValueError(f"должно быть в диапазоне {minimum}..{maximum}")
        return float(value)

    return check


def _as_bool() -> Callable[[Any], bool]:
    def check(value: Any) -> bool:
        if not isinstance(value, bool):
            raise TypeError("должно быть true/false")
        return value

    return check


def _as_one_of(choices: set[str]) -> Callable[[Any], str]:
    def check(value: Any) -> str:
        if not isinstance(value, str) or value not in choices:
            raise ValueError(f"должно быть одним из {sorted(choices)}")
        return value

    return check


def _as_choice(choices: set[int]) -> Callable[[Any], int]:
    def check(value: Any) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value not in choices:
            raise ValueError(f"должно быть одним из {sorted(choices)}")
        return value

    return check


SECTION_RULES: dict[str, dict[str, Callable[[Any], Any]]] = {
    "cafe": {
        "name": _as_str(128, allow_empty=False),
        "address": _as_str(255),
        "phone": _as_str(32),
    },
    "currency": {"code": _as_str(8, allow_empty=False), "decimals": _as_int(0, 2)},
    "language": {"code": _as_str(8, allow_empty=False)},
    "printer": {
        "transport": _as_one_of({"browser", "native"}),
        "enabled": _as_bool(),
        "auto_print": _as_bool(),
        "queue_name": _as_str(128),
        "width_mm": _as_choice({58, 80}),
        "copies": _as_int(1, 5),
    },
    "receipt": {"footer": _as_str(255), "show_tax": _as_bool()},
    "backup": {
        "interval_hours": _as_number(0.5, 72),
        "retention_days": _as_int(1, 365),
    },
    "pos": {
        "allow_negative_stock": _as_bool(),
        "discount_pin_enabled": _as_bool(),
        # `pin` is converted to `pin_hash` before validation; `pin_hash` itself
        # is intentionally NOT allowed here (write-only secret, DP4).
    },
}


def _validate(key: str, values: dict[str, Any]) -> dict[str, Any]:
    rules = SECTION_RULES.get(key, {})
    errors: list[dict[str, str]] = []
    clean: dict[str, Any] = {}
    for name, value in values.items():
        rule = rules.get(name)
        if rule is None:
            errors.append(
                {
                    "field": f"{key}.{name}",
                    "message": "недопустимый ключ настройки",
                }
            )
            continue
        try:
            clean[name] = rule(value)
        except (TypeError, ValueError) as exc:
            errors.append({"field": f"{key}.{name}", "message": str(exc)})
    if errors:
        raise ValidationError("Некорректное значение настройки", errors)
    return clean


def _owner(session: Session, cafe_id: int | None) -> int:
    return int(cafe_id) if cafe_id is not None else tenant.cafe_id(session)


def get_section(session: Session, key: str, cafe_id: int | None = None) -> dict[str, Any]:
    defaults = dict(DEFAULTS.get(key, {}))
    row = session.get(AppSetting, (_owner(session, cafe_id), key))
    if row is None:
        return defaults
    try:
        stored = json.loads(row.value_json)
    except json.JSONDecodeError:
        return defaults
    if not isinstance(stored, dict):
        return defaults
    # Keys added after a config was stored (e.g. `printer.transport`) must
    # appear with their default instead of forcing every caller to guess.
    return {**defaults, **stored}


def _redact(key: str, values: dict[str, Any]) -> dict[str, Any]:
    """Never return secret material from the settings API (DP4)."""
    if key != "pos":
        return values
    redacted = {k: v for k, v in values.items() if k not in ("pin_hash", "pin_length")}
    pin_hash = values.get("pin_hash")
    redacted["pin_set"] = bool(pin_hash)
    # A config written before V-11 may have a PIN that the discount endpoint
    # cannot accept. The length of such a legacy PIN is unknowable from the
    # hash, so it is reported as needing a reset: the UI can ask the owner to
    # re-save it, and the discount endpoint still verifies the old hash.
    needs_reset = False
    if pin_hash:
        length = values.get("pin_length")
        if length is None:
            needs_reset = True
        else:
            try:
                needs_reset = not (
                    DISCOUNT_PIN_MIN_LENGTH <= int(length) <= DISCOUNT_PIN_MAX_LENGTH
                )
            except (TypeError, ValueError):
                needs_reset = True
    redacted["pin_needs_reset"] = needs_reset
    return redacted


def set_section(
    session: Session, key: str, values: dict[str, Any], cafe_id: int | None = None
) -> dict[str, Any]:
    if key not in PUBLIC_SECTIONS:
        raise ValueError(f"неизвестный раздел настроек: {key}")
    owner_cafe = _owner(session, cafe_id)
    values = dict(values)
    pin: str | None = None
    pin_provided = False
    if key == "pos" and "pin" in values:
        pin_provided = True
        raw_pin = values.pop("pin")
        if not isinstance(raw_pin, str):
            raise ValidationError(
                "Неверный PIN-код",
                [{"field": "pos.pin", "message": "должно быть текстом"}],
            )
        pin = raw_pin.strip()
        if pin:
            try:
                pin = validate_discount_pin(pin)
            except (TypeError, ValueError) as exc:
                raise ValidationError(
                    "Неверный PIN-код",
                    [{"field": "pos.pin", "message": str(exc)}],
                ) from exc
        elif raw_pin:
            # Whitespace-only input is not a request to clear the PIN.
            raise ValidationError(
                "Неверный PIN-код",
                [
                    {
                        "field": "pos.pin",
                        "message": (
                            f"PIN должен содержать не менее {DISCOUNT_PIN_MIN_LENGTH} символов"
                        ),
                    }
                ],
            )
    clean = _validate(key, values)
    if key == "pos" and pin_provided:
        # An empty value clears the PIN; anything else is already validated.
        clean["pin_hash"] = hash_pin(pin) if pin else None
        clean["pin_length"] = len(pin) if pin else None
    merged = {**get_section(session, key, owner_cafe), **clean}
    row = session.get(AppSetting, (owner_cafe, key))
    if row is None:
        row = AppSetting(
            cafe_id=owner_cafe, key=key, value_json=json.dumps(merged, ensure_ascii=False)
        )
        session.add(row)
    else:
        row.value_json = json.dumps(merged, ensure_ascii=False)
    session.flush()
    return _redact(key, merged)


def get_public_section(
    session: Session, key: str, cafe_id: int | None = None
) -> dict[str, Any]:
    if key not in PUBLIC_SECTIONS:
        raise ValueError(f"неизвестный раздел настроек: {key}")
    return _redact(key, get_section(session, key, cafe_id))


def get_all_public(session: Session, cafe_id: int | None = None) -> dict[str, Any]:
    return {k: get_public_section(session, k, cafe_id) for k in sorted(PUBLIC_SECTIONS)}


def seed_cafe_defaults(session: Session, cafe_id: int) -> None:
    """Write the default settings rows for a newly created cafe."""
    for key, values in DEFAULTS.items():
        session.add(
            AppSetting(
                cafe_id=cafe_id,
                key=key,
                value_json=json.dumps(values, ensure_ascii=False),
            )
        )
    session.flush()
