<p align="center">
  <img src="assets/icon.svg" width="84" height="84" alt="lazycamp icon">
</p>

<h1 align="center">lazycamp</h1>

<p align="center">
  <strong>A lazygit-style terminal cockpit for Basecamp — written in <a href="https://blood.so">Blood</a>.</strong><br>
  Keyboard-first TUI companion to <a href="https://github.com/basecamp/basecamp-cli"><code>basecamp-cli</code></a>, built to live alongside <code>lazygit</code> and <code>lazydocker</code>.
</p>

<p align="center">
  <a href="https://blood.so"><img src="https://img.shields.io/badge/built_with-Blood_0.0.28-c92a3e.svg" alt="Built with Blood 0.0.28"></a>
  <a href="https://madewithblood.com/p/shawnyeager/lazycamp"><img src="https://img.shields.io/badge/showcase-madewithblood.com-8b1e2d.svg" alt="Made with Blood"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="MIT License"></a>
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/release-v1.0.2-brightgreen.svg" alt="v1.0.2"></a>
  <a href="TESTING.md"><img src="https://img.shields.io/badge/testing-guide-green.svg" alt="Testing Guide"></a>
</p>

<p align="center">
  <img src="assets/screenshots/demo.gif" alt="lazycamp 4-panel cockpit demo: navigating tasks, calendar, and nudging a Braille Hill Chart" width="900">
</p>

---

## Built with Blood — Small, Instant, Zero GC

