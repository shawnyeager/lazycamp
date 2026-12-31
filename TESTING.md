# Alpha & Beta Testing Guide

Thanks for testing **lazycamp**! This 5-minute guide gets you installed, connected safely, and reporting high-signal feedback.

---

## 1. Install (30 seconds)

### Omarchy Linux / Linux `x86_64` (includes theme-adaptable icons & launcher)
```sh
curl -fsSL https://raw.githubusercontent.com/shawnyeager/lazycamp/master/scripts/install.sh | sh
```

### macOS (Apple Silicon & Intel), Linux `aarch64`, or BSD (Cosmopolitan Fat APE)
```sh
curl -fsSL https://raw.githubusercontent.com/shawnyeager/lazycamp/master/scripts/install.sh | sh -s -- --ape
```

### Windows (`x86_64` / `aarch64`)
Download `lazycamp.com` from the latest GitHub Release and run it directly in Windows Terminal (`.\lazycamp.com doctor`, `.\lazycamp.com`).

---

## 2. Connect Your Basecamp Account

**Easiest path (auto-detected):** if you already use the official [`basecamp` CLI](https://github.com/basecamp/basecamp-cli):
```sh
basecamp auth login
lazycamp doctor --check-api
```

**Or use a Bearer access token directly:**
```sh
lazycamp auth token <your_access_token>
lazycamp doctor --check-api
```

**Have multiple Basecamp accounts?**
```sh
lazycamp auth accounts
lazycamp auth account <account_id>
# Or override for a single run:
lazycamp --account <account_id>
```

---

## 3. Start in Safe Read-Only Mode First

If you're testing against a live company Basecamp account, launch in read-only mode first so accidental keypresses (`Space`, `H`/`L`, `e`, `a`) cannot mutate anything:

```sh
lazycamp --read-only
```

You'll see `RO · lazycamp` in the bottom-right status bar. Once you're comfortable with the shortcuts (`?`), relaunch with `lazycamp` to test writes.

---

## 4. Five-Minute Test Checklist

Please try these flows and let us know what felt great, slow, confusing, or broken:

1. **Cold start & cached restart**: Launch `lazycamp`, time how quickly Tasks + Projects appear, quit (`q`), and relaunch — the second start should be instant from local cache.
2. **4-panel navigation & zoom**: Jump between `[1]─Workspace`, `[2]─Projects`, `[3]─Main`, and `[4]─Details` (`1`–`4`, `h`/`l`, `j`/`k`), toggle zoom (`+` / `_`), and open `Ctrl+K` fuzzy jump.
3. **Universal `/` search**:
   - Press `/` in `[2]─Projects` to filter projects.
   - Open a long Document or Message, focus `[4]─Details` (`4` or `Enter`), press `/`, type a word, and cycle matches with `n` / `N`.
4. **Calendar & Schedule**: Open **`Calendar`** in `[1]─Workspace`, navigate days/weeks (`h/j/k/l`), step months (`<` / `>`), jump back to Today (`t`), switch between Month Grid and Agenda (`]` or `v`), inspect event participants & `Join meeting` links in `[4]─Details`, and try `a` / `e` / `D` on a test event.
5. **Project tools**: Press `[` / `]` inside a project to step through To-dos, Hill Chart, Card Table, Messages, Campfire, Schedule, Check-ins, Docs & Files (open a nested folder with `Enter`, go up with `Esc`), Email Forwards, and Doors. An Email Forward shows its sender, text, and replies in `[4]─Details`. `Enter` or `o` on a Door opens the outside link. Duplicate dock tools get their own tab labeled with the tool title. On To-dos, `C` shows completed items so you can reopen them with `Space`. On Card Table, `Space` / `x` completes a card to Done, `w` opens the On-hold drawer, and `W` moves a card into or out of On-hold. In `[4]─Details`, `1`–`9` toggles a numbered step and `a` adds a step.
6. **Downloads**: Press `d` on a file in Docs & Files, or on a message, doc, or Email Forward with an attachment. The file lands in `$XDG_DOWNLOAD_DIR` or `~/Downloads`, a second copy becomes `file (1).pdf`, and `d` works in `--read-only`. Check that the file opens correctly.
7. **External links**: Press `o` (open in Basecamp), `O` (extract external links from the item), or click a rendered link in your terminal.
8. **Omarchy live themes & icons** (Omarchy users) or `--theme blood`:
   - Switch Omarchy themes (`omarchy theme set ...`) while `lazycamp` is open — the TUI palette should hot-reload within ~500 ms.
   - Switch Omarchy icon sets (`omarchy icons set Papercraft` / `Arcade` / `Original`) and check the launcher (`Super + Space`) and window titlebar icon.
9. **Writes (optional, without `--read-only`)**: Complete & undo (`Space`, `u`) a test to-do, trash & restore (`D`, `u`) a test doc, add a boost (`b`), add/edit/trash a test calendar event (`a`/`e`/`D`), or post a comment (`c`) on a scratch item.

---

## 5. Known Alpha Limitations

These are already tracked in [ROADMAP.md](ROADMAP.md)—no need to re-report unless you hit a crash:

- **Multi-line `$EDITOR` authoring & `@mentions` (`Ctrl+E` / `@` + `Tab`)**: Press `Ctrl+E` directly (or inside an inline composer) to compose/edit messages, docs, comments, Campfire, Pings, and Check-ins in `$VISUAL`/`$EDITOR` as Markdown with `@Name` completion (`<bc-attachment sgid="...">`); drafts are preserved if submission fails and blocked in `--read-only`.
- **Attachments**: `d` downloads files up to 32 MB. Use `o` for larger ones. Uploading files is not wired yet.
- **Email Forward replies**: Basecamp's API lists replies but cannot create them, so `c` points you to the browser (`o`).
- **Global server search (`S` / `Ctrl+K`)**: Press `S` (or type an unmatched query in `Ctrl+K`) to query `GET /search.json` across projects with type (`[ ]`) and project (`p`) filters, then press `Enter` (or `f` from Tasks/Notifications/Calendar/Activity) to jump straight into the recording's project & tool.
- **Bookmarks, Pings, accounts, yank**: `B` toggles a Basecamp bookmark (`POST/DELETE /recordings/{id}/bookmark.json`) and `[1]─Workspace → Bookmarks` lists `GET /my/bookmarks.json`. From People, `i` or `m` opens or creates a 1:1 Ping (`POST /circles.json` with `user_ids`). From Pings, `a` opens the person picker. `Ctrl+K → Switch account` changes the live account without restarting. `y` copies the selected URL through OSC-52, including in `--read-only`.

---

## 6. How to Report Bugs or Feedback

When filing a bug, attach the redacted diagnostic output (safe for public issues—masks your account ID and home directory):

```sh
lazycamp doctor --check-api --redact
```

If something fails inside the TUI (unexpected HTTP status, slow endpoint, or failed mutation), reproduce it with redacted diagnostic logging enabled:

```sh
LAZYCAMP_LOG=/tmp/lazycamp.log lazycamp
```

Then open a [Bug Report](https://github.com/shawnyeager/lazycamp/issues/new?template=bug_report.yml) or share impressions via [Alpha Feedback](https://github.com/shawnyeager/lazycamp/issues/new?template=alpha_feedback.yml).
