# Roadmap (Basecamp 5 Feature Parity)

**lazycamp** prioritizes the daily terminal triage and execution loop first. Below is our tracked gap roadmap against Basecamp 4/5 Web, grounded in the official Basecamp 4/5 REST API.

## Shipped on `master` (Next Release)
- **Card Table & To-do Completeness** ([#4](https://github.com/shawnyeager/lazycamp/issues/4)): interactive **Steps / Subtasks** (`1`–`9`, `Space`, `a`, `[`/`]`/`p`/`n`), Card Table **On-Hold** drawer (`w` / `W`), `Space` quick-Done + `u` undo on board cards, project **Completed** to-dos toggle (`C`), and duplicate dock-tool tabs.
- **Direct File Downloads, Docs Trash, Email Forwards & Doors** ([#5](https://github.com/shawnyeager/lazycamp/issues/5)): background streaming file downloads (`d`, up to 32 MB, safe naming, `--read-only` enabled), Docs trash & undo (`D` / `u`), **Email Forwards** with replies, and **Doors** dock links (`Enter` / `o`).
- **Personal Workflow Polish** ([#6](https://github.com/shawnyeager/lazycamp/issues/6)): API-backed **Bookmarks** (`B` + `[1]─Workspace → Bookmarks`), **Start New Ping** from People (`i`/`m`) & Pings (`a`), live in-TUI **multi-account switcher** (`Ctrl+K → Switch account`), and OSC-52 clipboard yank (`y`).

## Shipped in `v0.2.0-alpha.1`
- **In-TUI Global Search & Jump-to-Context** ([#1](https://github.com/shawnyeager/lazycamp/issues/1)): `S` / `Ctrl+K` server search (`GET /search.json`) with type (`[ ]`) & project (`p`) filters, plus `Enter` / `f` jump-to-context into any project, tool, or nested folder.
- **Editing, Trashing, Assignees & Due Dates** ([#2](https://github.com/shawnyeager/lazycamp/issues/2)): `e` / `E` editing, `d` due-date shorthand (`today`, `tmrw`, `+3d`, `+1w`, `YYYY-MM-DD`, `clear`), `A` fuzzy assignee multi-picker, and `D` / `u` undoable trash & restore.
- **Multi-Line `$EDITOR` Authoring & `@mentions`** ([#3](https://github.com/shawnyeager/lazycamp/issues/3)): `Ctrl+E` Markdown authoring in `$VISUAL`/`$EDITOR` for messages, docs, comments, Campfire, Pings, and Check-ins, plus `@Name` completion → `<bc-attachment sgid="...">` mentions and safe multi-line draft recovery.

## Shipped in `v0.1.0-alpha.1`
- **Visual Calendar & Global "My Schedule"**: Global `[1]─Calendar` + per-project `Schedule` with interactive Month grid & chronological Agenda, recurring occurrence & due-item overlay, full `[4]─Details` (date spans, participants, clickable `Join meeting` link), and inline create (`a`), edit (`e`), and trash (`D`).

## Explicit Non-Goals (Use `o` to Open in Browser or `basecamp` CLI for Scripting)

To keep **lazycamp** fast, small (`4.0 MB` native / `11 MB` dual-arch APE), and reliable across every terminal:

- Shell scripting & agent automation (pair with the official [`basecamp` CLI](https://github.com/basecamp/basecamp-cli) — same OAuth session).
- Account admin, billing, user invitations, permissions, and project/template/dock setup.
- WYSIWYG drag-and-drop rich-text toolbar chrome and visual Gantt Lineup editing.
- Complex recurrence-rule builders and iCal feed setup (one-time browser flows).
- Terminal graphics-protocol image lightboxes / video playback (download + system viewer or `o` works everywhere).
- Undocumented private ActionCable WebSockets (adaptive `ETag` `304` + `Fresh-After` polling stays resilient and documented).
