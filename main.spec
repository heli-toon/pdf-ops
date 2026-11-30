# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for PDF-Ops (cross-platform fallback / reference)."""

import sys
from PyInstaller.utils.hooks import collect_all

datas = [
    ("tessdata", "tessdata"),
    ("images", "images"),
    ("LICENSE.txt", "."),
]
binaries = []
hiddenimports = [
    "pymupdf",
    "cv2",
    "numpy",
    "pdf2docx",
    "openpyxl",
    "docx",
    "pptx",
    "PyPDF2",
    "pdf2image",
]

for pkg in ("flet", "flet_desktop", "pymupdf"):
    tmp_datas, tmp_bins, tmp_hidden = collect_all(pkg)
    datas += tmp_datas
    binaries += tmp_bins
    hiddenimports += tmp_hidden

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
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
    [],
    exclude_binaries=True,
    name="PDF-Ops" if sys.platform.startswith("win") else "pdf-ops",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=["icon.ico" if sys.platform.startswith("win") else "packaging/assets/icon.png"],
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="PDF-Ops" if sys.platform.startswith("win") else "pdf-ops",
)
