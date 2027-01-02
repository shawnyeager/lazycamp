#!/usr/bin/env bash
# Omarchy Linux (and XDG Linux) installer for lazycamp.
# Works both from a source checkout (using dist/) and from an extracted release tarball.
# Installs ~/.local/bin/lazycamp (plus lazycamp.com for the APE), theme-adaptable Omarchy icon templates
# (Papercraft + Arcade), fallback Original icons, and the Omarchy TUI desktop launcher entry.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
if [ -d "$SCRIPT_DIR/assets" ] && [ -x "$SCRIPT_DIR/lazycamp" ]; then
  ROOT="$SCRIPT_DIR"
  SRC="$SCRIPT_DIR/lazycamp"
  MODE="bundle"
else
  ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
  MODE="${1:-native}"
  if [ "$MODE" = "cosmo" ] || [ "$MODE" = "ape" ]; then
    SRC="$ROOT/dist/lazycamp.com"
  else
    SRC="$ROOT/dist/lazycamp-omarchy-linux-x86_64"
    if [ ! -x "$SRC" ] && [ -x "$ROOT/dist/lazycamp.com" ]; then
      SRC="$ROOT/dist/lazycamp.com"
      MODE="cosmo"
    fi
  fi
fi

if [ ! -x "$SRC" ]; then
  echo "Binary not found at $SRC. Run scripts/build-omarchy.sh or scripts/build-cosmo.sh first." >&2
  exit 1
fi

BIN_DIR="$HOME/.local/bin"
APP_DIR="$HOME/.local/share/applications"
HICOLOR="$HOME/.local/share/icons/hicolor"
OMARCHY_ICONS="$HOME/.config/omarchy/icons"

# install.sh writes the same script, so each installer recognizes an APE install by the other.
ape_command() {
  local quoted
  quoted="$(printf '%s\n' "$BIN_DIR/lazycamp.com" | sed "s/'/'\\\\''/g")"
  printf '#!/bin/sh\nexec /bin/sh '\''%s'\'' "$@"\n' "$quoted"
}

