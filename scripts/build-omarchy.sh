#!/usr/bin/env bash
# Build the baseline Omarchy Linux x86_64 native lazycamp executable and self-contained
# Omarchy release tarball (binary + Papercraft/Arcade theme-adaptable icons + launcher).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BLOOD="${BLOOD_BIN:-$(command -v blood 2>/dev/null || echo "$HOME/.blood/bin/blood")}"
OUT_DIR="$ROOT/dist"
STAGE="$ROOT/build/omarchy-bundle"
mkdir -p "$OUT_DIR"

cd "$ROOT"
echo "[omarchy-build] Running blood check..."
"$BLOOD" check

echo "[omarchy-build] Compiling native Omarchy Linux x86_64 binary..."
"$BLOOD" build lazycamp.main --release --opt 2 -o "$OUT_DIR/lazycamp-omarchy-linux-x86_64"

if command -v rsvg-convert >/dev/null 2>&1; then
  rsvg-convert -w 256 -h 256 "$ROOT/assets/icon.svg" -o "$ROOT/assets/icon-256.png"
  rsvg-convert -w 256 -h 256 "$ROOT/assets/icon-logo.svg" -o "$ROOT/assets/icon-logo-256.png"
fi

echo "[omarchy-build] Packaging Omarchy release bundle with theme-adaptable icons..."
rm -rf "$STAGE"
mkdir -p "$STAGE/lazycamp-omarchy-linux-x86_64/assets/omarchy/icons/papercraft" \
         "$STAGE/lazycamp-omarchy-linux-x86_64/assets/omarchy/icons/arcade" \
         "$STAGE/lazycamp-omarchy-linux-x86_64/assets/omarchy/icons/cutout"

cp -f "$OUT_DIR/lazycamp-omarchy-linux-x86_64" "$STAGE/lazycamp-omarchy-linux-x86_64/lazycamp"
chmod +x "$STAGE/lazycamp-omarchy-linux-x86_64/lazycamp"
cp -f "$ROOT/scripts/install-omarchy.sh" "$STAGE/lazycamp-omarchy-linux-x86_64/install-omarchy.sh"
chmod +x "$STAGE/lazycamp-omarchy-linux-x86_64/install-omarchy.sh"
cp -f "$ROOT/assets/icon.svg" "$ROOT/assets/icon-logo.svg" "$STAGE/lazycamp-omarchy-linux-x86_64/assets/"
[ -f "$ROOT/assets/icon-256.png" ] && cp -f "$ROOT/assets/icon-256.png" "$STAGE/lazycamp-omarchy-linux-x86_64/assets/"
[ -f "$ROOT/assets/icon-logo-256.png" ] && cp -f "$ROOT/assets/icon-logo-256.png" "$STAGE/lazycamp-omarchy-linux-x86_64/assets/"
cp -f "$ROOT/assets/omarchy/icons/papercraft"/*.svg.tpl "$STAGE/lazycamp-omarchy-linux-x86_64/assets/omarchy/icons/papercraft/"
cp -f "$ROOT/assets/omarchy/icons/arcade"/*.svg.tpl "$STAGE/lazycamp-omarchy-linux-x86_64/assets/omarchy/icons/arcade/"
cp -f "$ROOT/assets/omarchy/icons/cutout"/*.svg.tpl "$STAGE/lazycamp-omarchy-linux-x86_64/assets/omarchy/icons/cutout/"
[ -f "$ROOT/README.md" ] && cp -f "$ROOT/README.md" "$STAGE/lazycamp-omarchy-linux-x86_64/"
[ -f "$ROOT/LICENSE" ] && cp -f "$ROOT/LICENSE" "$STAGE/lazycamp-omarchy-linux-x86_64/"

tar -C "$STAGE" -czf "$OUT_DIR/lazycamp-omarchy-linux-x86_64.tar.gz" lazycamp-omarchy-linux-x86_64

ls -lh "$OUT_DIR/lazycamp-omarchy-linux-x86_64" "$OUT_DIR/lazycamp-omarchy-linux-x86_64.tar.gz"
file "$OUT_DIR/lazycamp-omarchy-linux-x86_64"
echo "[omarchy-build] Done: $OUT_DIR/lazycamp-omarchy-linux-x86_64 (+ tarball with Omarchy icons)"
