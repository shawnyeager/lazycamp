#!/usr/bin/env sh
# Universal installer for lazycamp (Omarchy Linux, generic Linux, macOS, BSD).
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/shawnyeager/lazycamp/master/scripts/install.sh | sh
#   LAZYCAMP_VERSION=v0.2.0 sh install.sh [--ape | --native]
set -eu

REPO="${LAZYCAMP_REPO:-shawnyeager/lazycamp}"
VERSION="${LAZYCAMP_VERSION:-}"
FORCE_MODE=""
for arg in "$@"; do
  case "$arg" in
    --ape|--cosmo) FORCE_MODE="ape" ;;
    --native) FORCE_MODE="native" ;;
    -h|--help)
      echo "Usage: install.sh [--ape | --native]"
      echo "Env: LAZYCAMP_VERSION=<tag> (default: latest full release), LAZYCAMP_BIN_DIR=~/.local/bin"
      exit 0
      ;;
  esac
done

BIN_DIR="${LAZYCAMP_BIN_DIR:-$HOME/.local/bin}"
OS="$(uname -s | tr '[:upper:]' '[:lower:]')"
ARCH="$(uname -m)"

fail() {
  echo "lazycamp install: $1" >&2
  exit 1
}
command -v curl >/dev/null 2>&1 || fail "missing required command 'curl'"

# GitHub's /releases/latest never returns a pre-release. Pin one with LAZYCAMP_VERSION.
if [ -z "$VERSION" ]; then
  LATEST_URL="https://api.github.com/repos/$REPO/releases/latest"
  if [ -n "${GITHUB_TOKEN:-}" ]; then
    REL_JSON="$(curl -fsSL -H "Accept: application/vnd.github+json" -H "Authorization: Bearer $GITHUB_TOKEN" "$LATEST_URL")" || REL_JSON=""
  else
    REL_JSON="$(curl -fsSL -H "Accept: application/vnd.github+json" "$LATEST_URL")" || REL_JSON=""
  fi
  VERSION="$(printf '%s\n' "$REL_JSON" | sed -n 's/.*"tag_name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)"
  [ -n "$VERSION" ] || fail "could not find a full release in $REPO (if private, export GITHUB_TOKEN; for a pre-release, set LAZYCAMP_VERSION=<tag>)"
fi

# Try the native Omarchy bundle on Linux x86_64, fat Cosmopolitan APE everywhere else
MODE="$FORCE_MODE"
if [ -z "$MODE" ]; then
  if [ "$OS" = "linux" ] && [ "$ARCH" = "x86_64" ]; then
    MODE="native"
  else
    MODE="ape"
  fi
fi

BASE_URL="https://github.com/$REPO/releases/download/$VERSION"
TMP="$(mktemp -d)"
STAGED="$BIN_DIR/.lazycamp.$$"
trap 'rm -rf "$TMP" "$STAGED"' EXIT

sha256_of() {
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$1" | awk '{print $1}'
  elif command -v shasum >/dev/null 2>&1; then
    shasum -a 256 "$1" | awk '{print $1}'
  elif command -v sha256 >/dev/null 2>&1; then
    sha256 -q "$1"
  else
    fail "cannot verify downloads: install sha256sum, shasum, or sha256"
  fi
}

# Download a release asset into $TMP and verify it against the release's SHA256SUMS.txt.
fetch() {
  name="$1"
  sums="$TMP/SHA256SUMS.txt"
  curl -fsSL "$BASE_URL/$name" -o "$TMP/$name" || fail "could not download $name from $VERSION"
  curl -fsSL "$BASE_URL/SHA256SUMS.txt" -o "$sums" || fail "cannot verify $name: could not download SHA256SUMS.txt from $VERSION"
  expected="$(awk -v f="$name" '$2 == f || $2 == "*"f {print $1; exit}' "$sums")"
  [ -n "$expected" ] || fail "cannot verify $name: SHA256SUMS.txt has no entry for it"
  actual="$(sha256_of "$TMP/$name")" || exit 1
  if [ "$actual" != "$expected" ]; then
    echo "lazycamp install: SHA-256 mismatch for $name!" >&2
    echo "  expected: $expected" >&2
    echo "  actual:   $actual" >&2
    exit 1
  fi
  echo "Verified SHA-256 for $name"
}

