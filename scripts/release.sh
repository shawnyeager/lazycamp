#!/usr/bin/env bash
# Package and publish a lazycamp GitHub release (-alpha, -beta, and -rc tags are marked --prerelease).
# Usage:
#   ./scripts/release.sh v1.0.1 [--draft] [--skip-verify] [--dry-run]
# --dry-run prints the release notes and exits before it tags, pushes, or uploads.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

TAG="${1:-}"
if [ -z "$TAG" ]; then
  echo "Usage: $0 <tag> [--draft] [--skip-verify] [--dry-run]" >&2
  exit 1
fi
shift || true

DRAFT_FLAG=""
SKIP_VERIFY=0
DRY_RUN=0
for arg in "$@"; do
  case "$arg" in
    --draft) DRAFT_FLAG="--draft" ;;
    --skip-verify) SKIP_VERIFY=1 ;;
    --dry-run) DRY_RUN=1 ;;
    *) echo "Unknown flag: $arg" >&2; exit 1 ;;
  esac
done

PRERELEASE_FLAG=""
case "$TAG" in
  *-alpha*|*-beta*|*-rc*) PRERELEASE_FLAG="--prerelease" ;;
esac

if [ "$SKIP_VERIFY" != "1" ]; then
  ./scripts/verify-all.sh
fi

for f in dist/lazycamp-omarchy-linux-x86_64.tar.gz dist/lazycamp.com; do
  if [ ! -f "$f" ]; then
    echo "Missing release artifact: $f" >&2
    exit 1
  fi
done

(cd dist && sha256sum lazycamp-omarchy-linux-x86_64.tar.gz lazycamp.com > SHA256SUMS.txt)
cat dist/SHA256SUMS.txt

# SI megabytes to one decimal, the unit README.md uses. `du -h` prints binary units.
si_mb() { wc -c < "$1" | LC_ALL=C awk '{printf "%.1f MB", $1 / 1000000}'; }
NATIVE_SIZE="$(si_mb dist/lazycamp-omarchy-linux-x86_64)"
APE_SIZE="$(si_mb dist/lazycamp.com)"

NOTES_FILE="$(mktemp)"
trap 'rm -f "$NOTES_FILE"' EXIT
cat > "$NOTES_FILE" <<EOF
## lazycamp $TAG

Unofficial open-source, lazygit-style terminal cockpit for Basecamp 5 — written in [Blood 0.0.28](https://blood.so) (\`$NATIVE_SIZE\` native / \`$APE_SIZE\` fat dual-arch Cosmopolitan APE).

See [CHANGELOG.md](https://github.com/shawnyeager/lazycamp/blob/master/CHANGELOG.md) for full release notes.

### Quick Install

**Omarchy Linux / Linux \`x86_64\`** (includes native binary + Papercraft, Arcade & Cutout theme-adaptable icons + launcher):
\`\`\`sh
curl -fsSL https://raw.githubusercontent.com/shawnyeager/lazycamp/master/scripts/install.sh | sh
\`\`\`

**macOS, Linux \`aarch64\`, or BSD** (single-file Cosmopolitan Fat APE with bundled TLS roots):
\`\`\`sh
curl -fsSL https://raw.githubusercontent.com/shawnyeager/lazycamp/master/scripts/install.sh | sh -s -- --ape
\`\`\`

**Safe first run:** run \`lazycamp --read-only\` first to browse your live Basecamp workspace with all writes blocked. See [TESTING.md](https://github.com/shawnyeager/lazycamp/blob/master/TESTING.md).

### Artifacts
- \`lazycamp-omarchy-linux-x86_64.tar.gz\` — stripped native Linux \`x86_64\` binary, Papercraft, Arcade & Cutout Omarchy theme-adaptable icon templates, Original fallback PNGs, and \`install-omarchy.sh\`
- \`lazycamp.com\` — single-file fat \`x86_64\` + \`aarch64\` Cosmopolitan APE (Linux, macOS, Windows, FreeBSD, OpenBSD, NetBSD) with embedded \`/zip/cacert.pem\` and Mbed TLS 3.6.8 LTS
- \`SHA256SUMS.txt\` — SHA-256 checksums for verification
EOF

if [ "$DRY_RUN" = "1" ]; then
  cat "$NOTES_FILE"
  exit 0
fi

if ! command -v rsvg-convert >/dev/null 2>&1; then
  echo "Missing rsvg-convert (required to refresh README screenshots before release)" >&2
  exit 1
fi
./scripts/capture-screenshots.py
if ! git diff --quiet -- assets/screenshots; then
  git add assets/screenshots
  git commit -m "docs: refresh README screenshots for $TAG"
fi

if ! git rev-parse "$TAG" >/dev/null 2>&1; then
  git tag -a "$TAG" -m "lazycamp $TAG"
fi
git push origin HEAD "$TAG"

gh release create "$TAG" \
  dist/lazycamp-omarchy-linux-x86_64.tar.gz \
  dist/lazycamp.com \
  dist/SHA256SUMS.txt \
  --title "lazycamp $TAG" \
  --notes-file "$NOTES_FILE" \
  $PRERELEASE_FLAG \
  $DRAFT_FLAG
