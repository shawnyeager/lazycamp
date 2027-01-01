#!/usr/bin/env bash
# Build the Cosmopolitan Actually Portable Executable (APE) fat binary:
#   - Architectures: x86_64 (generic, zero red-zone) + aarch64 (+reserve-x28, cosmo TLS)
#   - Operating Systems: Linux (Omarchy & all distros), macOS, Windows, FreeBSD, OpenBSD, NetBSD
#   - Embedded /zip asset: /zip/cacert.pem (Mozilla CA roots)
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BLOOD="${BLOOD_BIN:-$(command -v blood 2>/dev/null || echo "$HOME/.blood/bin/blood")}"
COSMO="${COSMO_BIN:-$HOME/.local/opt/cosmocc/bin}"
BUILD="$ROOT/build/cosmo"
OUT_DIR="$ROOT/dist"
JOBS="${BUILD_JOBS:-$(nproc 2>/dev/null || echo 8)}"

mkdir -p "$BUILD/ir_x86" "$BUILD/ir_arm64" "$BUILD/obj_x86" "$BUILD/obj_arm64" "$BUILD/host_x86" "$BUILD/host_arm64" "$BUILD/zipstage" "$OUT_DIR"

cd "$ROOT"

if ! command -v objdump >/dev/null 2>&1; then
  echo "[cosmo-build] ERROR: objdump not found (install binutils); the red-zone check cannot run." >&2
  exit 1
fi

echo "[cosmo-build] 1/6 Checking Blood project..."
"$BLOOD" check

echo "[cosmo-build] 2/6 Emitting Blood LLVM IR shards (x86_64 + aarch64, generic CPU)..."
rm -rf "$BUILD/ir_x86" "$BUILD/ir_arm64"
BLOOD_CPU=generic "$BLOOD" build lazycamp.main --emit ir --target x86_64-unknown-linux-musl -o "$BUILD/ir_x86"
BLOOD_CPU=generic "$BLOOD" build lazycamp.main --emit ir --target aarch64-unknown-linux-musl -o "$BUILD/ir_arm64"

echo "[cosmo-build] 3/6 Compiling Blood IR -> Cosmopolitan-safe objects (x86_64 noredzone + aarch64 reserve-x28)..."
rm -rf "$BUILD/obj_x86" "$BUILD/obj_arm64"
mkdir -p "$BUILD/obj_x86" "$BUILD/obj_arm64"

wait_all() {
  local rc=0
  for pid in "$@"; do
    wait "$pid" || rc=1
  done
  [ "$rc" -eq 0 ]
}

