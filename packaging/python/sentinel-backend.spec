# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Sentinel NVR standalone backend (onedir)."""

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

block_cipher = None

ultralytics_datas = collect_data_files("ultralytics")
app_hidden = collect_submodules("app")
uvicorn_hidden = [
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
]

a = Analysis(
    ["../../backend/run_server.py"],
    pathex=["../../backend"],
    binaries=[],
    datas=ultralytics_datas,
    hiddenimports=app_hidden + uvicorn_hidden + ["sqlalchemy.dialects.sqlite", "bcrypt", "jwt", "psutil"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="sentinel-backend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="sentinel-backend",
)
