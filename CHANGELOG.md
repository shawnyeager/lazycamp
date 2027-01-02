# Changelog

All notable changes to **lazycamp** will be documented in this file.

## [1.0.2] - 2027-01-02

### Added
- **First-class in-app account switcher (`@` & `@Account` status bar pill)**: press `@` anywhere outside text inputs, click the `@Account` badge in the bottom-right status bar, or open `Ctrl+K` → `Switch account` to list and switch Basecamp accounts live without restarting.
- **Automated docs consistency gate (`scripts/check-docs.py`)**: wired into `make check-docs` and `make verify` to catch broken doc links, version drift, undocumented global shortcuts, and SI MB binary size drift.

### Fixed
- **Non-blocking account switcher**: `/authorization.json` now fetches on a dedicated background `accounts_worker` task so slow or hung API responses never freeze `Esc`, `?`, navigation, or quitting.
- **Accurate `@Account` status badge & persistence**: stopped falling back to `me.company` for the account name; startup resolves the real Basecamp account name in the background and persists it to `config.json` while respecting `--api-url`, `--account`, and `BASECAMP_ACCOUNT_ID` one-off overrides.
- **Visible refresh errors on cached accounts**: failed `/authorization.json` refreshes keep cached accounts usable while surfacing both a warning toast and a `Refresh failed (...) · cached` modal footer; authenticated logins with no Basecamp accounts now explain the empty state clearly instead of saying `No matching accounts`.

## [1.0.1] - 2027-01-01

### Added
- **Omarchy Cutout icon templates**: added `assets/omarchy/icons/cutout/{lazycamp,lazycamp-logo}.svg.tpl` and bundled them in the Omarchy release tarball and installer so all four Omarchy icon sets (Papercraft, Arcade, Cutout, Original) are supported.
- **Automatic README screenshot refresh on release**: `scripts/capture-screenshots.py` now reads the release version from `package.blood`, and `scripts/release.sh` refreshes and commits screenshots automatically before tagging.

### Fixed
- **`lazycamp doctor` icon check for packaged installs**: `doctor` now detects Omarchy icon templates installed system-wide under `${OMARCHY_PATH:-/usr/share/omarchy}/icons/` (as packaged in `omarchy-pkgs`) in addition to `~/.config/omarchy/icons/`, and checks all three template sets (`papercraft`, `arcade`, `cutout`).

## [1.0.0] - 2027-01-01

First stable `1.0.0` release of **lazycamp** — focused on data safety, honest HTTP/cache behavior, reliable auth recovery, direct-exec APE installation, and a fail-closed verification gate.

### Fixed
- **TUI write & editor safety**:
  - Inline and `$EDITOR` edits of comments, messages, and documents now refuse saves that drop existing `<bc-attachment>` files, preserve original attachment metadata (keeping files downloadable), keep `<h2>` headings with inline links/code intact, and prevent Markdown captions from duplicating on round-trip.
  - Quitting (`q`) waits to flush queued writes and stays open if a write fails; a second `q` or `Ctrl+C` force-quits a stalled save.
  - Signed-out write and download actions fail cleanly without modifying local state or claiming success.
- **HTTP, pagination & cache honesty**:
  - Mutations (`POST`/`PUT`) are never blindly retried after a dropped connection or timeout, preventing duplicate comments/items.
  - `200` responses with unexpected JSON shapes (e.g., maintenance/error objects) are rejected across both single-item (`get_one`) and list endpoints, preserving the existing offline cache and surfacing sync errors in the TUI and CLI (`sync` exits non-zero).
  - Real empty API responses now properly clear stale cached items; `404`s on later pagination pages fail cleanly instead of truncating lists; `304` refreshes preserve multi-page caches.
