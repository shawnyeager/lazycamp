# Keyboard Shortcuts

Press **`?`** anywhere inside `lazycamp` for an interactive, searchable copy of this reference.

## Navigation & Focus

| Key | Action |
|---|---|
| `1` / `2` / `3` / `4` | Focus `[1]─Workspace`, `[2]─Projects`, `[3]─Main`, or `[4]─Details` |
| `h` / `l` or `←` / `→` | Focus left/right panel, switch Card Table column, or step Calendar days (`±1d`) |
| `j` / `k` or `↓` / `↑` | Move selection, scroll `[4]─Details` / Campfire, or step Calendar weeks (`±7d`) |
| `J` / `K` or `PgDn` / `PgUp` | Scroll `[4]─Details` without leaving `[3]─Main` |
| `g` / `G` | Jump to top or bottom of the active panel |
| `[` / `]` or `Tab` / `Shift+Tab` | Switch inline panel tabs (filters in Workspace, tools in Projects). In `[4]─Details`, `[` / `]` or `p` / `n` select the previous / next step |
| `Enter` | Open selected item, folder, project, or Door, or focus `[4]─Details` |
| `Esc` | Close modal/input, clear active `/` filter, go up a folder, or return to `[3]─Main` |

## Views, Zoom & Jump

| Key | Action |
|---|---|
| `+` / `_` | Cycle screen zoom (`Normal → Half → Full` and back) |
| `Ctrl+B` | Toggle left navigation panels (`[1]─Workspace` & `[2]─Projects`) |
| `Ctrl+K` | Fuzzy command palette (jump to any project, workspace view, **Bookmarks**, **Switch account**, **Campfire** mode, or type a query to search Basecamp) |
| `@` | Switch Basecamp account (filterable picker; you can also click the `@Account` badge in the status bar) |
| `S` | Open Global Search (`GET /search.json`) across Basecamp (`[ ]` filter type, `p` toggle project scope, `Enter` jump to context) |
| `f` | Jump from Tasks, Notifications, Calendar, Activity, Search, or Bookmarks straight into the item's project & tool |
| `/` | Filter `[2]─Projects` and `[3]─Main`, edit Global Search query, or search inside `[4]─Details` |
| `n` / `N` | Jump to next / previous `/` search match in `[4]─Details` |

## Calendar & Schedule

| Key | Action |
|---|---|
| `h` / `l` or `←` / `→` | Move selected day (`±1d`) on the Month Grid |
| `j` / `k` or `↓` / `↑` | Move selected week (`±7d`) on the Month Grid (or next/prev event in Agenda) |
| `<` / `>` | Previous / next month |
| `t` | Jump to Today |
| `v` | Toggle Month Grid ↔ Agenda list |
| `n` / `p` | Cycle events on the selected day |
| `a` | Add a schedule entry inline (`Summary \| HH:MM-HH:MM`) |
| `e` / `D` | Edit or trash the selected schedule entry |

## Actions & Authoring

| Key | Action |
|---|---|
| `Space` / `x` | Complete or reopen a to-do or Card Table card (moves the card to Done, or back to its origin column). In `[4]─Details`, toggles the selected step |
| `u` | Undo last completion or trash (`PUT /recordings/{id}/status/active.json`) |
| `a` | Add a to-do, card, message, doc, or calendar event inline. In `[4]─Details` on a to-do or card, add a step |
| `1`–`9` | In `[4]─Details`, toggle that numbered step when the item has that many steps. Otherwise `1`–`4` still focus panels |
| `C` | Show or hide completed to-dos in the project To-dos tool (`GET /todolists/{id}/todos.json?completed=true`) |
| `w` / `W` | On Card Table: `w` shows or hides the column On-hold drawer; `W` moves the selected card into or out of On-hold |
| `Ctrl+E` | Open `$VISUAL` / `$EDITOR` for multi-line Markdown + `@mentions` (messages, docs, comments, Campfire, Pings, Check-ins; also works inside any inline composer) |
| `@` + `Tab` | Autocomplete `@Name` mentions from cached team people (expands to `<bc-attachment sgid="...">` on submit) |
| `e` / `E` | Edit selected to-do, card, message, doc, or calendar event (`E` in `[4]─Details` edits your latest comment; in Notifications: mark read / mark all read) |
| `d` | On to-dos & cards, quick due-date editor (`today`, `tmrw`, `+3d`, `+1w`, `YYYY-MM-DD`, or `clear`). On anything else, download its file to `$XDG_DOWNLOAD_DIR` or `~/Downloads`: an upload in Docs & Files, or an attachment in the item's text or comments. Several files open a picker. Works in `--read-only` |
| `A` | Fuzzy multi-select assignee picker on to-dos & cards (`Space` toggle, `Enter` save) |
| `D` | Trash selected to-do, card, message, doc, or calendar event (undoable with `u`) |
| `c` | Comment on the selected item. Email Forward replies are read-only in Basecamp's API, so use `o` to reply in the browser |
| `b` | Add an Emoji Boost (`1`–`8`) |
| `i` / `r` | Write in Campfire or Ping / answer a Check-in |
| `i` / `m` | From People, start or open a 1:1 Ping with the selected person |
| `a` | From Pings, pick a person and start a new Ping |
| `B` | Bookmark or unbookmark the selected recording (`GET/POST/DELETE` Basecamp bookmarks API) |
| `H` / `L` | Move selected Kanban card left/right, or nudge Hill Chart dot by `5%` |

## Links & System

| Key | Action |
|---|---|
| `y` | Copy the selected item's Basecamp URL, or its title if it has no URL, via OSC-52 |
| `o` | Open selected item in Basecamp in your default browser. On a Door, open the outside link it points to |
| `O` | Open external link(s) from `[4]─Details` (mouse click also works on rendered OSC-8 links) |
| `R` | Sync now (automatic polling also runs every `LAZYCAMP_POLL_SECONDS`, default `60`s) |
| `?` | Open searchable keyboard reference |
| `q` / `Ctrl+C` | Flush any in-flight mutations and quit cleanly |
