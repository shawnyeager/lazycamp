#!/usr/bin/env bash
# End-to-End QA Gate for Lazycamp:
#   1. Blood typecheck, ownership check, lint, and full unit test suite (incl. pkg/tui craft-floor audits)
#   2. Native Omarchy Linux x86_64 baseline build
#   3. Cosmopolitan Fat APE (x86_64 zero-red-zone + aarch64 +reserve-x28 + /zip/cacert.pem) build
#   4. Multi-arch execution test: native Omarchy, x86_64 APE, isolated single-file APE, and aarch64 QEMU
#   5. Isolated Mock Basecamp 5 HTTP protocol + offline cache + real PTY TUI checks, plus tmux-driven TUI flows
#   6. Read-only live environment diagnostics (`doctor`) — never mutates any real Basecamp account
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BLOOD="${BLOOD_BIN:-$(command -v blood 2>/dev/null || echo "$HOME/.blood/bin/blood")}"
cd "$ROOT"

echo "============================================================"
echo "  LAZYCAMP FULL VERIFICATION SUITE"
echo "============================================================"

echo "[1/6] Blood check & lint (--dead)..."
"$BLOOD" check
"$BLOOD" lint --dead --entry lazycamp.main

echo "[2/6] Blood unit, offline cache, TOML, HTML & pkg/tui craft-floor tests (--guard)..."
"$BLOOD" test --guard

echo "[3/6] Building native Omarchy Linux x86_64 binary..."
./scripts/build-omarchy.sh

echo "[4/6] Building Cosmopolitan Fat APE (x86_64 + aarch64 + /zip/cacert.pem)..."
./scripts/build-cosmo.sh

NATIVE="./dist/lazycamp-omarchy-linux-x86_64"
APE="./dist/lazycamp.com"
ARM64_ELF="./build/cosmo/lazycamp-arm64.elf"

echo "[5/6] Verifying native Omarchy, x86_64 APE, isolated single-file APE, and aarch64 QEMU..."
"$NATIVE" version
"$NATIVE" doctor
/bin/sh "$APE" version
/bin/sh "$APE" platform --json | python3 -c 'import sys,json; d=json.load(sys.stdin); assert d["cosmopolitan"] is True; print("  APE platform OK:", d["os"], d["arch"], "omarchy=", d["omarchy"], "zip_assets=", d["zip_assets"])'

# Verify true single-file portability (copy APE alone to empty temp dir with no repo nearby)
ISO_DIR="$(mktemp -d /tmp/lazycamp_iso_XXXXXX)"
trap 'rm -rf "$ISO_DIR"' EXIT
cp "$APE" "$ISO_DIR/lazycamp.com"
chmod +x "$ISO_DIR/lazycamp.com"
(cd "$ISO_DIR" && /bin/sh ./lazycamp.com version && /bin/sh ./lazycamp.com platform --json | grep -q '"zip_assets":true')
echo "  Isolated single-file APE portability OK (/zip/cacert.pem embedded)"

if command -v qemu-aarch64-static >/dev/null 2>&1 && [ -x "$ARM64_ELF" ]; then
  echo "  -> Executing aarch64 Cosmopolitan slice under qemu-aarch64-static:"
  qemu-aarch64-static "$ARM64_ELF" version
  qemu-aarch64-static "$ARM64_ELF" platform --json | python3 -c 'import sys,json; d=json.load(sys.stdin); assert d["cosmopolitan"] is True and d["arch"]=="aarch64"; print("  aarch64 QEMU APE OK:", d["os"], d["arch"])'
fi

echo "[6/6] Running isolated Basecamp 5 HTTP protocol + offline cache + PTY + tmux TUI flows (native + Cosmopolitan APE)..."
./scripts/test-mock-basecamp.sh
echo "  -> Running tmux TUI flow suite on native Omarchy binary..."
./scripts/test-tui-flows.py "$NATIVE"
echo "  -> Running tmux TUI flow suite on Cosmopolitan Fat APE..."
./scripts/test-tui-flows.py "$APE"

echo "============================================================"
echo "  ALL 6 LAZYCAMP VERIFICATION STAGES PASSED!"
echo "============================================================"