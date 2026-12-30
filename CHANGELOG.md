# Changelog

All notable changes to **lazycamp** will be documented in this file.

## [0.1.0-alpha.1] - 2026-12-30

First alpha release of **lazycamp** — an unofficial open-source, lazygit-style terminal cockpit for Basecamp 5 built with [Blood `0.0.28`](https://blood.so).

### Added
- **lazygit-style 4-panel TUI cockpit**: `[1]─Workspace` (Assignments, Notifications, Calendar, Pings, Activity, People), `[2]─Projects`, `[3]─Main` (inline top-border tabs), and `[4]─Details` (focus-aware expansion, right-border `▐` scrollbars, `X of Y` counters), `+`/`_` zoom (`Normal → Half → Full`), `Ctrl+K` fuzzy command palette, and searchable `?` keybindings overlay.
- **Visual Global & Per-Project Calendar**: Interactive Month Grid (`h/j/k/l` day/week navigation, `<`/`>` months, `t` Today, `n`/`p` day items, `v` / `[` `]` Calendar ↔ Agenda) merging scheduled events, recurring occurrences, and due assignments across projects, full `[4]─Details` (date spans, participants, clickable `Join meeting` OSC-8 link), plus inline create (`a`), edit (`e`), and trash (`D`).
- **Full core Basecamp 5 coverage**: Assignments, Notifications & Bubble-ups, Calendar & Schedule, Pings, Activity, People, To-dos (groups & multi-todoset projects), Braille Hill Charts, Kanban Card Tables, Message Board (Markdown → HTML), Campfire, Automatic Check-ins, Docs & Files (nested folders), Comments, and Emoji Boosts (`b`).
- **Instant offline cache & pooled parallel sync**: 0 ms cached startup from atomic `0600` JSON snapshots, 8-slot HTTP/1.1 keep-alive TLS pool + 60s DNS cache, progressive 2-phase background sync, coalesced detail fetching, FIFO optimistic async mutations with rollback, RFC 5988 pagination up to 100 pages, and automatic background polling (`LAZYCAMP_POLL_SECONDS`).
- **Universal `/` search & clickable OSC-8 links**: Inline search inside `[4]─Details` with `n`/`N` jumping, plus `/` filtering across `[2]─Projects` and every `[3]─Main` view; `o`/`O` and mouse clicks open URLs in your browser.
- **Basecamp Campfire atmosphere**: Cozy Basecamp tent & campfire empty-state still, warm rising-ember Braille sync indicator, and an interactive theme-adaptive animated Braille Campfire overlay (`Ctrl+K → Campfire`).
- **First-class Omarchy Linux integration**:
  - Live `colors.toml` + `theme.generation` hot-reload every 500 ms across dark and light Omarchy themes, plus built-in `--theme blood` obsidian & crimson preset.
  - Native Omarchy theme-adaptable **Papercraft** & **Arcade** desktop and titlebar icon templates (`assets/omarchy/icons/`), `Original` fallback PNGs, and `omarchy-launch-tui` `.desktop` launcher.
- **Alpha safety & companion CLI**:
  - Shares your official `basecamp auth login` OAuth session with auto-discovered account ID, automatic `401` token refresh, and multi-account switching (`lazycamp auth accounts`, `--account <id>`).
  - Focused companion CLI (`sync`, `auth`, `doctor [--check-api] [--redact]`, `platform`, `version`) so `lazycamp` never steps on `basecamp-cli`.
  - Safe `--read-only` (`LAZYCAMP_READ_ONLY=1`) mode and opt-in redacted `LAZYCAMP_LOG`.
- **Compact dual distribution**:
  - Stripped native Omarchy Linux `x86_64` binary (`3.7 MB`, `1.8 MB` `.tar.gz` with theme-adaptable icons).
  - Single-file fat `x86_64` + `aarch64` **Cosmopolitan APE** (`lazycamp.com`, `9.8 MB`) with embedded `/zip/cacert.pem` and statically linked Mbed TLS 3.6.8 LTS.
