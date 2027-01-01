# Design System — Lazycamp (LazyGit 4-Panel Cockpit)

Grounded in LazyGit's framed multi-panel keyboard ergonomics and built on Blood `0.0.28`'s first-party `pkg/tui` (`tui`, `tui.kit`, `terminal`, `ui.tokens`, `ui.doc`).

## Aesthetic Direction: Framed Keyboard Cockpit with Live Omarchy Theme

The terminal starts immediately at row 0 with four crisp rounded panels — zero wasted top banners, zero floating divider bars, and zero browser-clone fluff. Focus is unmistakable: the active panel border illuminates in Omarchy's active Hyprland border/accent token while inactive panels recede into Omarchy's inactive border token.

## Hard Refusals (Craft Floor)

1. **No floating divider bars or card grids.** Every panel is a complete `.Rounded` LazyGit window with continuous box-drawing headers (`╭─[1]─Workspace─╮`), right-border scrollbar thumb (`▐`), and bottom-right item counters (`1 of 52─╯`). Never nest boxes inside boxes.
2. **No pill/badge spam or debug chrome.** Never stamp repeated tool chips onto project rows, never render decorative stat bars, and never show internal build telemetry (`APE`, `DEMO`, `0.0ms`) inside the workspace.
3. **No Unicode emojis masquerading as UI icons.** Chrome uses monochrome glyphs only (`○`, `✓`, `●`, `▸`, `›`, `─`, `▐`). Genuine user-authored emoji in Basecamp boosts and Campfire stays intact.
4. **No blocking UI states.** Show cached offline snapshot data in `0 ms`, run reads/writes/polling on five dedicated background workers (`sync`, `detail`, `search`, `mutation` FIFO, `download`), and update state optimistically with clean rollback and draft restoration on failure.
5. **No unnecessary modals.** Quick-add (`a`), comment (`c`), chat/ping reply (`i`), check-in answer (`r`), boost picker (`b`), and literal filter/search (`/`) open inline inside the panel. Only these overlays use `tui.kit.modal`: the command palette (`Ctrl+K`), searchable keybindings (`?`), the external link picker (`O`), the file picker (`d` on an item with several files), the assignee picker (`A`), the new Ping picker (`a` in Pings), the account switcher (`Ctrl+K → Switch account`), and Campfire mode (`Ctrl+K → Campfire`).

## Surface & Color Hierarchy (Full Live Omarchy `colors.toml` Sync)

All colors are parsed from `${XDG_STATE_HOME:-$HOME/.local/state}/omarchy/current/theme/colors.toml` (with `~/.config/omarchy/current/` fallback) via Blood `pkg/toml` and hot-reloaded automatically every 500 ms whenever `theme.generation` or `colors.toml` changes (supporting both dark and light Omarchy themes):

- **Full Modern Omarchy Schema**: reads `mode` (`"dark"` / `"light"`), `background`, `dark_background`, `darker_background`, `lighter_background`, `foreground`, `dark_foreground`, `light_foreground`, `bright_foreground`, `accent`, `selection`, `muted`, `hyprland_active_border`, `hyprland_inactive_border`, named colors (`red`, `green`, `yellow`, `orange`, `blue`, `cyan`, `magenta`, `brown`, `bright_*`), plus legacy `color0`–`color15`.
- **Contrast Guarantee**: enforces WCAG AA (`>= 4.5:1`) contrast on `quiet` and `faint` text against `background` across both dark and light palettes.
- **Flush Selection Bars**: selected rows run edge-to-edge across the panel's inner width in Omarchy's `selection` surface with bold foreground and an accent `▸` marker.

## 4-Panel Geometry & LazyGit Zoom

- **`[1]─Workspace`** (left column, `22 cols`, `10 rows` including the border): `Tasks`, `Notifications`, `Calendar`, `Pings`, `Activity`, `People`, `Search`, `Bookmarks`. Every view except `Activity` shows a live count when it is above zero.
- **`[2]─Projects`** (left column, `22 cols`, fill height): active projects with Basecamp color dots and active marker.
- **`[3]─Main`** (center flex fill): active view with **inline panel tabs inside its top border** (`[` / `]` or `Tab` / `Shift+Tab`), right-border scrollbar thumb (`▐`), and bottom-right item counter (`1 of 52` or `Col 1/9 · 1 of 5`).
- **`[4]─Details`** (right reading/inspection pane, `36%` when browsing `[3]`, expanding smoothly to `48%` when focused via `4` or `l`): dynamic editorial wrapping (`<= 72ch`), rich HTML rendering, checklist steps, boosts, comments, Ping DMs, Check-in answers, inline `/` search highlights (`n`/`N`), and OSC-8 clickable `Open in Basecamp ↗` links.
- **LazyGit Screen Zoom (`+` / `_`)**: cycles `Normal` (all 4 panels) → `Half` (hides left rail, Main + Details fill full width) → `Full` (focused panel fills 100%).
- **Bottom Bar (1 row)**: contextual accent keyhints on the left (swapped for toast feedback on mutation/error) and quiet sync/write/zoom status on the right.

## Mechanical & Behavioral Craft Gates (Automated in `make verify`)

1. `blood check` + `blood lint --dead --entry lazycamp.main` (`0` errors, `0` lint findings, `0` dead definitions on Blood `0.0.28`).
2. `tui.lint_layout == 0`, `tui.audit_frame == 0`, and `tui.audit_focus == 0` across all 8 Workspace views, all 10 Project tools, all 4 focus panes, all 3 zoom modes, and `140×40`, `116×34`, `80×24`.
3. `scripts/test-tui-flows.py` runs 51 tmux end-to-end behavioral checks against **both** the native Omarchy binary and the fat Cosmopolitan APE (`dist/lazycamp.com`) — covering LazyGit focus/zoom, non-blocking async writes & rollback, automatic background poll timer, live Omarchy dark↔light theme hot-reload, >10-page `Link` pagination, universal `/` search (`n`/`N`), external links (`o`/`O` + mouse clicks), Check-ins, Pings, Activity, People, Boosts, and every core triage workflow.
4. Read-only live screenshot inspection against real Basecamp 5 data verifying contrast, borders, wrapping, and zero clutter.
