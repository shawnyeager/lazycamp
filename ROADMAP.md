# Roadmap (Basecamp 5 Feature Parity)

**lazycamp** prioritizes the daily terminal triage and execution loop first. Below is our tracked gap roadmap against Basecamp 4/5 Web, grounded in the official Basecamp 4/5 REST API.

## Shipped in `v0.1.0-alpha.1`
- **Visual Calendar & Global "My Schedule"**: Global `[1]─Calendar` + per-project `Schedule` with interactive Month grid & chronological Agenda, recurring occurrence & due-item overlay, full `[4]─Details` (date spans, participants, clickable `Join meeting` link), and inline create (`a`), edit (`e`), and trash (`D`).

## Planned Next (`v0.2` – `v0.3`)

1. **In-TUI Global Search & Jump-to-Context**
   - Bring Basecamp's `GET /search.json?q=...` directly into the TUI (`Ctrl+K` / dedicated search view) with type & project filters and `Enter` jump-to-item navigation (also usable from Notifications, Assignments, Calendar, and Activity).
2. **Editing, Trashing, Assignees & Due Dates (To-dos, Cards, Messages)**
   - `e` to edit existing to-dos, cards, messages, and comments; `D` to trash/archive with undo/restore.
   - Fuzzy assignee multi-picker (backed by cached `store.people`) and quick date input (`today`, `tmrw`, `+3d`, `YYYY-MM-DD`).
3. **Multi-Line `$EDITOR` Authoring & `@mentions`**
   - `Ctrl+E` to compose/edit long messages, docs, and comments in `$VISUAL`/`$EDITOR` as Markdown → Basecamp HTML.
   - `@Name` completion expanding to Basecamp `<bc-attachment sgid="...">` mentions that trigger real notifications.
4. **Card Table & To-do Completeness**
   - Interactive **Steps / Subtasks** toggling and creation in `[4]─Details`.
   - Card Table **On-Hold** drawer, `Space` quick-Done on board cards, project **Completed** to-dos toggle, and support for multiple boards/tools of the same type per project.
5. **Direct File Downloads, Doc Editing, Email Forwards & Doors**
   - Streaming file downloads (`d` in Docs & Files / attachments).
   - Create & edit Basecamp Docs via `$EDITOR`.
   - Surface project **Email Forwards** (`inbox`) and external **Doors** dock links.
6. **Personal Workflow Polish**
   - **Bookmarks** (`B` toggle + workspace view), **Start New Ping** from People/Pings, in-TUI **multi-account switcher**, and OSC-52 clipboard yank (`y`).

## Explicit Non-Goals (Use `o` to Open in Browser or `basecamp` CLI for Scripting)

To keep **lazycamp** fast, small (`3.7 MB` native / `9.8 MB` dual-arch APE), and reliable across every terminal:

- Shell scripting & agent automation (pair with the official [`basecamp` CLI](https://github.com/basecamp/basecamp-cli) — same OAuth session).
- Account admin, billing, user invitations, permissions, and project/template/dock setup.
- WYSIWYG drag-and-drop rich-text toolbar chrome and visual Gantt Lineup editing.
- Complex recurrence-rule builders and iCal feed setup (one-time browser flows).
- Terminal graphics-protocol image lightboxes / video playback (download + system viewer or `o` works everywhere).
- Undocumented private ActionCable WebSockets (adaptive `ETag` `304` + `Fresh-After` polling stays resilient and documented).
