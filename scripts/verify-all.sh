#!/usr/bin/env bash
# End-to-End QA Gate for Lazycamp:
#   1. Blood typecheck, ownership check, lint, and full unit test suite (incl. pkg/tui craft-floor audits)
#   2. Native Omarchy Linux x86_64 baseline build
#   3. Cosmopolitan Fat APE (x86_64 zero-red-zone + aarch64 +reserve-x28 + /zip/cacert.pem) build
#   4. Multi-arch execution test: native Omarchy, x86_64 APE, isolated single-file APE, and aarch64 QEMU
#   5. Isolated Mock Basecamp 5 HTTP protocol + offline cache + real PTY TUI checks, plus tmux-driven TUI flows
#   6. `doctor` diagnostics in an empty HOME with a fake token — never reads or contacts a real Basecamp account
# Required tools: python3, tmux, qemu-aarch64-static (qemu-user-static), objdump (binutils), curl, openssl.
# A missing tool fails the gate. No check is skipped.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BLOOD="${BLOOD_BIN:-$(command -v blood 2>/dev/null || echo "$HOME/.blood/bin/blood")}"
cd "$ROOT"

echo "============================================================"
echo "  LAZYCAMP FULL VERIFICATION SUITE"
echo "============================================================"

missing=()
for tool in python3 tmux qemu-aarch64-static objdump curl openssl; do
  command -v "$tool" >/dev/null 2>&1 || missing+=("$tool")
done
if [ "${#missing[@]}" -gt 0 ]; then
  echo "ERROR: required verification tools not found: ${missing[*]}" >&2
  exit 1
fi

# `doctor` checks credentials, and in an empty HOME would fall back to the `basecamp` CLI (which may read the
# system keyring). The fake token and closed local URL keep verification completely isolated from real accounts.
SANDBOX="$(mktemp -d /tmp/lazycamp_verify_XXXXXX)"
trap 'rm -rf "$SANDBOX"' EXIT
mkdir -p "$SANDBOX/home" "$SANDBOX/iso"
isolated() {
  env -i PATH="$PATH" HOME="$SANDBOX/home" TERM="${TERM:-dumb}" \
    BASECAMP_TOKEN=verify-fake-token BASECAMP_ACCOUNT_ID=1 BASECAMP_API_URL=http://127.0.0.1:9 "$@"
}

echo "[1/6] Blood check, lint (--dead), and docs sync..."
"$BLOOD" check
"$BLOOD" lint --dead --entry lazycamp.main
python3 ./scripts/check-docs.py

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
python3 ./scripts/check-docs.py --check-sizes
isolated "$NATIVE" version
isolated "$NATIVE" doctor
isolated "$NATIVE" doctor --json | python3 -c 'import sys,json; d={r[0]: r[2] for r in json.load(sys.stdin)}; assert d["basecamp auth"] == "source: env" and d["account id"] == "1" and d["offline cache"].startswith(sys.argv[1] + "/"), d; print("  doctor isolation OK:", d["offline cache"])' "$SANDBOX/home"
isolated /bin/sh "$APE" version
isolated /bin/sh "$APE" platform --json | python3 -c 'import sys,json; d=json.load(sys.stdin); assert d["cosmopolitan"] is True; print("  APE platform OK:", d["os"], d["arch"], "omarchy=", d["omarchy"], "zip_assets=", d["zip_assets"])'

# Verify true single-file portability (copy APE alone to empty temp dir with no repo nearby)
cp "$APE" "$SANDBOX/iso/lazycamp.com"
chmod +x "$SANDBOX/iso/lazycamp.com"
(cd "$SANDBOX/iso" && isolated /bin/sh ./lazycamp.com version && isolated /bin/sh ./lazycamp.com platform --json | grep -q '"zip_assets":true')
echo "  Isolated single-file APE portability OK (/zip/cacert.pem embedded)"

echo "  -> Executing aarch64 Cosmopolitan slice under qemu-aarch64-static:"
isolated qemu-aarch64-static "$ARM64_ELF" version
isolated qemu-aarch64-static "$ARM64_ELF" platform --json | python3 -c 'import sys,json; d=json.load(sys.stdin); assert d["cosmopolitan"] is True and d["arch"]=="aarch64"; print("  aarch64 QEMU APE OK:", d["os"], d["arch"])'

echo "[6/6] Running isolated Basecamp 5 HTTP protocol + offline cache + PTY + tmux TUI flows (native + Cosmopolitan APE)..."
# The mock suite sets BASECAMP_TOKEN, but a LAZYCAMP_TOKEN from the caller's shell would win over it.
env -u LAZYCAMP_TOKEN ./scripts/test-mock-basecamp.sh
echo "  -> Running tmux TUI flow suite on native Omarchy binary..."
./scripts/test-tui-flows.py "$NATIVE"
echo "  -> Running tmux TUI flow suite on Cosmopolitan Fat APE..."
./scripts/test-tui-flows.py "$APE"
echo "  -> Running HTTP honesty suite on native Omarchy binary..."
./scripts/test-http-honesty.py "$NATIVE"
echo "  -> Running HTTP honesty suite on Cosmopolitan Fat APE..."
./scripts/test-http-honesty.py "$APE"
echo "  -> Running TUI write-honesty suite on native Omarchy binary..."
./scripts/test-tui-write-honesty.py "$NATIVE"
echo "  -> Running TUI write-honesty suite on Cosmopolitan Fat APE..."
./scripts/test-tui-write-honesty.py "$APE"
echo "  -> Running auth recovery suite on native Omarchy binary..."
./scripts/test-auth-recovery.py "$NATIVE"
echo "  -> Running auth recovery suite on Cosmopolitan Fat APE..."
./scripts/test-auth-recovery.py "$APE"
echo "  -> Running universal installer suite..."
./scripts/test-install.py
echo "  -> Running Omarchy installer suite..."
./scripts/test-install-omarchy.py

echo "============================================================"
echo "  ALL 6 LAZYCAMP VERIFICATION STAGES PASSED!"
echo "============================================================"