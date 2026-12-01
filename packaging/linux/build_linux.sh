#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

VERSION="${VERSION:-1.0.0}"
ARCH="amd64"
PYTHON_BIN="${PYTHON_BIN:-$ROOT_DIR/.venv/bin/python}"
FLET_BIN="${FLET_BIN:-$ROOT_DIR/.venv/bin/flet}"
DIST_LINUX="$ROOT_DIR/dist/linux"
APP_BUNDLE="$DIST_LINUX/pdf-ops"

resolve_bin() {
  local bin="$1"
  local label="$2"
  if [[ "$bin" == */* ]]; then
    if [[ ! -x "$bin" ]]; then
      echo "Error: $label not found at $bin" >&2
      exit 1
    fi
    printf '%s\n' "$bin"
  else
    command -v "$bin" 2>/dev/null || {
      echo "Error: $label '$bin' not found in PATH" >&2
      exit 1
    }
  fi
}

PYTHON_BIN="$(resolve_bin "$PYTHON_BIN" "python")"
FLET_BIN="$(resolve_bin "$FLET_BIN" "flet CLI")"

echo "==> [1/4] Generating PNG icons if missing..."
"$PYTHON_BIN" -c "
from pathlib import Path
from PIL import Image
out = Path('packaging/assets')
out.mkdir(parents=True, exist_ok=True)
im = Image.open('packaging/assets/icon.ico')
im.save(out / 'icon.png')
for sz in (48, 64, 128, 256):
    im_s = im.copy()
    im_s.thumbnail((sz, sz), Image.Resampling.LANCZOS)
    im_s.save(out / f'icon_{sz}.png')
"

echo "==> [2/4] Packaging standalone Linux bundle via flet pack..."
mkdir -p "$ROOT_DIR/dist"
rm -rf "$DIST_LINUX"

"$FLET_BIN" pack main.py \
  --name pdf-ops \
  --onedir \
  --icon packaging/assets/icon.png \
  --bundle-id pdf-ops \
  --product-name "PDF-Ops" \
  --file-description "Offline Privacy-First PDF Studio" \
  --product-version "$VERSION" \
  --distpath dist/linux \
  --add-data "tessdata:tessdata" \
  --add-data "LICENSE.txt:." \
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

rm -f "$ROOT_DIR/pdf-ops.spec"
chmod +x "$APP_BUNDLE/pdf-ops"

echo "==> [3/4] Building Debian package (.deb)..."
DEB_STAGE="$ROOT_DIR/build/deb_pkg"
DEB_OUT="$ROOT_DIR/dist/pdf-ops_${VERSION}_${ARCH}.deb"
rm -rf "$DEB_STAGE"
mkdir -p \
  "$DEB_STAGE/DEBIAN" \
  "$DEB_STAGE/opt/pdf-ops" \
  "$DEB_STAGE/usr/bin" \
  "$DEB_STAGE/usr/share/applications"

cp -a "$APP_BUNDLE/." "$DEB_STAGE/opt/pdf-ops/"
ln -sf /opt/pdf-ops/pdf-ops "$DEB_STAGE/usr/bin/pdf-ops"
install -m 0644 packaging/linux/pdf-ops.desktop "$DEB_STAGE/usr/share/applications/pdf-ops.desktop"

for sz in 48 64 128 256; do
  mkdir -p "$DEB_STAGE/usr/share/icons/hicolor/${sz}x${sz}/apps"
  install -m 0644 "packaging/assets/icon_${sz}.png" \
    "$DEB_STAGE/usr/share/icons/hicolor/${sz}x${sz}/apps/pdf-ops.png"
done

INSTALLED_KB="$(du -sk "$DEB_STAGE/opt" | awk '{print $1}')"
cat > "$DEB_STAGE/DEBIAN/control" <<EOF
Package: pdf-ops
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Installed-Size: ${INSTALLED_KB}
Maintainer: Salay Abdul Muhaimin Kanton <https://www.salayverse.netlify.app/>
Depends: libc6 (>= 2.31), libgtk-3-0, libglib2.0-0
Recommends: libreoffice-writer, libreoffice-calc, libreoffice-impress, poppler-utils
Description: Offline Privacy-First PDF Studio
 PDF-Ops is a 100% local PDF studio supporting conversion, editing,
 merging, splitting, AES-256 encryption, visual page organization,
 offline OCR, permanent redaction, signatures, form filling, diffing,
 and multi-file batch automation.
EOF

cat > "$DEB_STAGE/DEBIAN/postinst" <<'EOF'
#!/usr/bin/env bash
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
  update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
EOF
chmod 0755 "$DEB_STAGE/DEBIAN/postinst"

dpkg-deb --root-owner-group --build "$DEB_STAGE" "$DEB_OUT"

echo "==> [4/4] Building AppImage (x86_64)..."
APPIMAGE_TOOL=""
if command -v appimagetool >/dev/null 2>&1; then
  APPIMAGE_TOOL="$(command -v appimagetool)"
elif [[ -x "/tmp/appimagetool-x86_64.AppImage" ]]; then
  APPIMAGE_TOOL="/tmp/appimagetool-x86_64.AppImage"
elif [[ -x "$HOME/.local/bin/appimagetool" ]]; then
  APPIMAGE_TOOL="$HOME/.local/bin/appimagetool"
fi

if [[ -n "$APPIMAGE_TOOL" ]]; then
  APPDIR="$ROOT_DIR/build/PDF-Ops.AppDir"
  rm -rf "$APPDIR"
  mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/applications" "$APPDIR/usr/share/icons/hicolor/256x256/apps"
  cp -a "$APP_BUNDLE/." "$APPDIR/usr/bin/"
  install -m 0644 packaging/linux/pdf-ops.desktop "$APPDIR/pdf-ops.desktop"
  sed -i 's|^Exec=.*|Exec=pdf-ops %f|' "$APPDIR/pdf-ops.desktop"
  install -m 0644 "$APPDIR/pdf-ops.desktop" "$APPDIR/usr/share/applications/pdf-ops.desktop"
  install -m 0644 packaging/assets/icon_256.png "$APPDIR/pdf-ops.png"
  install -m 0644 packaging/assets/icon_256.png "$APPDIR/.DirIcon"
  install -m 0644 packaging/assets/icon_256.png "$APPDIR/usr/share/icons/hicolor/256x256/apps/pdf-ops.png"

  cat > "$APPDIR/AppRun" <<'EOF'
#!/usr/bin/env bash
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export FLET_APP_ID="pdf-ops"
exec "$HERE/usr/bin/pdf-ops" "$@"
EOF
  chmod +x "$APPDIR/AppRun"

  APPIMAGE_ARGS=()
  if [[ -f "/tmp/runtime-x86_64" ]]; then
    APPIMAGE_ARGS+=(--runtime-file "/tmp/runtime-x86_64")
  fi
  APPIMAGE_EXTRACT_AND_RUN=1 ARCH=x86_64 "$APPIMAGE_TOOL" "${APPIMAGE_ARGS[@]}" "$APPDIR" "$ROOT_DIR/dist/PDF-Ops-x86_64.AppImage"
  chmod +x "$ROOT_DIR/dist/PDF-Ops-x86_64.AppImage"
else
  echo "Warning: appimagetool not found; skipping .AppImage generation (install appimagetool or place it at /tmp/appimagetool-x86_64.AppImage)."
fi

echo "==> Done! Artifacts in $ROOT_DIR/dist:"
ls -lh "$ROOT_DIR/dist"
