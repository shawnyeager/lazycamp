#!/usr/bin/env bash
# Reproducible toolchain setup for Lazycamp:
# - Blood 0.0.28 (Linux x86_64)
# - Cosmopolitan cosmocc (fat x86_64 + aarch64 APE toolchain)
# - Mbed TLS 3.6.8 LTS (compiled statically for linux-x86_64, cosmo-x86_64, cosmo-arm64)
# - Mozilla CA root bundle staged at .toolchain/cacert.pem
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BLOOD_VER="0.0.28"
BLOOD_DIR="${BLOOD_DIR:-$HOME/.local/opt/blood-$BLOOD_VER}"
COSMO_DIR="${COSMO_DIR:-$HOME/.local/opt/cosmocc}"
MBED_VER="3.6.8"
MBED_DIR="${MBED_DIR:-$HOME/.local/opt/mbedtls-$MBED_VER}"

mkdir -p "$BLOOD_DIR" "$COSMO_DIR" "$MBED_DIR" "$ROOT/.toolchain/mbedtls"

if [ ! -x "$BLOOD_DIR/blood" ]; then
  echo "[setup] Installing Blood $BLOOD_VER..."
  curl -fsSL -o /tmp/blood-${BLOOD_VER}.tar.gz \
    "https://github.com/anomalyco/blood/releases/download/v${BLOOD_VER}/blood-${BLOOD_VER}-linux-x86_64.tar.gz"
  tar -xzf /tmp/blood-${BLOOD_VER}.tar.gz -C "$BLOOD_DIR"
  rm -f /tmp/blood-${BLOOD_VER}.tar.gz
fi
echo "[setup] Blood: $("$BLOOD_DIR/blood" --version)"

if [ ! -x "$COSMO_DIR/bin/cosmocc" ]; then
  echo "[setup] Installing Cosmopolitan cosmocc..."
  curl -fsSL -o /tmp/cosmocc.zip "https://cosmo.zip/pub/cosmocc/cosmocc.zip"
  unzip -q -o /tmp/cosmocc.zip -d "$COSMO_DIR"
  rm -f /tmp/cosmocc.zip
fi
echo "[setup] Cosmocc: $("$COSMO_DIR/bin/cosmocc" --version | head -n 1)"

if [ ! -d "$MBED_DIR/src/library" ]; then
  echo "[setup] Downloading Mbed TLS $MBED_VER LTS..."
  curl -fsSL -o /tmp/mbedtls-${MBED_VER}.tar.bz2 \
    "https://github.com/Mbed-TLS/mbedtls/releases/download/mbedtls-${MBED_VER}/mbedtls-${MBED_VER}.tar.bz2"
  mkdir -p "$MBED_DIR/src"
  tar -xjf /tmp/mbedtls-${MBED_VER}.tar.bz2 --strip-components=1 -C "$MBED_DIR/src"
  rm -f /tmp/mbedtls-${MBED_VER}.tar.bz2
fi

build_mbed() {
  local tag="$1" cc="$2" ar="$3" extra="$4"
  local out="$MBED_DIR/build-$tag"
  if [ -f "$out/libmbedtls.a" ]; then
    return 0
  fi
  echo "[setup] Building Mbed TLS $MBED_VER ($tag)..."
  rm -rf "$out"
  mkdir -p "$out/obj"
  local inc="-I$MBED_DIR/src/include -I$MBED_DIR/src/library"
  local n=0
  for src in "$MBED_DIR/src/library"/*.c; do
    local base
    base=$(basename "$src" .c)
    "$cc" -O2 $extra $inc -c "$src" -o "$out/obj/$base.o" &
    n=$((n + 1))
    if [ $((n % 12)) -eq 0 ]; then wait; fi
  done
  wait
  "$ar" rcs "$out/libmbedtls.a" "$out/obj"/*.o
}

build_mbed "linux-x86_64" "clang" "ar" "-fPIC"
build_mbed "cosmo-x86_64" "$COSMO_DIR/bin/x86_64-unknown-cosmo-cc" "$COSMO_DIR/bin/x86_64-linux-cosmo-ar" "-mno-red-zone -fno-pic -fno-pie"
build_mbed "cosmo-arm64" "$COSMO_DIR/bin/aarch64-unknown-cosmo-cc" "$COSMO_DIR/bin/aarch64-linux-cosmo-ar" "-ffixed-x28 -fno-pic -fno-pie"

mkdir -p "$ROOT/.toolchain/mbedtls/lib-linux-x86_64" \
         "$ROOT/.toolchain/mbedtls/lib-cosmo-x86_64" \
         "$ROOT/.toolchain/mbedtls/lib-cosmo-arm64"
cp -a "$MBED_DIR/src/include" "$ROOT/.toolchain/mbedtls/"
cp -f "$MBED_DIR/build-linux-x86_64/libmbedtls.a" "$ROOT/.toolchain/mbedtls/lib-linux-x86_64/"
cp -f "$MBED_DIR/build-cosmo-x86_64/libmbedtls.a" "$ROOT/.toolchain/mbedtls/lib-cosmo-x86_64/"
cp -f "$MBED_DIR/build-cosmo-arm64/libmbedtls.a" "$ROOT/.toolchain/mbedtls/lib-cosmo-arm64/"

if [ -f /etc/ssl/certs/ca-certificates.crt ]; then
  cp -f /etc/ssl/certs/ca-certificates.crt "$ROOT/.toolchain/cacert.pem"
elif [ ! -f "$ROOT/.toolchain/cacert.pem" ]; then
  curl -fsSL -o "$ROOT/.toolchain/cacert.pem" https://curl.se/ca/cacert.pem
fi

echo "[setup] All toolchains and libraries ready."
