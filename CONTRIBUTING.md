# Contributing to lazycamp

Thank you for helping make **lazycamp** faster and sharper!

## Quick Dev Setup

```bash
# Install Blood 0.0.28, cosmocc, Mbed TLS 3.6.8 LTS, and Mozilla CA roots
./scripts/setup-toolchains.sh

# Fast inner loop
make check    # blood check
make lint     # blood lint
make test     # blood test (unit + pkg/tui craft-floor tests)

# Build binaries
make omarchy  # dist/lazycamp-omarchy-linux-x86_64 + .tar.gz with Omarchy icons
make cosmo    # dist/lazycamp.com (fat x86_64 + aarch64 APE)

# Full 6-stage verification gate (must pass before merging)
make verify
```

## Craft Standards

Every change must keep all 6 verification stages green:

1. `blood check` and `blood lint --dead` with **0 findings** and **0 dead definitions**.
2. `blood test --guard` including `tui.lint_layout == 0`, `tui.audit_frame == 0`, and `tui.audit_focus == 0` across all views, zoom modes, and breakpoints (`140×40`, `116×34`, `80×24`).
3. Native Omarchy `x86_64` build + Cosmopolitan Fat APE (`x86_64` 0 red-zone instructions + `aarch64` `+reserve-x28`).
4. Mock Basecamp 5 protocol, offline cache, PTY, and all 51 tmux TUI flows on **both** native and APE binaries.
5. **Never** run mutating tests against a live Basecamp account—all write tests use isolated mock fixtures.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/PRODUCT.md](docs/PRODUCT.md), and [docs/DESIGN.md](docs/DESIGN.md) for architecture, UX philosophy, and craft specs.
