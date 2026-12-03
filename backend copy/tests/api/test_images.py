"""Product image upload / replace / delete / serving (D-038)."""

from __future__ import annotations

from pathlib import Path

from app.config import settings
from app.services.image_service import MAX_IMAGE_BYTES

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
WEBP = b"RIFF" + (32).to_bytes(4, "little") + b"WEBP" + b"\x00" * 32


def _upload(client, product_id: int, data: bytes, filename: str = "photo.png", content_type: str = "image/png"):
    return client.post(
        f"/api/v1/products/{product_id}/image",
        files={"file": (filename, data, content_type)},
    )


def test_upload_png_stores_file_and_serves_it(pos_client, product_factory):
    product = product_factory("Чай с фото")
    response = _upload(pos_client, product["id"], PNG)
    assert response.status_code == 200, response.text
    path = response.json()["image_path"]
    assert path and path.endswith(".png")

    stored = Path(settings.image_dir) / path
    assert stored.is_file()
    assert stored.read_bytes() == PNG

    served = pos_client.get(f"/api/v1/media/products/{path}")
    assert served.status_code == 200
    assert served.content == PNG
    assert served.headers["x-content-type-options"] == "nosniff"


def test_accepts_jpeg_and_webp(pos_client, product_factory):
    product = product_factory("Кофе")
    assert _upload(pos_client, product["id"], JPEG, "a.jpg", "image/jpeg").status_code == 200
    assert _upload(pos_client, product["id"], WEBP, "a.webp", "image/webp").status_code == 200


def test_rejects_non_image_and_empty(pos_client, product_factory):
    product = product_factory("Сомса")
    bad = _upload(pos_client, product["id"], b"not an image", "x.png", "image/png")
    assert bad.status_code == 422
    assert bad.json()["code"] == "VALIDATION_ERROR"
    empty = _upload(pos_client, product["id"], b"", "x.png", "image/png")
    assert empty.status_code == 422


def test_rejects_oversized(pos_client, product_factory):
    product = product_factory("Плов")
    response = _upload(pos_client, product["id"], PNG + b"\x00" * MAX_IMAGE_BYTES)
    assert response.status_code == 422


def test_replace_removes_previous_file(pos_client, product_factory):
    product = product_factory("Компот")
    first = _upload(pos_client, product["id"], PNG).json()["image_path"]
    second = _upload(pos_client, product["id"], JPEG, "b.jpg", "image/jpeg").json()["image_path"]
    assert first != second
    assert not (Path(settings.image_dir) / first).exists()
    assert (Path(settings.image_dir) / second).is_file()


def test_delete_clears_path_and_file(pos_client, product_factory):
    product = product_factory("Сырники")
    path = _upload(pos_client, product["id"], PNG).json()["image_path"]
    response = pos_client.delete(f"/api/v1/products/{product['id']}/image")
    assert response.status_code == 200
    assert response.json()["image_path"] is None
    assert not (Path(settings.image_dir) / path).exists()


def test_upload_requires_owner_session(auth, product_factory):
    # `auth` has only the transport token; no bearer session.
    response = auth_post_without_session(auth, product_factory)
    assert response.status_code in (401, 403)


def auth_post_without_session(auth, product_factory):
    # The product_factory fixture needs a session, so create it separately.
    from fastapi.testclient import TestClient

    from app.main import create_app

    with TestClient(create_app(run_migrations_on_start=False)) as c:
        c.headers.update(auth)
        return c.post(
            "/api/v1/products/1/image",
            files={"file": ("x.png", PNG, "image/png")},
        )


def test_static_route_rejects_traversal(pos_client):
    response = pos_client.get("/api/v1/media/products/..%2F..%2Fcafepos.db")
    assert response.status_code in (404, 400)
