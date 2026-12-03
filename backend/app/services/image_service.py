"""Local product image storage (D-038).

Photos are validated by magic bytes (not just the filename), size-capped, and
stored under ``<data_dir>/images/products``. The database keeps only the file
name, so moving the data directory never breaks the reference. Serving is
read-only through a static mount; nothing here contacts the network.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.core import tenant
from app.core.errors import NotFoundError, ValidationError
from app.models.catalog import Product

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_FILENAME = 120
_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def _detect_extension(data: bytes) -> str | None:
    """Return the canonical extension from the file's magic bytes."""
    if len(data) >= 3 and data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def _invalid(message: str) -> ValidationError:
    return ValidationError(message, [{"field": "file", "message": message}])


def image_dir() -> Path:
    path = settings.image_dir
    path.mkdir(parents=True, exist_ok=True)
    return path


def safe_image_path(filename: str) -> Path:
    """Resolve a stored file name without allowing path traversal."""
    if not filename or len(filename) > MAX_FILENAME or not _SAFE_NAME.match(filename):
        raise NotFoundError("Изображение")
    base = image_dir().resolve()
    candidate = (base / filename).resolve()
    if candidate.parent != base:
        raise NotFoundError("Изображение")
    return candidate


def save_product_image(session: Session, product_id: int, data: bytes) -> Product:
    product = tenant.get_scoped(session, Product, product_id, "Товар")
    if product.is_archived:
        raise NotFoundError("Товар")

    if not data:
        raise _invalid("Файл пуст")
    if len(data) > MAX_IMAGE_BYTES:
        raise _invalid("Размер изображения не должен превышать 5 МБ")
    extension = _detect_extension(data)
    if extension is None:
        raise _invalid("Допустимы только форматы JPG, PNG или WEBP")

    filename = f"p{product_id}-{uuid.uuid4().hex}.{extension}"
    target = safe_image_path(filename)
    target.write_bytes(data)

    previous = product.image_path
    product.image_path = filename
    session.flush()

    # Remove the replaced file only after the new one is durable.
    if previous and previous != filename:
        try:
            safe_image_path(previous).unlink(missing_ok=True)
        except (NotFoundError, OSError):
            pass
    return product


def remove_product_image(session: Session, product_id: int) -> Product:
    product = tenant.get_scoped(session, Product, product_id, "Товар")
    if product.is_archived:
        raise NotFoundError("Товар")
    previous = product.image_path
    product.image_path = None
    session.flush()
    if previous:
        try:
            safe_image_path(previous).unlink(missing_ok=True)
        except (NotFoundError, OSError):
            pass
    return product
