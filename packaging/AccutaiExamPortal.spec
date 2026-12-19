# -*- mode: python ; coding: utf-8 -*-
import os

ROOT_DIR = os.path.abspath(os.path.join(SPECPATH, ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
FRONTEND_DIST_DIR = os.path.join(ROOT_DIR, "frontend", "dist")

a = Analysis(
    [os.path.join(BACKEND_DIR, "desktop_launcher.py")],
    pathex=[BACKEND_DIR],
    binaries=[],
    datas=[
        (FRONTEND_DIST_DIR, "frontend_dist"),
    ],
    hiddenimports=[
        "app",
        "auth",
        "config",
        "db",
        "seed",
        "routes.admin",
        "routes.student",
        "services.exam_service",
        "services.excel_service",
        "services.pdf_service",
        "uvicorn.logging",
        "uvicorn.loops",
        "uvicorn.loops.auto",
        "uvicorn.protocols",
        "uvicorn.protocols.http",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan",
        "uvicorn.lifespan.on",
        "multipart",
        "python_multipart",
        "openpyxl",
        "reportlab",
        "psycopg",
        "psycopg_binary",
        "tzdata",
        "tkinter",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="AccutaiExamPortal",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(SPECPATH, "accutai.ico"),
)
