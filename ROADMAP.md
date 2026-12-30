# Roadmap (Basecamp 5 Feature Parity)

**lazycamp** prioritizes the daily terminal triage and execution loop first. Below is our tracked gap roadmap against Basecamp 4/5 Web, grounded in the official Basecamp 4/5 REST API.

## Shipped in `v0.2.0-alpha.1`
- **In-TUI Global Search & Jump-to-Context** ([#1](https://github.com/shawnyeager/lazycamp/issues/1)): `S` / `Ctrl+K` server search (`GET /search.json`) with type (`[ ]`) & project (`p`) filters, plus `Enter` / `f` jump-to-context into any project, tool, or nested folder.
- **Editing, Trashing, Assignees & Due Dates** ([#2](https://github.com/shawnyeager/lazycamp/issues/2)): `e` / `E` editing, `d` due-date shorthand (`today`, `tmrw`, `+3d`, `+1w`, `YYYY-MM-DD`, `clear`), `A` fuzzy assignee multi-picker, and `D` / `u` undoable trash & restore.
- **Multi-Line `$EDITOR` Authoring & `@mentions`** ([#3](https://github.com/shawnyeager/lazycamp/issues/3)): `Ctrl+E` Markdown authoring in `$VISUAL`/`$EDITOR` for messages, docs, comments, Campfire, Pings, and Check-ins, plus `@Name` completion → `<bc-attachment sgid="...">` mentions and safe multi-line draft recovery.

## Shipped in `v0.1.0-alpha.1`
- **Visual Calendar & Global "My Schedule"**: Global `[1]─Calendar` + per-project `Schedule` with interactive Month grid & chronological Agenda, recurring occurrence & due-item overlay, full `[4]─Details` (date spans, participants, clickable `Join meeting` link), and inline create (`a`), edit (`e`), and trash (`D`).

## Planned Next (`v0.2` – `v0.3`)

4. **Card Table & To-do Completeness** ([#4](https://github.com/shawnyeager/lazycamp/issues/4))
   - Interactive **Steps / Subtasks** toggling and creation in `[4]─Details`.
   - Card Table **On-Hold** drawer, `Space` quick-Done on board cards, project **Completed** to-dos toggle, and support for multiple boards/tools of the same type per project.
5. **Direct File Downloads, Email Forwards & Doors** ([#5](https://github.com/shawnyeager/lazycamp/issues/5))
   - Streaming file downloads (`d` in Docs & Files / attachments).
   - Surface project **Email Forwards** (`inbox`) and external **Doors** dock links (Basecamp Docs create/edit via `$EDITOR` shipped in `v0.2.0-alpha.1`).
6. **Personal Workflow Polish** ([#6](https://github.com/shawnyeager/lazycamp/issues/6))
   - **Bookmarks** (`B` toggle + workspace view), **Start New Ping** from People/Pings, in-TUI **multi-account switcher**, and OSC-52 clipboard yank (`y`).

## Explicit Non-Goals (Use `o` to Open in Browser or `basecamp` CLI for Scripting)

To keep **lazycamp** fast, small (`3.7 MB` native / `9.8 MB` dual-arch APE), and reliable across every terminal:

- Shell scripting & agent automation (pair with the official [`basecamp` CLI](https://github.com/basecamp/basecamp-cli) — same OAuth session).
- Account admin, billing, user invitations, permissions, and project/template/dock setup.
- WYSIWYG drag-and-drop rich-text toolbar chrome and visual Gantt Lineup editing.
- Complex recurrence-rule builders and iCal feed setup (one-time browser flows).
- Terminal graphics-protocol image lightboxes / video playback (download + system viewer or `o` works everywhere).
- Undocumented private ActionCable WebSockets (adaptive `ETag` `304` + `Fresh-After` polling stays resilient and documented).
