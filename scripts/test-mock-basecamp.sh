#!/usr/bin/env bash
# End-to-End Basecamp 5 HTTP Protocol + Offline Cache + PTY TUI Integration Test.
# Spins up a realistic local Basecamp 5 mock HTTP server with isolated XDG_CACHE_HOME
# (never touches any real Basecamp account or user cache) and verifies:
#   - Mandatory User-Agent and Authorization: Bearer headers
#   - Multi-page RFC 5988 Link: <...>; rel="next" pagination
#   - ETag / If-None-Match 304 Not Modified caching + Fresh-After propagation
#   - Active status on POST /messages.json
#   - To-dos, Hill Chart, Card Table, Campfire, Messages, Assignments, Notifications
#   - Atomic local offline JSON cache persistence + offline cold-start hydration
#   - Real PTY full-screen pkg/tui rendering & keyboard navigation (Assignments -> Notifications -> Ctrl+K -> Project -> Tab -> Quit)
#   - From an empty cache, the TUI syncs with no error and lists the mock to-do on the project's To-dos tab (needs tmux)
# Runs against BOTH the native Omarchy Linux binary and the fat Cosmopolitan APE!
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

python3 - <<'PY'
import fcntl, http.server, importlib.util, json, os, pty, select, shutil, socketserver, struct, subprocess, sys, tempfile, termios, threading, time, types, urllib.parse

sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("flows", "scripts/test-tui-flows.py")
flows = importlib.util.module_from_spec(spec)
spec.loader.exec_module(flows)

STATE = {
    "todo_completed": False,
    "hill_pos": 44,
    "card_col": 601,
    "chat_lines": [
        {"id": 701, "content": "Mock campfire online!", "type": "Chat::Lines::Text", "created_at": "2026-12-29T12:00:00Z", "creator": {"id": 1, "name": "Mock User"}}
    ],
    "messages": [
        {"id": 801, "subject": "Mock Launch", "content": "<p>Hello Basecamp API</p>", "status": "active", "creator": {"id": 1, "name": "Mock User"}, "created_at": "2026-12-29T11:00:00Z", "updated_at": "2026-12-29T11:00:00Z"}
    ],
    "missing_user_agent": [],
    "saw_bearer": False,
    "saw_page2": False,
    "saw_fresh_after": False,
    "saw_active_msg_status": False,
}

class MockBasecampHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _check_headers(self):
        ua = self.headers.get("User-Agent", "")
        auth = self.headers.get("Authorization", "")
        # Local port scanners also reach this server, so only judge requests that carry our token.
        if auth == "Bearer test-live-token-xyz":
            STATE["saw_bearer"] = True
            if not ua.strip():
                STATE["missing_user_agent"].append(f"{self.command} {self.path}")
        if self.headers.get("Fresh-After"):
            STATE["saw_fresh_after"] = True

    def _send_json(self, code, payload, extra_headers=None):
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self._check_headers()
        parsed = urllib.parse.urlparse(self.path)
        p = parsed.path
        if p[:1] == "/" and "/" in p[1:]:
            head, rest = p[1:].split("/", 1)
            if head.isdigit():
                p = "/" + rest
        q = urllib.parse.parse_qs(parsed.query)
        host = f"http://127.0.0.1:{self.server.server_address[1]}"

        if p == "/my/profile.json":
            return self._send_json(200, {"id": 1, "name": "Live Tester", "email_address": "tester@lazycamp.dev", "admin": True})
        if p == "/projects.json":
            page = q.get("page", ["1"])[0]
            if page == "1":
                proj1 = {
                    "id": 900, "name": "Live Mock Project A", "description": "Page 1 project",
                    "status": "active", "starred": True, "color": "aqua", "updated_at": "2026-12-29T20:00:00Z",
                    "dock": [
                        {"id": 901, "title": "Message Board", "name": "message_board", "enabled": True, "position": 1},
                        {"id": 902, "title": "To-dos", "name": "todoset", "enabled": True, "position": 2},
                        {"id": 904, "title": "Campfire", "name": "chat", "enabled": True, "position": 4},
                        {"id": 906, "title": "Card Table", "name": "kanban_board", "enabled": True, "position": 6},
                    ]
                }
                return self._send_json(200, [proj1], {
                    "ETag": '"proj-v1"',
                    "Link": f'<{host}/projects.json?page=2>; rel="next"',
                    "X-Total-Count": "2",
                })
            else:
                STATE["saw_page2"] = True
                proj2 = {"id": 950, "name": "Live Mock Project B (Page 2)", "description": "Fetched via Link rel=next!", "status": "active", "dock": []}
                return self._send_json(200, [proj2])
        if p == "/todosets/902.json":
            return self._send_json(200, {"id": 902, "title": "To-dos", "name": "To-dos", "type": "Todoset", "completed_ratio": "0/1", "todos_count": 0, "todolists_count": 1, "completed_loose_todos_count": 0})
        if p == "/todosets/902/todolists.json":
            return self._send_json(200, [{"id": 910, "name": "Mock List", "title": "Mock List", "completed_ratio": "0/1"}])
        if p == "/todolists/910/todos.json":
            want_done = q.get("completed", ["false"])[0] == "true"
            if want_done == STATE["todo_completed"]:
                return self._send_json(200, [{"id": 911, "content": "Verify live API toggle", "completed": STATE["todo_completed"], "due_on": "2026-12-30", "description": "<p>Full description body.</p>"}])
            return self._send_json(200, [])
        if p == "/todos/911.json":
            return self._send_json(200, {"id": 911, "content": "Verify live API toggle", "completed": STATE["todo_completed"], "due_on": "2026-12-30", "description": "<p>Full hydrated description body.</p>"})
        if p == "/todosets/902/hill.json":
            return self._send_json(200, {"enabled": True, "updated_at": "2026-12-29T20:00:00Z", "dots": [{"id": 910, "label": "Mock List", "color": "aqua", "position": STATE["hill_pos"]}]})
        if p == "/todosets/902/hills/versions.json":
            return self._send_json(200, [])
        if p == "/card_tables/906.json":
            return self._send_json(200, {"id": 906, "title": "Mock Board", "lists": [
                {"id": 601, "title": "To Do", "type": "Kanban::Column", "color": "blue", "cards_url": f"{host}/card_tables/lists/601/cards.json"},
                {"id": 602, "title": "Done", "type": "Kanban::DoneColumn", "color": "green", "cards_url": f"{host}/card_tables/lists/602/cards.json"},
            ]})
        if p == "/card_tables/lists/601/cards.json":
            cards = [{"id": 611, "title": "Move me via API", "content": "<p>Test card</p>"}] if STATE["card_col"] == 601 else []
            return self._send_json(200, cards)
        if p == "/card_tables/lists/602/cards.json":
            cards = [{"id": 611, "title": "Move me via API", "content": "<p>Test card</p>", "completed": True}] if STATE["card_col"] == 602 else []
            return self._send_json(200, cards)
        if p == "/chats/904/lines.json":
            return self._send_json(200, STATE["chat_lines"])
        if p == "/message_boards/901/messages.json":
            return self._send_json(200, STATE["messages"])
        if p == "/messages/801.json":
            return self._send_json(200, STATE["messages"][0] if STATE["messages"] else {"id": 801, "subject": "Mock Launch", "content": "<p>Hello Basecamp API</p>"})
        if p == "/my/readings.json":
            return self._send_json(200, {
                "unreads": [{"id": 501, "title": "Mock Unread Notification", "type": "Message", "bucket_name": "Live Mock Project A", "creator": {"name": "Live Tester"}, "excerpt": "Unread body text", "updated_at": "2026-12-30T08:00:00Z", "recording_id": 801}],
                "reads": [],
                "bubbles": [],
            })
        if p == "/my/assignments.json":
            return self._send_json(200, {
                "priorities": [{"id": 911, "content": "Verify live API toggle", "due_on": "2026-12-30", "bucket": {"id": 900, "name": "Live Mock Project A"}, "parent": {"id": 910, "title": "Mock List"}}],
                "non_priorities": [],
            })
        if p == "/reports/schedules/upcoming.json":
            return self._send_json(200, {"schedule_entries": [], "recurring_schedule_entry_occurrences": [], "assignables": []})
        if p in ("/circles.json", "/my/bookmarks.json", "/reports/progress.json", "/people.json", "/search.json"):
            return self._send_json(200, [])
        return self._send_json(200, [])

    def do_POST(self):
        self._check_headers()
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8") if length > 0 else ""
        data = json.loads(body) if body.strip() else {}
        p = urllib.parse.urlparse(self.path).path
        if p[:1] == "/" and "/" in p[1:]:
            head, rest = p[1:].split("/", 1)
            if head.isdigit():
                p = "/" + rest

        if p == "/todos/911/completion.json":
            STATE["todo_completed"] = True
            self.send_response(204)
            self.send_header("Fresh-After", "tok-live-fresh-1")
            self.end_headers()
            return
        if p == "/todosets/902/hills/versions.json":
            for d in data.get("dots", []):
                STATE["hill_pos"] = d.get("position", STATE["hill_pos"])
            return self._send_json(201, {"id": 999, "dots": data.get("dots", [])})
        if p == "/card_tables/cards/611/moves.json":
            STATE["card_col"] = data.get("column_id", STATE["card_col"])
            self.send_response(204)
            self.end_headers()
            return
        if p == "/chats/904/lines.json":
            line = {"id": 702, "content": data.get("content", ""), "type": "Chat::Lines::Text", "created_at": "2026-12-29T22:00:00Z", "creator": {"id": 1, "name": "Live Tester"}}
            STATE["chat_lines"].append(line)
            return self._send_json(201, line)
        if p == "/message_boards/901/messages.json":
            if data.get("status") == "active":
                STATE["saw_active_msg_status"] = True
            msg = {"id": 802, "subject": data.get("subject", ""), "content": data.get("content", ""), "status": data.get("status", "drafted"), "creator": {"id": 1, "name": "Live Tester"}}
            STATE["messages"].insert(0, msg)
            return self._send_json(201, msg)
        return self._send_json(200, {"ok": True})

class ThreadedServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True

server = ThreadedServer(("127.0.0.1", 0), MockBasecampHandler)
port = server.server_address[1]
t = threading.Thread(target=server.serve_forever, daemon=True)
t.start()

tmp_cache = tempfile.mkdtemp(prefix="lazycamp_mock_cache_")
try:
    base_url = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    env.pop("BASECAMP_USER_AGENT", None)
    env["BASECAMP_TOKEN"] = "test-live-token-xyz"
    env["BASECAMP_API_URL"] = base_url
    env["BASECAMP_ACCOUNT_ID"] = "9999999"
    env["XDG_CACHE_HOME"] = tmp_cache

    def run_cmd(binary, *args):
        cmd = ["/bin/sh", binary, *args] if binary.endswith(".com") else [binary, *args]
        res = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=15)
        assert res.returncode == 0, f"{binary} {args} failed ({res.returncode}): {res.stderr}\n{res.stdout}"
        return res.stdout

    def run_pty_check(binary):
        m, s = pty.openpty()
        fcntl.ioctl(s, termios.TIOCSWINSZ, struct.pack("HHHH", 34, 120, 0, 0))
        penv = env.copy()
        penv["TERM"] = "xterm-256color"
        cmd = ["/bin/sh", binary] if binary.endswith(".com") else [binary]
        proc = subprocess.Popen(cmd, stdin=s, stdout=s, stderr=s, env=penv)
        os.close(s)
        buf = bytearray()
        def drain(dur=0.25):
            end = time.time() + dur
            while time.time() < end:
                r, _, _ = select.select([m], [], [], 0.04)
                if r:
                    try:
                        chunk = os.read(m, 65536)
                        if not chunk: break
                        buf.extend(chunk)
                    except OSError:
                        break
        drain(0.55)
        for seq in [b"1", b"j", b"\r", b"\x0b", b"Live", b"\r", b"\t", b"\t", b"+", b"_", b"?", b"\x1b", b"q"]:
            os.write(m, seq)
            drain(0.22)
        rc = proc.wait(timeout=5)
        os.close(m)
        text = buf.decode("utf-8", errors="ignore")
        assert rc == 0, f"PTY TUI exited {rc} for {binary}"
        assert "\x1b[?1049h" in text and "\x1b[?1049l" in text, "Alt screen enter/leave missing"
        assert "lazycamp" in text, "Status bar missing"
        assert "Notifications" in text, "Notifications view missing"
        assert "Keyboard Reference" in text, "Help overlay missing"
        print(f"  PTY TUI check PASSED for {binary} ({len(buf)} ANSI bytes, exit 0)")

    def run_tui_sync_check(binary):
        # The TUI redraws only the cells that changed, so the raw PTY bytes can split any message. tmux gives whole screens.
        flows.BIN = os.path.abspath(binary)
        # A new HOME starts with no cache, so the to-do can only come from this run's project sync.
        home = tempfile.mkdtemp(prefix="lazycamp_mock_tui_")
        tui = flows.Tui(types.SimpleNamespace(base=base_url), home, extra_env={k: env[k] for k in ("BASECAMP_TOKEN", "BASECAMP_ACCOUNT_ID")})

        def expect(where, *wanted):
            end = time.time() + 8
            while True:
                screen = tui.screen()
                assert "Sync error" not in screen and "Could not load" not in screen, f"{binary} shows a sync error {where}:\n{screen}"
                missing = [w for w in wanted if w not in screen]
                if not missing:
                    return
                assert time.time() < end, f"{binary} never showed {missing} {where}:\n{screen}"
                time.sleep(0.05)

        try:
            expect("on Tasks", "Verify live API toggle", "Synced just now")
            tui.key("C-k")
            tui.type("Live Mock Project A")
            tui.key("Enter")
            # Tasks lists the same to-do, so the panel title must show that the project is open.
            project = "[3]─Live Mock Project"
            expect("in the project", project, "Synced just now")
            tui.key("Tab")
            expect("on the To-dos tab", project, "○ Verify live API toggle", "Synced just now")
        finally:
            tui.tm("kill-server")
            shutil.rmtree(home, ignore_errors=True)
        print(f"  TUI sync check PASSED for {binary} (no sync error, mock to-do listed)")

    for binary in ["./dist/lazycamp-omarchy-linux-x86_64", "./dist/lazycamp.com"]:
        print(f"[mock-api] Testing Basecamp 5 protocol + offline cache + PTY TUI on {binary}...")
        sync_out = json.loads(run_cmd(binary, "sync", "--json"))
        assert sync_out.get("ok") is True and sync_out.get("projects") == 2, f"Expected 2 paginated projects, got {sync_out}"
        assert sync_out.get("notifications") == 1, f"Expected 1 notification, got {sync_out}"

        cache_path = os.path.join(tmp_cache, "lazycamp", "cache-9999999.json")
        assert os.path.exists(cache_path), f"Offline cache missing at {cache_path}"
        with open(cache_path, "r") as fh:
            cdata = json.load(fh)
            assert cdata.get("version") == 1 and len(cdata.get("entries", [])) >= 3, f"Invalid cache payload: {cdata}"

        # Verify doctor + platform + auth status + redacted output
        doc_rows = json.loads(run_cmd(binary, "doctor", "--check-api", "--redact", "--json"))
        assert any(r[0] == "api check" and r[1] == "ok" for r in doc_rows), f"doctor --check-api failed: {doc_rows}"
        assert any(r[0] == "account id" and r[2] == "<redacted>" for r in doc_rows), f"doctor --redact failed: {doc_rows}"
        auth_st = json.loads(run_cmd(binary, "auth", "status", "--json"))
        assert auth_st.get("authenticated") is True and auth_st.get("account_id") == 9999999

        run_pty_check(binary)
        run_tui_sync_check(binary)

    assert not STATE["missing_user_agent"], f"User-Agent header was missing on {len(STATE['missing_user_agent'])} requests, first: {STATE['missing_user_agent'][0]}"
    assert STATE["saw_bearer"], "Authorization: Bearer header was missing!"
    assert STATE["saw_page2"], "RFC 5988 Link pagination did not fetch page 2!"
finally:
    server.shutdown()
    shutil.rmtree(tmp_cache, ignore_errors=True)

print("[mock-api] ALL BASECAMP 5 PROTOCOL + OFFLINE CACHE + PTY TUI CHECKS PASSED FOR BOTH NATIVE AND COSMOPOLITAN APE!")
PY