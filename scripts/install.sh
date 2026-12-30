#!/usr/bin/env sh
# Universal installer for lazycamp (Omarchy Linux, generic Linux, macOS, BSD).
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/shawnyeager/lazycamp/master/scripts/install.sh | sh
#   LAZYCAMP_VERSION=v0.1.0-alpha.1 sh install.sh [--ape | --native]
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
      echo "Env: LAZYCAMP_VERSION=<tag> (default: latest release/pre-release), LAZYCAMP_BIN_DIR=~/.local/bin"
      exit 0
      ;;
  esac
done

BIN_DIR="${LAZYCAMP_BIN_DIR:-$HOME/.local/bin}"
OS="$(uname -s | tr '[:upper:]' '[:lower:]')"
ARCH="$(uname -m)"

need() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "lazycamp install: missing required command '$1'" >&2
    exit 1
  fi
}
need curl

# Resolve latest release or pre-release tag via GitHub API if LAZYCAMP_VERSION is unset
if [ -z "$VERSION" ]; then
  AUTH_HDR=""
  if [ -n "${GITHUB_TOKEN:-}" ]; then
    AUTH_HDR="Authorization: Bearer $GITHUB_TOKEN"
  fi
  if [ -n "$AUTH_HDR" ]; then
    REL_JSON="$(curl -fsSL -H "Accept: application/vnd.github+json" -H "$AUTH_HDR" "https://api.github.com/repos/$REPO/releases?per_page=1")"
  else
    REL_JSON="$(curl -fsSL -H "Accept: application/vnd.github+json" "https://api.github.com/repos/$REPO/releases?per_page=1")"
  fi
  VERSION="$(printf '%s\n' "$REL_JSON" | sed -n 's/.*"tag_name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)"
  if [ -z "$VERSION" ]; then
    echo "lazycamp install: could not find a published release in $REPO (if private, export GITHUB_TOKEN)" >&2
    exit 1
  fi
fi

# Pick native Omarchy bundle on Linux x86_64, fat Cosmopolitan APE everywhere else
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
trap 'rm -rf "$TMP"' EXIT

verify_sha256() {
  file="$1"
  name="$2"
  sums="$TMP/SHA256SUMS.txt"
  if curl -fsSL "$BASE_URL/SHA256SUMS.txt" -o "$sums" 2>/dev/null; then
    expected="$(awk -v f="$name" '$2 == f || $2 == "*"f {print $1; exit}' "$sums")"
    if [ -n "$expected" ]; then
      if command -v sha256sum >/dev/null 2>&1; then
        actual="$(sha256sum "$file" | awk '{print $1}')"
      elif command -v shasum >/dev/null 2>&1; then
        actual="$(shasum -a 256 "$file" | awk '{print $1}')"
      else
        actual=""
      fi
      if [ -n "$actual" ] && [ "$actual" != "$expected" ]; then
        echo "lazycamp install: SHA-256 mismatch for $name!" >&2
        echo "  expected: $expected" >&2
        echo "  actual:   $actual" >&2
        exit 1
      fi
      echo "Verified SHA-256 for $name"
    fi
  fi
}

echo "Installing lazycamp $VERSION ($OS/$ARCH, mode: $MODE)..."

if [ "$MODE" = "native" ]; then
  ASSET="lazycamp-omarchy-linux-x86_64.tar.gz"
  curl -fsSL "$BASE_URL/$ASSET" -o "$TMP/$ASSET"
  verify_sha256 "$TMP/$ASSET" "$ASSET"
  tar -C "$TMP" -xzf "$TMP/$ASSET"
  if [ -x "$TMP/lazycamp-omarchy-linux-x86_64/install-omarchy.sh" ]; then
    "$TMP/lazycamp-omarchy-linux-x86_64/install-omarchy.sh"
  else
    mkdir -p "$BIN_DIR"
    cp -f "$TMP/lazycamp-omarchy-linux-x86_64/lazycamp" "$BIN_DIR/lazycamp"
    chmod +x "$BIN_DIR/lazycamp"
  fi
else
  ASSET="lazycamp.com"
  curl -fsSL "$BASE_URL/$ASSET" -o "$TMP/$ASSET"
  verify_sha256 "$TMP/$ASSET" "$ASSET"
  mkdir -p "$BIN_DIR"
  cp -f "$TMP/$ASSET" "$BIN_DIR/lazycamp"
  chmod +x "$BIN_DIR/lazycamp"
  if [ "$OS" = "darwin" ] && command -v xattr >/dev/null 2>&1; then
    xattr -d com.apple.quarantine "$BIN_DIR/lazycamp" 2>/dev/null || true
  fi
  echo "Installed Cosmopolitan Fat APE -> $BIN_DIR/lazycamp"
fi

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) echo "Note: add $BIN_DIR to your PATH (e.g. export PATH=\"$BIN_DIR:\$PATH\")" ;;
esac

echo ""
"$BIN_DIR/lazycamp" doctor || true
echo ""
echo "Next step: run 'lazycamp' (or 'lazycamp --read-only' to browse safely first)."
