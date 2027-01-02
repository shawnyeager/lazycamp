# Architecture & Building from Source

## Why Blood `0.0.28`

`lazycamp` is written in **[Blood](https://github.com/anomalyco/blood) `0.0.28`** ([blood.so](https://blood.so) · [madewithblood.com](https://madewithblood.com)) using Blood's first-party `pkg/tui`, `pkg/terminal`, and `pkg/toml` packages:

- **Zero garbage collection & zero `unsafe`** in all application code under [`src/`](../src).
- **Typed side effects** (`needs { HostBridge, std.tasks.Tasks }`) isolate network, terminal, filesystem, and concurrency boundaries cleanly for deterministic testing.
- **Structured concurrency** (`scope` / `fork` / `std.tasks.for_n_bounded`) drives background sync, coalesced detail hydration (`detail_worker`), non-blocking account discovery (`accounts_worker`), and FIFO optimistic writes with rollback (`mutation_worker`).
- **Automated craft-floor tests** assert `tui.lint_layout == 0`, `tui.audit_frame == 0`, and `tui.audit_focus == 0` across every view, zoom mode, and breakpoint (`140×40`, `116×34`, `80×24`).

## Sync, Cache & Networking

- **0 ms cached startup**: loads an atomic `0600` local snapshot (`~/.cache/lazycamp/cache-<account>.json`) immediately on launch.
- **Sub-500 ms cold load**: 8-slot HTTP/1.1 keep-alive TLS connection pool with a 60-second DNS cache, progressive 2-phase background sync, RFC 5988 `Link` pagination up to 100 pages, automatic `401` token refresh via `basecamp-cli`, and configurable background polling (`LAZYCAMP_POLL_SECONDS`, default `60`s).
- **Opt-in redacted logging**: set `LAZYCAMP_LOG=/path/to/log` to capture sanitized diagnostic traces (Bearer tokens and user home paths are never written).

## Dual Build Targets

| Target | Artifact | Size | How It Works |
|---|---|---|---|
| **Omarchy Native** | `dist/lazycamp-omarchy-linux-x86_64` (`tar.gz` `2.1 MB`) | **4.4 MB** | Blood LLVM native compilation linked against minimal C23 shim (`host/`) + system OpenSSL/Mbed TLS. Tarball bundles Papercraft, Arcade & Cutout `*.svg.tpl` Omarchy icons, `Original` PNG fallbacks, and `install-omarchy.sh`. |
| **Cosmopolitan Fat APE** | `dist/lazycamp.com` | **11.6 MB** | Blood emits generic LLVM IR shards for both `x86_64` (`noredzone` + `localexec` TLS, verified **0 red-zone instructions** for Windows x64 SEH safety) and `aarch64` (`+reserve-x28` + Cosmopolitan `x28` TLS rewrite, verified under `qemu-aarch64-static`), statically linked with **Mbed TLS 3.6.8 LTS** and Mozilla CA roots embedded in `/zip/cacert.pem`. |

## Omarchy Theme & Icon Integration

- **Live themes**: watches `${XDG_STATE_HOME:-$HOME/.local/state}/omarchy/current/theme/colors.toml` (with `~/.config/omarchy/current/` fallback) every `500 ms`, adapting dark and light surfaces with WCAG AA contrast guarantees.
- **Theme-adaptable icons**: [`assets/omarchy/icons/`](../assets/omarchy/icons) ships `lazycamp.svg.tpl` and `lazycamp-logo.svg.tpl` for **Papercraft**, **Arcade**, and **Cutout** icon sets using Omarchy's `{{ icon_* }}` palette tokens, plus `X-Omarchy-Titlebar-Icon=lazycamp-logo` in the desktop entry and `256×256` PNG fallbacks for Omarchy's `Original` icon set.

## Building & Verifying from Source

```bash
# 1. Install/verify Blood 0.0.28, cosmocc, Mbed TLS 3.6.8 LTS, and CA bundle
./scripts/setup-toolchains.sh

# 2. Build native Omarchy Linux x86_64 binary + tarball with theme-adaptable icons
make omarchy
# -> dist/lazycamp-omarchy-linux-x86_64
# -> dist/lazycamp-omarchy-linux-x86_64.tar.gz

# 3. Build fat x86_64 + aarch64 Cosmopolitan APE (with embedded /zip/cacert.pem)
make cosmo
# -> dist/lazycamp.com

# 4. Run the full 6-stage QA & verification suite (tests BOTH native & APE)
make verify

# 5. Install locally into ~/.local/bin/lazycamp + Omarchy icons & launcher
./scripts/install-omarchy.sh
```

See [CONTRIBUTING.md](../CONTRIBUTING.md) and [PRODUCT.md](PRODUCT.md) for development guidelines and product specs.
