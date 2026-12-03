"""Unified error model (API_CONTRACT.md §1).

Every business-rule violation raises `DomainError` with a machine-readable
`code`; a FastAPI exception handler turns it into
`{"detail", "code", "field_errors"}`.
"""

from __future__ import annotations

from typing import Any


class DomainError(Exception):
    def __init__(self, code: str, detail: str, status: int = 400, field_errors: list[dict[str, str]] | None = None):
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.status = status
        self.field_errors = field_errors or []


class NotFoundError(DomainError):
    def __init__(self, entity: str, detail: str | None = None):
        super().__init__("NOT_FOUND", detail or f"{entity} не найден(а)", status=404)


class ConflictError(DomainError):
    def __init__(self, code: str, detail: str):
        super().__init__(code, detail, status=409)


class ValidationError(DomainError):
    def __init__(self, detail: str, field_errors: list[dict[str, Any]] | None = None):
        super().__init__("VALIDATION_ERROR", detail, status=422, field_errors=field_errors)


# Common codes (BUSINESS_RULES.md)
NO_OPEN_SHIFT = "NO_OPEN_SHIFT"
SHIFT_ALREADY_OPEN = "SHIFT_ALREADY_OPEN"
SHIFT_CLOSED = "SHIFT_CLOSED"
OUTSTANDING_EXCEEDED = "OUTSTANDING_EXCEEDED"
REFUND_EXCEEDED = "REFUND_EXCEEDED"
NEGATIVE_STOCK = "NEGATIVE_STOCK"
ORDER_NOT_PAYABLE = "ORDER_NOT_PAYABLE"
IDEMPOTENCY_CONFLICT = "IDEMPOTENCY_CONFLICT"
BACKUP_INVALID = "BACKUP_INVALID"
DISCOUNT_PIN_REQUIRED = "DISCOUNT_PIN_REQUIRED"
INVALID_DISCOUNT_PIN = "INVALID_DISCOUNT_PIN"
TOO_MANY_ATTEMPTS = "TOO_MANY_ATTEMPTS"
