# AGENTS.md — Lazycamp Project Rules & Definition of Done

Every user-facing change to `lazycamp` is **not done** until code, in-app help, docs, tests, and consistency checks are updated together — without waiting to be reminded.

## 1. User-Facing Feature / Keybinding / UI Change Checklist

When adding or changing any feature, keybinding, CLI flag, or visible UI element, update ALL that apply in the same change:

- **In-app discoverability**
  - `?` Help (`help_entries` in `src/tui_model.blood`)
  - `Ctrl+K` Command Palette (`build_palette_commands` in `src/tui_model.blood`, including `shortcut`)
  - Footer key hints (`key_hints` in `src/tui_views.blood`) and clickable status/chrome where relevant
- **Documentation**
  - `README.md` (*What's Inside*, *Essential Keys*, *Install*, *Documentation*)
  - `docs/KEYBINDINGS.md` (exact key + context)
  - `TESTING.md` (test checklist / setup notes if user flow changed)
  - `docs/PRODUCT.md` / `docs/ARCHITECTURE.md` (when capabilities, views, or architecture change)
- **Copy & Naming Rules**
  - Say **Basecamp**, not `Basecamp 5`.
  - Keep binary sizes in **SI MB** (`bytes / 1_000_000`, 1 decimal place — never `du -h`) and match built artifacts.
  - Keep `README.md` repo-first & Omarchy-first (note AUR `lazycamp-bin` and Homebrew tap without making Homebrew the headline).
  - Never leave broken relative links to deleted docs.
- **Tests & Build**
  - Add unit test(s) in `src/tui_tests.blood` (including `assert_clean_frame` at wide + narrow `80x24` breakpoints) and live mock PTY test(s) in `scripts/test-tui-flows.py` (or the relevant `scripts/test-*.py` suite).
  - Run:
    ```sh
    blood check
    blood lint --dead --entry lazycamp.main
    blood test --guard
    python3 scripts/check-docs.py
    ```
  - Rebuild the affected binary (`./scripts/build-omarchy.sh`, and `./scripts/build-cosmo.sh` for releases) and run the relevant live PTY check against the rebuilt binary.

## 2. Pre-Release Checklist (before tagging `vX.Y.Z`)

1. Bump version consistently across `package.blood`, `src/cli.blood`, `README.md` badge, `TESTING.md`, and `CHANGELOG.md`.
2. If visible TUI layout/chrome changed, refresh screenshots & demo GIF (`make screenshots && make demo-gif`).
3. Run the full gate: `make verify` (native + Cosmopolitan Fat APE + QEMU aarch64 + all honesty/flow/installer/doc suites).
4. Update packaging after release assets are published: AUR (`lazycamp-bin`), Homebrew tap (`shawnyeager/homebrew-tap`), and `omarchy-pkgs` (auto-sync or PR).
5. **Never** commit, tag, or push to `master` without explicit user confirmation.
