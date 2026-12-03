"""Security helpers: constant-time token checks and PIN hashing (stdlib only)."""

from __future__ import annotations

import hashlib
import hmac
import secrets

_PBKDF2_ROUNDS = 310_000

# V-11: one policy shared by settings writes and discount authorization.
DISCOUNT_PIN_MIN_LENGTH = 4
DISCOUNT_PIN_MAX_LENGTH = 12


def validate_discount_pin(pin: str) -> str:
    """Normalise and validate a discount PIN.

    The same bounds are used by `DiscountIn.pin`, so a PIN that can be saved
    can always be used to authorise a discount.
    """
    if not isinstance(pin, str):
        raise TypeError("PIN должен быть текстом")
    pin = pin.strip()
    if len(pin) < DISCOUNT_PIN_MIN_LENGTH:
        raise ValueError(
            f"PIN должен содержать не менее {DISCOUNT_PIN_MIN_LENGTH} символов"
        )
    if len(pin) > DISCOUNT_PIN_MAX_LENGTH:
        raise ValueError(
            f"PIN должен содержать не более {DISCOUNT_PIN_MAX_LENGTH} символов"
        )
    return pin


def constant_time_equal(a: str, b: str) -> bool:
    """Compare two strings without short-circuiting (timing-safe)."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def check_token(provided: str | None, expected: str) -> bool:
    if not provided:
        return False
    return constant_time_equal(provided, expected)


def hash_pin(pin: str) -> str:
    """PBKDF2-HMAC-SHA256 hash of the admin PIN: `pbkdf2$<rounds>$<salt>$<digest>`."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), bytes.fromhex(salt), _PBKDF2_ROUNDS)
    return f"pbkdf2${_PBKDF2_ROUNDS}${salt}${digest.hex()}"


def verify_pin(pin: str, stored: str | None) -> bool:
    if not stored:
        return True  # no PIN configured → allowed (see BUSINESS_RULES D2)
    try:
        algo, rounds_s, salt, digest = stored.split("$")
        if algo != "pbkdf2":
            return False
        computed = hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), bytes.fromhex(salt), int(rounds_s))
        return constant_time_equal(computed.hex(), digest)
    except (ValueError, AttributeError):
        return False


def new_token() -> str:
    """Random API token (used by the shell per launch)."""
    return secrets.token_hex(32)


def new_session_token() -> str:
    """Opaque session token handed to the client after a successful login."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """SHA-256 digest of a session token — only the digest is stored."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
