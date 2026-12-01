#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

VERSION="${VERSION:-1.0.0}"
WIN_PYTHON="${WIN_PYTHON:-C:\\Program Files\\Python311\\python.exe}"
ISCC_EXE="${ISCC_EXE:-C:\\Program Files\\Inno Setup 7\\ISCC.exe}"

export WINEDEBUG="${WINEDEBUG:--all}"

echo "==> [1/3] Packaging Windows bundle via Wine Python + flet pack..."
rm -rf "$ROOT_DIR/dist/windows"
mkdir -p "$ROOT_DIR/dist/windows"

wine "$WIN_PYTHON" -m flet.cli pack main.py \
  --name "PDF-Ops" \
  --onedir \
  --icon "packaging/assets/icon.ico" \
  --product-name "PDF-Ops" \
  --file-description "Offline Privacy-First PDF Studio" \
  --product-version "$VERSION" \
  --file-version "${VERSION}.0" \
  --company-name "Salay Abdul Muhaimin Kanton" \
  --copyright "Copyright (c) 2026 Salay Abdul Muhaimin Kanton" \
  --distpath "dist/windows" \
  --add-data "tessdata;tessdata" \
  --add-data "LICENSE.txt;." \
  --hidden-import "pymupdf" \
  --hidden-import "cv2" \
  --hidden-import "numpy" \
  --hidden-import "pdf2docx" \
  --hidden-import "openpyxl" \
  --hidden-import "docx" \
  --hidden-import "pptx" \
  --hidden-import "PyPDF2" \
  --hidden-import "pdf2image" \
  --yes

rm -f "$ROOT_DIR/PDF-Ops.spec"

echo "==> [2/3] Creating Windows Portable ZIP..."
PORTABLE_ZIP="$ROOT_DIR/dist/PDF-Ops-Portable-win64.zip"
rm -f "$PORTABLE_ZIP"
(cd "$ROOT_DIR/dist/windows" && zip -r -q "$PORTABLE_ZIP" "PDF-Ops")

echo "==> [3/3] Compiling InnoSetup Installer via Wine ISCC.exe..."
wine "$ISCC_EXE" "/DMyAppVersion=${VERSION}" "packaging/windows/PDF-Ops.iss"

echo "==> Done! Windows artifacts in $ROOT_DIR/dist:"
ls -lh "$ROOT_DIR/dist"/PDF-Ops* 2>/dev/null || true