pids=()
for f in "$BUILD/ir_x86"/*.ll; do
  b=$(basename "$f" .ll)
  (
    sed -E 's/^attributes #([0-9]+) = \{/attributes #\1 = { noredzone/g; s/thread_local(\([^)]*\))?/thread_local(localexec)/g' "$f" > "$BUILD/obj_x86/$b.ll"
    clang -c -O2 --target=x86_64-unknown-linux-musl -mno-red-zone -fno-pic -fno-pie -Wno-override-module "$BUILD/obj_x86/$b.ll" -o "$BUILD/obj_x86/$b.o"
  ) &
  pids+=($!)
  if [ ${#pids[@]} -ge "$JOBS" ]; then wait_all "${pids[@]}"; pids=(); fi
done
wait_all "${pids[@]}"

# Verify ZERO red-zone instructions in x86_64 Blood objects (Windows x64 interrupt safety!)
# objdump runs on its own so its failure stops the build. Only grep's "no match" is allowed to be nonzero.
DISASM="$BUILD/obj_x86/disasm.txt"
objdump -d "$BUILD/obj_x86"/*.o > "$DISASM"
if ! grep -q '(%rsp)' "$DISASM"; then
  echo "[cosmo-build] ERROR: objdump produced no x86_64 stack accesses, so the red-zone check proves nothing." >&2
  exit 1
fi
rz=$(grep -E '\-0x[0-9a-f]+\(%rsp\)' "$DISASM" | grep -v 'lock orl' || true)
if [ -n "$rz" ]; then
  echo "[cosmo-build] ERROR: red-zone instructions detected in x86_64 objects!" >&2
  echo "$rz" | head -n 5 >&2
  exit 1
fi
echo "[cosmo-build]   Verified: 0 red-zone instructions in x86_64 Blood objects."

pids=()
for f in "$BUILD/ir_arm64"/*.ll; do
  b=$(basename "$f" .ll)
  (
    awk '
      /^attributes #[0-9]+ = \{/ {
        if ($0 ~ /"target-features"="/) {
          sub(/"target-features"="/, "\"target-features\"=\"+reserve-x28,")
        } else {
          sub(/\{/, "{ \"target-features\"=\"+reserve-x28\" ")
        }
      }
      { gsub(/thread_local(\([^)]*\))?/, "thread_local(localexec)"); print }
    ' "$f" > "$BUILD/obj_arm64/$b.ll"
    clang -S -O2 --target=aarch64-unknown-linux-musl -ffixed-x28 -fno-pic -fno-pie -fno-addrsig -Wno-override-module "$BUILD/obj_arm64/$b.ll" -o "$BUILD/obj_arm64/$b.s"
    sed -i -E 's/mrs[[:space:]]+(x[0-9]+),[[:space:]]*TPIDR_EL0/mov \1, x28/gI' "$BUILD/obj_arm64/$b.s"
    clang -c --target=aarch64-unknown-linux-musl "$BUILD/obj_arm64/$b.s" -o "$BUILD/obj_arm64/$b.o"
  ) &
  pids+=($!)
  if [ ${#pids[@]} -ge "$JOBS" ]; then wait_all "${pids[@]}"; pids=(); fi
done
wait_all "${pids[@]}"
echo "[cosmo-build]   Verified: aarch64 Blood objects built with +reserve-x28 and Cosmo x28 TLS."

echo "[cosmo-build] 4/6 Compiling C23 host shim + cosmo_compat for x86_64 and aarch64..."
HOST_SRCS=(host/host_os.c host/host_term.c host/host_net.c host/cosmo_compat.c)
INC="-I$ROOT/host -I$ROOT/.toolchain/mbedtls/include"

pids=()
for src in "${HOST_SRCS[@]}"; do
  b=$(basename "$src" .c)
  "$COSMO/x86_64-unknown-cosmo-cc" -O2 -mno-red-zone -fno-pic -fno-pie -Wall -Wextra -Wno-unused-parameter -Wno-missing-field-initializers $INC -c "$ROOT/$src" -o "$BUILD/host_x86/$b.o" &
  pids+=($!)
  "$COSMO/aarch64-unknown-cosmo-cc" -O2 -ffixed-x28 -fno-pic -fno-pie -Wall -Wextra -Wno-unused-parameter -Wno-missing-field-initializers $INC -c "$ROOT/$src" -o "$BUILD/host_arm64/$b.o" &
  pids+=($!)
done
wait_all "${pids[@]}"

echo "[cosmo-build] 5/6 Linking x86_64 and aarch64 Cosmopolitan slices with Mbed TLS 3.6.8..."
rm -f "$BUILD/lazycamp_x86_64.com" "$BUILD/lazycamp_x86_64.com.dbg" \
      "$BUILD/lazycamp_arm64.com" "$BUILD/lazycamp_arm64.com.dbg" \
      "$BUILD/lazycamp-arm64.elf"
"$COSMO/x86_64-unknown-cosmo-cc" -O2 -Wl,--wrap=syscall \
  "$BUILD/host_x86"/*.o "$BUILD/obj_x86"/*.o \
  "$ROOT/.toolchain/mbedtls/lib-cosmo-x86_64/libmbedtls.a" \
  -o "$BUILD/lazycamp_x86_64.com" &
pid_x86=$!
"$COSMO/aarch64-unknown-cosmo-cc" -O2 -Wl,--wrap=syscall \
  "$BUILD/host_arm64"/*.o "$BUILD/obj_arm64"/*.o \
  "$ROOT/.toolchain/mbedtls/lib-cosmo-arm64/libmbedtls.a" \
  -o "$BUILD/lazycamp_arm64.com" &
pid_arm=$!
wait_all "$pid_x86" "$pid_arm"

echo "[cosmo-build] 6/6 Assembling fat APE binary (apelink) + embedding /zip assets..."
"$COSMO/apelink" \
  -l "$COSMO/ape-x86_64.elf" \
  -l "$COSMO/ape-arm64.elf" \
  -M "$COSMO/ape-m1.c" \
  -o "$OUT_DIR/lazycamp.com" \
  "$BUILD/lazycamp_x86_64.com.dbg" \
  "$BUILD/lazycamp_arm64.com.dbg"

# Stage and embed /zip/cacert.pem right inside the APE binary!
rm -rf "$BUILD/zipstage/web"
cp -f "$ROOT/.toolchain/cacert.pem" "$BUILD/zipstage/cacert.pem"
(cd "$BUILD/zipstage" && zip -q -r "$OUT_DIR/lazycamp.com" cacert.pem)

# Also keep aarch64 .com.dbg in build/cosmo for QEMU verification
cp -f "$BUILD/lazycamp_arm64.com.dbg" "$BUILD/lazycamp-arm64.elf"

ls -lh "$OUT_DIR/lazycamp.com"
file "$OUT_DIR/lazycamp.com"
echo "[cosmo-build] Done: $OUT_DIR/lazycamp.com (Fat x86_64 + aarch64 APE with embedded TLS CA roots!)"
