# Product

<!-- impeccable:product-schema 1 -->

## Platform

terminal (native Omarchy Linux baseline + multiplatform Cosmopolitan APE)

## Stack

Blood `0.0.28` with first-party `pkg/tui` (`tui`, `tui.kit`, `terminal`, `ui.tokens`, `ui.doc`, `fuzzy`), `pkg/toml` (Omarchy `colors.toml` theme sync), atomic local JSON offline cache (`~/.cache/lazycamp/cache-<account>.json`), and a minimal C23 ABI shim (`host/` + statically linked Mbed TLS 3.6.8 LTS) for cross-platform Cosmopolitan APE support.

## Users

Software engineers, founders, and team leads living in a terminal (starting with Omarchy Linux / Hyprland alongside `lazygit` and `lazydocker`) who use Basecamp 5 daily and want to triage notifications, check off assignments, read messages, and chat without context-switching into browser tabs or waiting on full-page web loads.

## Product Purpose

Lazycamp is an unofficial, open-source, keyboard-first Basecamp 5 client. It exists to beat Basecamp's web UI on speed, calm focus, and keyboard flow: instant startup from a local offline cache, background non-blocking sync, zero decorative chrome, and effortless single-key triage across projects.

Success means opening Lazycamp instead of basecamp.com every morning for assignments, notifications, to-dos, messages, chat, and card tables.

## Positioning

A LazyGit-style terminal cockpit for Basecamp 5: native compiled speed (0 ms cached navigation, sub-500 ms cold load, single multiplatform binary with embedded TLS roots) paired with calm, restrained typography and live Omarchy theme integration — never a browser-in-a-box knockoff and never a noisy dashboard of boxes and pills.

## Operating Context

- Primary desktop: Omarchy Linux (Hyprland, Alacritty/Ghostty/Kitty/Foot, live `~/.local/state/omarchy/current/theme/colors.toml` + `theme.generation`).
- Multiplatform reach: fat `x86_64` + `aarch64` Cosmopolitan APE (`dist/lazycamp.com`) running natively across Linux, macOS, Windows, and BSD.
- Live Basecamp 5 account access (`https://3.basecampapi.com`) using existing local `basecamp` CLI keyring OAuth credentials (with `LAZYCAMP_TOKEN`, `BASECAMP_TOKEN`, and `~/.config/lazycamp/credentials.json` fallback).

## Capabilities and Constraints

- Local-first atomic `0600` JSON snapshot cache in `~/.cache/lazycamp/cache-<account>.json` so every screen renders immediately from disk while parallel keep-alive background sync refreshes via Basecamp 5 REST endpoints (`ETag`, `Fresh-After`, `Link` pagination, `429 Retry-After`).
- Core keyboard workflow first:
  1. **Workspace Panel (`[1]─Workspace`)**: Tasks (All / Overdue / Today / Upcoming / Done), Notifications (All / Unread / Bubble-ups), Calendar (Global Month Grid + Agenda), Pings (direct messages), Activity, People, Search (All / To-dos / Cards / Messages / Docs / Schedule), and Bookmarks.
  2. **Projects Panel (`[2]─Projects`) & `Ctrl+K` Command Palette**: jump cleanly into any project and every enabled Basecamp 5 tool (`To-dos`, `Card Table`, `Messages`, `Campfire`, `Schedule`, `Check-ins`, `Docs & Files`, `Hill Chart`, `Email Forwards`, `Doors`).
  3. **Framed LazyGit Cockpit (`[3]─Main` + `[4]─Details`)**: non-blocking FIFO async mutations with optimistic UI + rollback, automatic background polling with persistent ETag `304`, inline panel tabs, universal `/` search (`n`/`N`), clickable OSC-8 links (`o`/`O`), LazyGit `+`/`_` zoom, and live Omarchy theme hot-reload.
- No embedded `--web` SPA (removed permanently — never compete with Basecamp's own browser app inside a browser).
- Focused TUI-companion CLI (`sync`, `auth`, `doctor`, `platform`, `version`) — pairs cleanly with the official `basecamp` CLI for shell scripting & agent automation without duplicating its CRUD surface.
- Never mutate a user's live Basecamp account during automated tests; test writes only against isolated mock/in-memory fixtures.

## Brand Commitments

- Name: **Lazycamp** (unofficial open-source client for Basecamp 5)
- Voice: quiet, direct, functional. Labels use Basecamp 5's actual nouns (`Tasks`, `Notifications`, `Projects`, `To-dos`, `Card Table`, `Messages`, `Campfire`, `Schedule`, `Docs & Files`). Never display internal tech-demo chrome (`DEMO`, `APE`, frame timings, byte counters) in the workspace UI.

## Product Principles

1. **Disappear into the work.** Content leads; chrome, borders, and metadata recede.
2. **Instant over complete.** Local offline cache first, non-blocking parallel background refresh, optimistic mutations with clean rollback on error.
3. **Typography and space over boxes.** Hairline dividers and indentation replace nested borders and card grids.
4. **One consistent keyboard vocabulary.** `j`/`k` navigate, `Enter` inspects, `Space` completes, `a` adds inline, `r` replies inline, `/` searches, `Ctrl+K` jumps anywhere, `@` switches accounts, `o` opens in Basecamp, `?` explains keys.
5. **Mechanical and visual craft floor.** Every view must pass `tui.lint_layout`, `tui.audit_frame`, `tui.audit_focus`, and visual PNG inspection against real live Basecamp data.