`lazycamp` is a real-world showcase of **[Blood](https://github.com/anomalyco/blood) `0.0.28`** ([blood.so](https://blood.so) · [madewithblood.com](https://madewithblood.com)): zero garbage collection, zero `unsafe` in application code, typed side effects, and native LLVM compilation. It opens in **0 ms** from local cache, cold-loads in **<500 ms**, and ships at a fraction of typical Go TUI sizes:

| Binary | Language | Targets | Uncompressed |
|---|---|---|---:|
| **`lazycamp`** (Omarchy native) | **Blood `0.0.28`** | Linux `x86_64` (`2.1 MB` `.tar.gz` w/ icons) | **4.4 MB** |
| **`lazycamp.com`** (Cosmopolitan APE) | **Blood `0.0.28`** | **Dual-arch `x86_64` + `aarch64`** (Linux, macOS, Windows, BSD + Mbed TLS 3.6.8 + CA roots) | **11.6 MB** |
| `lazydocker` | Go | Single-arch Linux `x86_64` | 13.2 MB |
| `lazygit` | Go | Single-arch Linux `x86_64` | 23.0 MB |
| `basecamp` CLI | Go | Single-arch Linux `x86_64` | 53.2 MB |

> Even the **fat dual-arch** `lazycamp.com` (packing `x86_64` + `aarch64` + statically linked Mbed TLS + Mozilla CA roots) is smaller than single-arch `lazydocker` and about half the size of `lazygit`.

---

## Showcase

<table>
  <tr>
    <td align="center" width="50%">
      <img src="assets/screenshots/cockpit-blood.png" alt="lazycamp built-in --theme blood preset"><br>
      <sub><b>Built-in Blood Theme</b> — <code>lazycamp --theme blood</code></sub>
    </td>
    <td align="center" width="50%">
      <img src="assets/screenshots/calendar-dark.png" alt="lazycamp visual Month Calendar grid, Day Agenda, and event details"><br>
      <sub><b>Global &amp; Project Calendar</b> — Month Grid, Agenda &amp; inline CRUD</sub>
    </td>
  </tr>
  <tr>
    <td align="center" width="50%">
      <img src="assets/screenshots/hillchart-dark.png" alt="lazycamp Braille Hill Chart view"><br>
      <sub><b>Braille Hill Charts</b> — live progress with <code>H</code>/<code>L</code> nudging</sub>
    </td>
    <td align="center" width="50%">
      <img src="assets/screenshots/cockpit-light.png" alt="lazycamp live-adapted to Catppuccin Latte light theme"><br>
      <sub><b>Live Omarchy Themes</b> — hot-reloads dark &amp; light <code>colors.toml</code></sub>
    </td>
  </tr>
</table>

---

## What's Inside

- **4-Panel Cockpit** — `[1]─Workspace`, `[2]─Projects`, `[3]─Main`, and `[4]─Details` with `+`/`_` zoom, `Ctrl+K` command palette, `@` in-app account switcher (plus clickable `@Account` status badge), `/` universal search, clickable OSC-8 links, and searchable `?` help.
- **Global & Project Calendar** — interactive Month Grid + Day Agenda merging events, recurring occurrences, and due tasks, with participants, clickable `Join meeting` links, and inline `a`/`e`/`D` CRUD.
- **Core Basecamp Coverage** — Tasks, Notifications (with Bubble-ups), Calendar & Schedule, Pings, Activity, People, To-dos, Braille Hill Charts, Kanban Card Tables, Message Board, Campfire, Check-ins, Docs & Files (with downloads), Email Forwards, Doors, Comments, and Emoji Boosts.
- **Instant & Offline-First** — `0 ms` cached startup (per-account `0600` local snapshots), 8-slot HTTP/1.1 keep-alive TLS pool, optimistic non-blocking writes with rollback, and automatic background sync.
- **Clean Companion to `basecamp-cli`** — shares your `basecamp auth login` session (with auto account discovery, live `@` account switching, & `401` refresh) and keeps a razor-thin CLI (`sync`, `auth`, `doctor`, `platform`, `version`) with zero command overlap.
- **Native Omarchy Integration** — `500 ms` live `colors.toml` theme reload plus **Papercraft**, **Arcade**, & **Cutout** `*.svg.tpl` theme-adaptable icons and titlebar emblem.

---

## Install

**Omarchy Linux / Linux `x86_64`** (native `4.4 MB` binary + theme-adaptable icons + launcher):

```sh
curl -fsSL https://raw.githubusercontent.com/shawnyeager/lazycamp/master/scripts/install.sh | sh
```

**Arch Linux (AUR)**:

```sh
yay -S lazycamp-bin
```

**macOS (Apple Silicon & Intel), Linux `aarch64`, or BSD** (single-file `11.6 MB` Fat APE):

```sh
curl -fsSL https://raw.githubusercontent.com/shawnyeager/lazycamp/master/scripts/install.sh | sh -s -- --ape
# or via Homebrew:
brew install shawnyeager/tap/lazycamp
```

**Windows (`x86_64` / `aarch64`)**: download `lazycamp.com` from the [latest release](https://github.com/shawnyeager/lazycamp/releases) and run `.\lazycamp.com` in Windows Terminal.

---

## Quick Start

```sh
# 1. Authenticate (reuses basecamp-cli automatically, or pass a token directly)
basecamp auth login            # recommended (auto-detected + auto-refreshed)
# lazycamp auth token <token>  # alternative: save Bearer token (0600)

# 2. Verify auth, theme, icons, TLS, and API latency
lazycamp doctor --check-api

# 3. Launch (try --read-only first when exploring a live company workspace)
lazycamp --read-only           # safe mode: blocks all write actions
lazycamp                       # full interactive cockpit
lazycamp --theme blood         # obsidian & crimson built-in Blood theme
```

New here? Start with `--read-only` and the 5-minute **[TESTING.md](TESTING.md)** guide.

---

## Essential Keys

Press **`?`** in-app or see **[docs/KEYBINDINGS.md](docs/KEYBINDINGS.md)** for the full reference.

| Keys | Action |
|---|---|
| `1` `2` `3` `4` · `h`/`j`/`k`/`l` | Focus panels · navigate lists, cards, or Calendar days/weeks |
| `[` / `]` · `Tab` · `+` / `_` | Switch inline panel tabs · cycle zoom (`Normal → Half → Full`) |
| `Space` · `u` · `a` · `c` · `b` | Complete/reopen · undo · add item/event · comment · emoji boost |
| `<`/`>` · `t` · `v` · `e`/`D` | Calendar prev/next month · Today · Grid ↔ Agenda · edit/trash event |
| `/` · `Ctrl+K` · `@` · `o` / `O` | Filter or search · fuzzy jump · switch account · open in Basecamp / browser |
| `R` · `?` · `q` | Sync now · searchable help · flush writes & quit |

---

## Documentation

| Doc | What's Inside |
|---|---|
| **[TESTING.md](TESTING.md)** | 5-minute first-run checklist, `--read-only` guide, known limitations, and bug reporting |
| **[docs/KEYBINDINGS.md](docs/KEYBINDINGS.md)** | Complete keyboard shortcut reference by context |
| **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** | Blood `0.0.28` architecture, Cosmopolitan Fat APE internals, and building from source |
| **[ROADMAP.md](ROADMAP.md)** | Basecamp feature-parity roadmap |
| **[docs/PRODUCT.md](docs/PRODUCT.md)** | Cockpit specification, capabilities, and craft commitments |
| **[SECURITY.md](SECURITY.md)** · **[CONTRIBUTING.md](CONTRIBUTING.md)** · **[CHANGELOG.md](CHANGELOG.md)** | Security guarantees, contributor workflow, and release history |

---

## License

[MIT](LICENSE) — Unofficial open-source client, not affiliated with or endorsed by 37signals / Basecamp.