# Quote $1 as one argument of a desktop entry's Exec key. The specification escapes ", `, $ and \ inside the
# quotes, then escapes every backslash again because Exec is a string value, and writes % as %%.
desktop_quote() {
  printf '"%s"' "$(printf '%s\n' "$1" | sed -e 's/[\\"`$]/\\&/g' -e 's/\\/\\\\/g' -e 's/%/%%/g')"
}

mkdir -p "$BIN_DIR" "$APP_DIR"
if [[ "$SRC" == *.com ]]; then
  # Without APE binfmt support, the kernel rejects a direct execve of the APE ("Exec format error"), so a
  # desktop launcher could not start it. Install lazycamp as a script that starts the APE beside it.
  # Rename both into place, because writing into a file that is running can fail or crash it.
  STAGED="$BIN_DIR/.lazycamp.$$"
  trap 'rm -f "$STAGED"' EXIT
  cp -f "$SRC" "$STAGED"
  chmod +x "$STAGED"
  mv -f "$STAGED" "$BIN_DIR/lazycamp.com"
  ape_command >"$STAGED"
  chmod +x "$STAGED"
  mv -f "$STAGED" "$BIN_DIR/lazycamp"
else
  # lazycamp.com is ours to remove only if lazycamp is the script from an earlier APE install.
  UNUSED_APE=""
  if [ -f "$BIN_DIR/lazycamp" ] && ape_command | cmp -s - "$BIN_DIR/lazycamp"; then
    UNUSED_APE="$BIN_DIR/lazycamp.com"
  fi
  cp -f "$SRC" "$BIN_DIR/lazycamp"
  chmod +x "$BIN_DIR/lazycamp"
  [ -z "$UNUSED_APE" ] || rm -f "$UNUSED_APE"
fi

IS_OMARCHY=0
if command -v omarchy-theme-set-icons >/dev/null 2>&1 || [ -d "$HOME/.local/state/omarchy" ]; then
  IS_OMARCHY=1
fi

# 1. Install Omarchy theme-adaptable icon templates (Papercraft + Arcade + Cutout)
if [ -d "$ROOT/assets/omarchy/icons" ]; then
  for set_name in papercraft arcade cutout; do
    if [ -d "$ROOT/assets/omarchy/icons/$set_name" ]; then
      mkdir -p "$OMARCHY_ICONS/$set_name"
      cp -f "$ROOT/assets/omarchy/icons/$set_name"/*.svg.tpl "$OMARCHY_ICONS/$set_name/"
    fi
  done
fi

# 2. Install fallback static icons cleanly:
#    On Omarchy, place fallback PNGs in hicolor/256x256/apps/ (used by the "Original" icon set)
#    so we NEVER shadow the hicolor/scalable/apps/lazycamp*.svg symlinks managed by omarchy-theme-set-icons.
if [ "$IS_OMARCHY" = "1" ]; then
  mkdir -p "$HICOLOR/256x256/apps"
  for name in lazycamp lazycamp-logo; do
    # Remove any non-symlink regular file that would block Omarchy's themed symlink
    if [ -f "$HICOLOR/scalable/apps/${name}.svg" ] && [ ! -L "$HICOLOR/scalable/apps/${name}.svg" ]; then
      rm -f "$HICOLOR/scalable/apps/${name}.svg"
    fi
  done
  if [ -f "$ROOT/assets/icon-256.png" ]; then
    cp -f "$ROOT/assets/icon-256.png" "$HICOLOR/256x256/apps/lazycamp.png"
  elif command -v rsvg-convert >/dev/null 2>&1 && [ -f "$ROOT/assets/icon.svg" ]; then
    rsvg-convert -w 256 -h 256 "$ROOT/assets/icon.svg" -o "$HICOLOR/256x256/apps/lazycamp.png"
  fi
  if [ -f "$ROOT/assets/icon-logo-256.png" ]; then
    cp -f "$ROOT/assets/icon-logo-256.png" "$HICOLOR/256x256/apps/lazycamp-logo.png"
  elif command -v rsvg-convert >/dev/null 2>&1 && [ -f "$ROOT/assets/icon-logo.svg" ]; then
    rsvg-convert -w 256 -h 256 "$ROOT/assets/icon-logo.svg" -o "$HICOLOR/256x256/apps/lazycamp-logo.png"
  fi
  if command -v omarchy-theme-set-icons >/dev/null 2>&1; then
    omarchy-theme-set-icons || true
  fi
else
  mkdir -p "$HICOLOR/scalable/apps"
  [ -f "$ROOT/assets/icon.svg" ] && cp -f "$ROOT/assets/icon.svg" "$HICOLOR/scalable/apps/lazycamp.svg"
  [ -f "$ROOT/assets/icon-logo.svg" ] && cp -f "$ROOT/assets/icon-logo.svg" "$HICOLOR/scalable/apps/lazycamp-logo.svg"
fi

if command -v gtk-update-icon-cache >/dev/null 2>&1 && [ -f "$HICOLOR/index.theme" ]; then
  gtk-update-icon-cache -q "$HICOLOR" 2>/dev/null || true
fi

# 3. Install desktop launcher entry (Omarchy TUI launcher + titlebar icon when on Omarchy)
PROGRAM="$(desktop_quote "$BIN_DIR/lazycamp")"
if command -v omarchy-launch-tui >/dev/null 2>&1; then
  cat > "$APP_DIR/lazycamp.desktop" <<EOF
[Desktop Entry]
Version=1.0
Name=lazycamp
Comment=lazygit-style keyboard terminal UI for Basecamp 5
Exec=omarchy-launch-tui --app-id=org.omarchy.lazycamp --title=lazycamp $PROGRAM
Icon=lazycamp
X-Omarchy-Titlebar-Icon=lazycamp-logo
Terminal=false
Type=Application
Categories=Office;ProjectManagement;Network;
StartupWMClass=org.omarchy.lazycamp
StartupNotify=false
EOF
else
  cat > "$APP_DIR/lazycamp.desktop" <<EOF
[Desktop Entry]
Version=1.0
Name=lazycamp
Comment=lazygit-style keyboard terminal UI for Basecamp 5
Exec=$PROGRAM
Icon=lazycamp
Terminal=true
Type=Application
Categories=Office;ProjectManagement;Network;
StartupNotify=false
EOF
fi

echo "Installed lazycamp ($MODE) -> $BIN_DIR/lazycamp"
if [ "$IS_OMARCHY" = "1" ]; then
  echo "Installed Omarchy theme-adaptable icons (Papercraft + Arcade + Cutout + titlebar mark)"
fi
echo "Desktop launcher created at $APP_DIR/lazycamp.desktop"