# Install $1 as $BIN_DIR/$2, replacing what is there only if the new binary passes `doctor` on this machine.
# Staged in $BIN_DIR because /tmp may be mounted noexec.
install_binary() {
  mkdir -p "$BIN_DIR" && cp -f "$1" "$STAGED" && chmod +x "$STAGED" || return 1
  if [ "$OS" = "darwin" ] && command -v xattr >/dev/null 2>&1; then
    xattr -d com.apple.quarantine "$STAGED" 2>/dev/null || true
  fi
  if ! "$STAGED" doctor >"$TMP/doctor.log" 2>&1; then
    cat "$TMP/doctor.log" >&2
    return 1
  fi
  mv -f "$STAGED" "$BIN_DIR/$2"
}

# Install $BIN_DIR/lazycamp as a script that starts the APE beside it. Without APE binfmt support, the kernel
# rejects a direct execve of the APE ("Exec format error"), so a desktop launcher could not start it.
install_ape_command() {
  ape_command >"$STAGED" && chmod +x "$STAGED" || return 1
  mv -f "$STAGED" "$BIN_DIR/lazycamp"
}

ape_command() {
  ape="$(CDPATH='' cd -- "$BIN_DIR" && pwd)/lazycamp.com" || return 1
  quoted="$(printf '%s\n' "$ape" | sed "s/'/'\\\\''/g")"
  printf '#!/bin/sh\nexec /bin/sh '\''%s'\'' "$@"\n' "$quoted"
}

# True if $BIN_DIR/lazycamp is the script from an earlier APE install. Only then is lazycamp.com ours to remove.
has_ape_command() {
  [ -f "$BIN_DIR/lazycamp" ] && ape_command | cmp -s - "$BIN_DIR/lazycamp"
}

echo "Installing lazycamp $VERSION ($OS/$ARCH, mode: $MODE)..."

if [ "$MODE" = "native" ]; then
  BUNDLE="lazycamp-omarchy-linux-x86_64"
  fetch "$BUNDLE.tar.gz"
  tar -C "$TMP" -xzf "$TMP/$BUNDLE.tar.gz"
  UNUSED_APE=""
  if has_ape_command; then UNUSED_APE="$BIN_DIR/lazycamp.com"; fi
  if install_binary "$TMP/$BUNDLE/lazycamp" lazycamp; then
    [ -z "$UNUSED_APE" ] || rm -f "$UNUSED_APE"
    # install-omarchy.sh always targets ~/.local/bin, so it would ignore a custom LAZYCAMP_BIN_DIR.
    if [ "$BIN_DIR" = "$HOME/.local/bin" ] && [ -x "$TMP/$BUNDLE/install-omarchy.sh" ]; then
      "$TMP/$BUNDLE/install-omarchy.sh"
    else
      echo "Installed native binary without icons or desktop launcher -> $BIN_DIR/lazycamp"
    fi
  elif [ "$FORCE_MODE" = "native" ]; then
    fail "the native binary does not run on this system; use --ape instead"
  else
    echo "The native binary does not run on this system (see above). Falling back to the Cosmopolitan APE..."
    MODE="ape"
  fi
fi

if [ "$MODE" = "ape" ]; then
  fetch lazycamp.com
  install_binary "$TMP/lazycamp.com" lazycamp.com || fail "lazycamp $VERSION could not be installed or does not run on this system"
  install_ape_command || fail "could not write $BIN_DIR/lazycamp"
  echo "Installed Cosmopolitan Fat APE -> $BIN_DIR/lazycamp (starts $BIN_DIR/lazycamp.com)"
fi

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) echo "Note: add $BIN_DIR to your PATH (e.g. export PATH=\"$BIN_DIR:\$PATH\")" ;;
esac

echo ""
"$BIN_DIR/lazycamp" doctor || fail "installed $BIN_DIR/lazycamp, but 'lazycamp doctor' failed"
echo ""
echo "Next step: run 'lazycamp' (or 'lazycamp --read-only' to browse safely first)."
