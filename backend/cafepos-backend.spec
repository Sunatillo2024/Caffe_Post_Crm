# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir build for the CafePOS FastAPI sidecar.

Usage (from `backend/`):
    .venv/bin/pyinstaller cafepos-backend.spec --noconfirm

The result is `dist/cafepos-backend/` with `cafepos-backend(.exe)` inside.
`scripts/build-sidecar.ps1` copies the whole onedir folder to
`desktop/src-tauri/binaries/cafepos-backend`, which Tauri bundles as a resource.
"""

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

hiddenimports = (
    collect_submodules("app")
    + collect_submodules("alembic")
    + [
        # Uvicorn chooses these through string imports at runtime.
        "uvicorn.logging",
        "uvicorn.loops.auto",
        "uvicorn.loops.asyncio",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.http.h11_impl",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan.on",
        # SQLAlchemy resolves the dialect from the `sqlite:///` URL at runtime.
        "sqlalchemy.dialects.sqlite",
        "sqlalchemy.dialects.sqlite.pysqlite",
        # FastAPI imports python-multipart lazily when a form route is used.
        "python_multipart",
        "python_multipart.multipart",
        # `zoneinfo` looks up the tzdata package only when the OS has no
        # IANA database (i.e. on Windows). Include the package and its data.
        "tzdata",
        "tzdata.zoneinfo",
    ]
)

# pywin32 is only installed on Windows; keep the import list explicit so a
# packaged Windows sidecar can always reach the printer spooler.
import sys

if sys.platform == "win32":
    hiddenimports += ["win32print", "win32api", "win32con", "pywintypes"]

datas = [
    ("alembic", "alembic"),
    ("alembic.ini", "."),
    # Windows has no system zoneinfo database; ship the full IANA dataset.
    *collect_data_files("tzdata"),
]

a = Analysis(
    ["app/main.py"],
    pathex=["."],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "playwright"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="cafepos-backend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="cafepos-backend",
)
