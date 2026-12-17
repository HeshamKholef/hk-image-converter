#!/bin/bash
# Build hk-image-converter_<version>_all.deb into dist/
set -euo pipefail
VERSION="${1:-1.3.0}"
cd "$(dirname "$0")"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
chmod 755 "$STAGE"
# Binary assets may ship base64-encoded (*.png.b64) — decode if PNG missing.
for b in assets/heshamkholef-logo.png.b64 assets/icons/*.png.b64; do
  [ -f "$b" ] || continue
  png="${b%.b64}"
  [ -f "$png" ] || base64 -d "$b" > "$png"
done
mkdir -p "$STAGE/DEBIAN" "$STAGE/usr/bin" \
  "$STAGE/usr/lib/hk-image-converter" \
  "$STAGE/usr/share/applications" \
  "$STAGE/usr/share/doc/hk-image-converter"
for s in 48 64 128 256 512; do
  mkdir -p "$STAGE/usr/share/icons/hicolor/${s}x${s}/apps"
  cp "assets/icons/hk-image-converter-${s}.png" \
     "$STAGE/usr/share/icons/hicolor/${s}x${s}/apps/hk-image-converter.png"
done
install -m755 hk-image-converter "$STAGE/usr/bin/hk-image-converter"
install -m644 hkcore.py "$STAGE/usr/lib/hk-image-converter/hkcore.py"
mkdir -p "$STAGE/usr/lib/hk-image-converter/assets"
install -m644 assets/heshamkholef-logo.png \
  "$STAGE/usr/lib/hk-image-converter/assets/heshamkholef-logo.png"
install -m644 hk-image-converter.desktop \
  "$STAGE/usr/share/applications/hk-image-converter.desktop"
install -m644 README.md "$STAGE/usr/share/doc/hk-image-converter/README.md"
cat > "$STAGE/DEBIAN/control" <<CONTROL
Package: hk-image-converter
Version: $VERSION
Section: graphics
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-pil, python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1, python3-cryptography
Maintainer: Hesham Kholef <info@heshamkholef.com>
Homepage: https://www.heshamkholef.com
Description: Convert, edit, watermark, sign and encrypt photos
 One photo or a whole folder: format conversion, resize, rotate/flip,
 crop, filters, blur, borders, batch watermark, EXIF signature,
 password + Master Key encryption, batch rename, favicon/contact-sheet tools,
 duplicate finder and secret messages. Local only, no network.
CONTROL
find "$STAGE" -type d -exec chmod 755 {} +
mkdir -p dist
dpkg-deb --build --root-owner-group "$STAGE" \
  "dist/hk-image-converter_${VERSION}_all.deb"
ls -lh dist/