- **Auth recovery & CLI isolation**:
  - Offline commands (`version`, `--help`, `platform`, `auth logout`) never spawn `basecamp` or hit the network.
  - Stale saved tokens recover automatically via `basecamp-cli` on startup (`401`/`404`/unusable response) and on later `401`s in both CLI and open TUI sessions, honoring `--api-url` and `--account`.
  - One-off `--api-url` and `BASECAMP_API_URL` overrides are never persisted to `config.json`; read-only `auth status`/`auth accounts` do not mutate `config.json`; `auth account` and `auth token` clear stale `account_name` values when a lookup is skipped or misses.
  - Stock `User-Agent` now tracks the current release version (`lazycamp/1.0.0`) while preserving custom configured values.
- **Installers & Cosmopolitan APE launch**:
  - Both `scripts/install.sh --ape` and `scripts/install-omarchy.sh ape` install a direct-exec launcher alongside `lazycamp.com` so desktop entries and direct `execve` start cleanly without `Exec format error`.
  - Desktop entry `Exec` paths are properly quoted/escaped for `$HOME` directories containing spaces or special characters; installing native over APE cleans up the leftover `lazycamp.com`.
- **Verification & release tooling**:
  - Added GitHub Actions CI (`.github/workflows/verify.yml`) and made `scripts/verify-all.sh` fail closed on missing tools, running HTTP honesty, TUI write-honesty, auth recovery, and installer test suites across native and APE builds.
  - `scripts/release.sh` now prints artifact sizes in SI MB matching `README.md`, `ROADMAP.md`, and `docs/ARCHITECTURE.md`; `package.blood` version matches `lazycamp version`.

## [0.2.0] - 2026-12-30

Completes the full 6-item Basecamp 5 feature-parity roadmap — zero open roadmap issues.

### Added
- **Card Table & To-do completeness** ([#4](https://github.com/shawnyeager/lazycamp/issues/4), [#10](https://github.com/shawnyeager/lazycamp/pull/10)):
  - Interactive Steps / Subtasks in `[4]─Details` (`1`–`9` or `Space` to toggle, `a` to add, `[`/`]` or `p`/`n` to step through).
  - Card Table **On-Hold** drawer (`w` to open, `W` to move a card in or out with auto-enable & rollback), `Space` / `x` quick-Done + `u` undo on board cards, project **Completed** to-dos toggle (`C`), and distinct tabs for duplicate dock tools of the same type.
- **File downloads, Docs trash, Email Forwards & Doors** ([#5](https://github.com/shawnyeager/lazycamp/issues/5), [#12](https://github.com/shawnyeager/lazycamp/pull/12)):
  - `d` streams an upload or inline `<bc-attachment>` (up to 32 MB) to `$XDG_DOWNLOAD_DIR` or `~/Downloads` in the background, including in `--read-only`. Existing files are never clobbered (`name (1).ext`), cross-origin redirects strip `Authorization`, and failed downloads leave no partial files. To-dos and cards keep `d` for due dates.
  - `D` trashes a Doc and `u` restores it, in root and nested folders.
  - Email Forwards tab with sender, body, and replies (`GET /inboxes/{id}/inbox_forwards.json`, `GET /inbox_forwards/{id}/replies.json`).
  - Doors tab (`GET /buckets/{id}/dock/doors.json`) where `Enter` or `o` opens the external URL directly.
- **Personal workflow polish** ([#6](https://github.com/shawnyeager/lazycamp/issues/6), [#11](https://github.com/shawnyeager/lazycamp/pull/11)):
  - Bookmarks via Basecamp's public API (`GET /my/bookmarks.json`, `POST/DELETE /recordings/{id}/bookmark.json`) with optimistic `B` toggle, rollback, `--read-only` gate, and a `[1]─Workspace → Bookmarks` view.
  - Start or reopen a 1:1 Ping from People (`i` / `m`) or Pings (`a`) using `POST /circles.json` `{ "user_ids": [id] }`, reusing an existing direct Ping when already cached.
  - Live in-TUI multi-account switcher (`Ctrl+K → Switch account`) that retargets all background workers with epoch stale-reply protection and swaps per-account `0600` caches.
  - OSC-52 clipboard yank (`y`) for the selected Basecamp URL or title, including tmux DCS passthrough and `--read-only`.

### Changed & Fixed
- Renamed workspace `"Assignments"` label to Basecamp 5's `"Tasks"` across the TUI, docs, and README screenshots (rendered with seamless vector box borders via `make screenshots`).
- Live-testing polish ([#13](https://github.com/shawnyeager/lazycamp/pull/13)): `g` / `G` (`Home` / `End`) jump in `[3]─Main` lists, full Document & Message body previews in Bookmarks/Search/Notifications, `f` jump from Notifications/Activity into nested Docs subfolders, persistent `RO · ` status badge during `Syncing`/`Downloading`, and `Not signed in · cached` indicator on unauthenticated cached startup.
- Clarified `ca roots` check in `lazycamp doctor` (`ok  system CA bundle` on native builds, `ok  bundled /zip/cacert.pem` on Cosmopolitan APE).

## [0.2.0-alpha.1] - 2026-12-30

### Added
- **In-TUI Global Search & Jump-to-Context** ([#1](https://github.com/shawnyeager/lazycamp/issues/1), [#8](https://github.com/shawnyeager/lazycamp/pull/8)):
  - Dedicated `[1]─Workspace → Search` view (`S` or unmatched query in `Ctrl+K`) querying Basecamp's `GET /search.json` with debounced typing, stale-response rejection, type filters (`All`, `To-dos`, `Cards`, `Messages`, `Docs` including files & folders, `Schedule`), and project scope toggle (`p`).
  - `Enter` from Search and `f` from Assignments, Notifications, Calendar, Activity, and `[4]─Details` jump straight into the item's project, tool, nested folder, and selected row (with automatic parent project sync on first-open nested Docs).
- **Editing, Due Dates, Fuzzy Assignees & Undoable Trash** ([#2](https://github.com/shawnyeager/lazycamp/issues/2), [#7](https://github.com/shawnyeager/lazycamp/pull/7)):
  - Inline title/subject editing (`e`), edit-your-latest-comment (`E` in `[4]─Details`), quick due-date shorthand (`d`: `today`, `tmrw`, `+3d`, `+1w`, `YYYY-MM-DD`, or `clear`), fuzzy multi-select assignee picker (`A`, `Space` toggle, `Enter` save), and undoable trash/restore (`D` / `u` via `PUT /recordings/{id}/status/active.json`) with rollback on failure and `--read-only` guards.
- **Multi-Line `$EDITOR` Authoring, Docs & `@mentions`** ([#3](https://github.com/shawnyeager/lazycamp/issues/3), [#9](https://github.com/shawnyeager/lazycamp/pull/9)):
  - `Ctrl+E` cleanly suspends raw terminal mode, launches `$VISUAL` / `$EDITOR` on a `0600` temp Markdown file, converts Markdown (headings, lists, blockquotes, fenced/inline code, safe links, file attachment `sgid` round-trips) to Basecamp HTML, and repaints cleanly on exit.
  - `@Name` completion (`Tab`, `↑`/`↓`, `Esc`) backed by cached `store.people`, expanding to Basecamp `<bc-attachment sgid="..."></bc-attachment>` mentions (including `content_type: "text/html"` in Campfire & Pings).
  - Create (`a` / `Ctrl+E`) and edit (`e` / `Ctrl+E`) Basecamp Docs in root and nested vaults, plus safe multi-line draft preservation on non-zero editor exit, blank title/subject, or failed submission.

### Changed
- Recolored static fallback app icons (`assets/icon.svg`, `assets/icon-logo.svg`, and 256px PNGs) to Basecamp's live blue-green OKLCH palette (Omarchy live theme-adaptable icon templates unchanged).
- Centered the bottom-right Braille sync spinner (`⠋⠙⠹⠸⠼⠴⠦⠧`) for clean vertical alignment and refreshed README screenshots.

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
