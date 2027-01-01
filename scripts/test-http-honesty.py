#!/usr/bin/env python3
"""Check that bad networks never duplicate a write or shrink what lazycamp already holds.

Drives the real binary against a local keep-alive mock with isolated HOME and XDG directories.
It never contacts Basecamp.

Usage: scripts/test-http-honesty.py [binary] [check-name-filter]
"""
import http.server
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else f"{ROOT}/dist/lazycamp-omarchy-linux-x86_64")
ONLY = sys.argv[2] if len(sys.argv) > 2 else ""
CLIENT_TIMEOUT_S = 15
with open(f"{ROOT}/package.blood") as fh:
    VERSION = re.search(r'version: "([^"]+)"', fh.read()).group(1)
STOCK_AGENT = "lazycamp/{} (https://github.com/shawnyeager/lazycamp)"
COMMENTS = "/recordings/1000/comments.json"
# Valid JSON that no single-object endpoint sends.
WRONG_SHAPES = [b'{"error":"maintenance"}', b'{"errors":["maintenance"]}', b"[]", b"{}", b"null"]
# Valid JSON that is not a list, or not a list of records.
NOT_LISTS = [b'{"error":"maintenance"}', b'{"errors":["maintenance"]}', b'["maintenance"]', b"{}", b"null"]
# What a global sync loads: name in the error -> (path, cache scope, bodies that are not an answer).
SECTIONS = {
    "assignments": ("/my/assignments.json", "assignments", WRONG_SHAPES),
    "notifications": ("/my/readings.json", "notifications", WRONG_SHAPES),
    "profile": ("/my/profile.json", "me", WRONG_SHAPES),
    "schedule": ("/reports/schedules/upcoming.json", "schedule", WRONG_SHAPES),
    "projects": ("/projects.json", "projects", NOT_LISTS),
    "people": ("/people.json", "people", NOT_LISTS),
    "pings": ("/circles.json", "pings", NOT_LISTS),
    "activity": ("/reports/progress.json", "activity", NOT_LISTS),
    "bookmarks": ("/my/bookmarks.json", "bookmarks", NOT_LISTS),
}


def tool(i, name, title, position):
    return {"id": i, "name": name, "title": title, "enabled": True, "position": position}


def todo(i, title, parent):
    return {"id": i, "content": title, "type": "todo", "comments_count": 1, "parent": {"id": parent, "title": "Launch"},
            "bucket": {"id": 100, "name": "Harbor"}, "app_url": f"https://app.basecamp.com/1/buckets/100/todos/{i}"}


def card_table(i, column):
    return {"id": i, "title": f"Board {i}", "lists": [{"id": column, "title": "Triage", "type": "Kanban::Triage", "cards_count": 1}]}


def projects():
    dock = [tool(10, "todoset", "To-dos", 1), tool(11, "todoset", "Learning", 2),
            tool(60, "kanban_board", "Card Table", 3), tool(64, "kanban_board", "Ops Board", 4)]
    return [{"id": 100 + i, "name": f"Harbor {i:02d}", "status": "active", "dock": dock if i == 0 else []} for i in range(20)]


def routes():
    return {
        "/my/profile.json": {"id": 1, "name": "Ada Tester"},
        "/my/assignments.json": {"priorities": [], "non_priorities": [todo(1000, "Task 00", 20)]},
        "/my/readings.json": {"unreads": [], "reads": []},
        "/people.json": [{"id": 2, "name": "Bob Builder"}],
        "/circles.json": [{"id": 800, "title": "Bob Builder"}],
        "/reports/progress.json": [{"id": 850, "action": "completed", "target": "Launch checklist"}],
        "/my/bookmarks.json": [{"id": 70, "recording": {"id": 7000, "title": "Saved memo", "type": "Document"}}],
        "/reports/schedules/upcoming.json": {"schedule_entries": [{"id": 500, "summary": "Standup", "starts_at": "2027-01-04T15:00:00Z"}],
                                             "recurring_schedule_entry_occurrences": [], "assignables": []},
        "/projects.json": projects(),
        "/todos/1000.json": {**todo(1000, "Task 00", 20), "description": "<p>Body of task zero</p>"},
        "/todosets/10.json": {"id": 10}, "/todosets/11.json": {"id": 11},
        "/todosets/10/hill.json": {"enabled": True, "dots": [{"id": 20, "label": "Launch", "position": 40}]},
        "/todosets/10/todolists.json": [{"id": 20, "title": "Launch", "completed_ratio": "0/1"}],
        "/todosets/11/todolists.json": [{"id": 22, "title": "Reading", "completed_ratio": "0/1"}],
        "/todolists/20/todos.json": [todo(3002, "Direct todo", 20)],
        "/todolists/22/todos.json": [todo(3005, "Second tool todo", 22)],
        "/card_tables/60.json": card_table(60, 61), "/card_tables/64.json": card_table(64, 65),
        "/card_tables/lists/61/cards.json": [{"id": 600, "title": "Main card"}],
        "/card_tables/lists/65/cards.json": [{"id": 650, "title": "Ops card"}],
    }


class Mock:
    def __init__(self):
        self.routes = routes()
        self.raw = {}  # path -> (body bytes, declared Content-Length)
        self.refused = {}  # path -> (status, body bytes)
        self.lost_pages = set()  # paths whose first page links to a second page that answers 404
        self.posts, self.statuses, self.agents = [], [], []
        self.on_post = "ok"
        mock = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            served = 0

            def log_message(self, *a):
                pass

            def handle(self):
                try:
                    super().handle()
                except ConnectionError:
                    pass

            def reply(self, status, body, declared=None, headers=()):
                self.served += 1
                declared = len(body) if declared is None else declared
                self.send_response(status)
                for k, v in headers:
                    self.send_header(k, v)
                if status != 304:
                    self.send_header("Content-Length", str(declared))
                self.end_headers()
                self.wfile.write(body)
                self.close_connection = declared != len(body)

            def do_GET(self):
                # Local port scanners also reach this server, so ignore requests without our Bearer token.
                if not (self.headers.get("Authorization") or "").startswith("Bearer "):
                    return self.reply(404, b"")
                path, _, query = re.sub(r"^/1(?=/)", "", self.path).partition("?")
                mock.agents.append(self.headers.get("User-Agent"))
                if path in mock.raw:
                    mock.statuses.append((path, 200))
                    return self.reply(200, *mock.raw[path])
                if path in mock.refused:
                    mock.statuses.append((path, mock.refused[path][0]))
                    return self.reply(*mock.refused[path])
                payload, headers = mock.routes.get(path, []), []
                if path == "/projects.json":
                    page = 2 if query == "page=2" else 1
                    payload = payload[15:] if page == 2 else payload[:15]
                    etag = f'"projects-{page}"'
                    if self.headers.get("If-None-Match") == etag:
                        mock.statuses.append((self.path, 304))
                        return self.reply(304, b"")
                    headers.append(("ETag", etag))
                    if page == 1:
                        headers.append(("Link", f'<{mock.base}/1/projects.json?page=2>; rel="next"'))
                if path in mock.lost_pages:
                    if query == "page=2":
                        mock.statuses.append((self.path, 404))
                        return self.reply(404, b"")
                    headers.append(("Link", f'<{mock.base}{self.path}?page=2>; rel="next"'))
                mock.statuses.append((self.path, 200))
                self.reply(200, json.dumps(payload).encode(), headers=headers)

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                mock.posts.append((time.monotonic(), self.path, self.served > 0))
                if mock.on_post == "close":
                    self.close_connection = True
                    return
                if mock.on_post == "stall":
                    time.sleep(CLIENT_TIMEOUT_S + 2)
                    self.close_connection = True
                    return
                reply = json.dumps({"id": 9999, "content": json.loads(body)["content"]}).encode()
                if mock.on_post == "cut":
                    return self.reply(201, reply[:20], len(reply))
                self.reply(201, reply)

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.srv.daemon_threads = True
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()


class App:
    def __init__(self, mock):
        self.mock = mock
        self.home = tempfile.mkdtemp(prefix="lchonest_")
        self.sock = f"lchonest{os.getpid()}"
        self.env = {"HOME": self.home, "XDG_CACHE_HOME": f"{self.home}/cache", "XDG_CONFIG_HOME": f"{self.home}/config",
                    "BASECAMP_TOKEN": "fake", "BASECAMP_ACCOUNT_ID": "1", "BASECAMP_API_URL": mock.base,
                    "LAZYCAMP_AUTH_URL": f"{mock.base}/authorization.json", "LAZYCAMP_POLL_SECONDS": "0",
                    "TERM": "tmux-256color", "PATH": "/usr/bin:/bin"}
        self.cmd = ["/bin/sh", BIN] if BIN.endswith(".com") else [BIN]

    def close(self):
        self.tmux("kill-server")
        shutil.rmtree(self.home, ignore_errors=True)

    def run(self, *args):
        return subprocess.run([*self.cmd, *args], env=self.env, capture_output=True, text=True, timeout=60)

    def sync(self):
        return self.run("sync", "--json")

    def cached(self, scope):
        try:
            with open(f"{self.home}/cache/lazycamp/cache-1.json") as fh:
                return next((json.loads(e["payload"]) for e in json.load(fh)["entries"] if e["scope"] == scope), None)
        except FileNotFoundError:
            return None

    def tmux(self, *args):
        return subprocess.run(["tmux", "-L", self.sock, *args], capture_output=True, text=True).stdout

    def launch(self, **extra):
        env = [f"{k}={v}" for k, v in {**self.env, **extra}.items()]
        self.tmux("-f", "/dev/null", "new-session", "-d", "-s", "s", "-x", "132", "-y", "36", shlex.join(["env", "-i", *env, *self.cmd]))

    def open(self):
        self.launch()
        self.see("Task 00")
        self.settle()

    def key(self, *keys):
        for k in keys:
            self.tmux("send-keys", "-t", "s", k)
            time.sleep(0.1)

    def screen(self):
        return self.tmux("capture-pane", "-p", "-t", "s")

    def see(self, text, timeout=6):
        wait(lambda: text in self.screen(), f"{text!r} on screen", timeout)

    def settle(self):
        """Wait until the mock has been quiet for half a second."""
        seen, since = -1, time.monotonic()
        while time.monotonic() - since < 0.5:
            if len(self.mock.statuses) != seen:
                seen, since = len(self.mock.statuses), time.monotonic()
            time.sleep(0.05)

    def refresh(self):
        self.key("R")
        time.sleep(0.2)
        self.settle()

    def comment(self):
        self.key("c")
        self.tmux("send-keys", "-t", "s", "-l", "ship it")
        time.sleep(0.2)
        self.key("Enter")
        wait(lambda: self.mock.posts, "the comment POST", 4)

    def open_project(self, shows="Direct todo"):
        self.key("C-k")
        self.tmux("send-keys", "-t", "s", "-l", "Harbor 00")
        time.sleep(0.2)
        self.key("Enter")
        self.see(shows)
        self.settle()


def wait(ready, what, timeout):
    end = time.monotonic() + timeout
    while not ready():
        assert time.monotonic() < end, f"timed out waiting for {what}"
        time.sleep(0.05)


def assert_one_comment(app):
    posts = app.mock.posts
    gaps = [f"{t - posts[0][0]:.1f}s" for t, _, _ in posts[1:]]
    assert len(posts) == 1, f"one comment arrived {len(posts)} times, resent after {', '.join(gaps)}"
    assert posts[0][1] == f"/1{COMMENTS}", posts


def comment_is_sent_once_when_the_server_hangs_up(app):
    app.open()
    app.mock.on_post = "close"
    app.comment()
    app.see("Comment failed")
    assert_one_comment(app)


def comment_is_sent_once_when_the_reply_times_out(app):
    app.open()
    app.mock.on_post = "stall"
    app.comment()
    time.sleep(CLIENT_TIMEOUT_S + 3)
    assert_one_comment(app)


def comment_with_a_cut_reply_counts_as_posted(app):
    app.open()
    app.mock.on_post = "cut"
    app.comment()
    app.see("Comment posted")
    assert_one_comment(app)


def short_body_fails_the_sync(app):
    assert app.sync().returncode == 0
    whole = json.dumps(projects()[:3]).encode()
    app.mock.raw["/projects.json"] = (whole, len(whole) + 400)
    res = app.sync()
    assert res.returncode != 0, f"a body 400 bytes short of its Content-Length was accepted: {res.stdout.strip()}"
    assert len(app.cached("projects")) == 20, f"cache now holds {len(app.cached('projects'))} of 20 projects"


def malformed_list_fails_the_sync(app):
    for body in [json.dumps(projects()).encode()[:300], b"<html>maintenance</html>", b"", *NOT_LISTS]:
        app.mock.raw["/projects.json"] = (body, len(body))
        res = app.sync()
        assert res.returncode != 0, f"{body[:30]!r} was read as an empty list: {res.stdout.strip()}"
    for empty in [b"[]", b'{"projects":[]}']:
        app.mock.raw["/projects.json"] = (empty, len(empty))
        res = app.sync()
        assert res.returncode == 0, f"a real empty list {empty!r} failed: {res.stderr.strip()}"


def refresh_keeps_every_page_after_a_304(app):
    app.open()
    wait(lambda: len(app.cached("projects") or []) == 20, "20 cached projects", 4)
    for _ in range(2):
        app.refresh()
        assert len(app.cached("projects")) == 20, f"20 projects became {len(app.cached('projects'))} after R"
    assert ("/1/projects.json", 304) in app.mock.statuses, "the mock never answered 304"


def bad_tool_body_keeps_that_tools_cache(app):
    def held():
        pc = app.cached("proj:100")
        todos = {s["tool_id"]: [t["content"] for t in s["todos"]] for s in pc["todo_sets"]}
        cards = {c["tool_id"]: [k["title"] for col in c["table"]["columns"] for k in col["cards"]] for c in pc["card_tables"]}
        return todos, [t["content"] for t in pc["todos"]], cards

    app.open()
    app.open_project()
    want = ({10: ["Direct todo"], 11: ["Second tool todo"]}, ["Direct todo"], {60: ["Main card"], 64: ["Ops card"]})
    assert held() == want, held()

    cut = json.dumps(app.mock.routes["/todolists/20/todos.json"]).encode()[:60]
    app.mock.raw["/todolists/20/todos.json"] = (cut, len(cut))
    app.mock.raw["/card_tables/64.json"] = (b"{", 1)
    app.mock.routes["/todolists/22/todos.json"] = [todo(3009, "Fresh second todo", 22)]
    app.refresh()
    want[0][11] = ["Fresh second todo"]
    assert held() == want, f"after a bad body the cache holds {held()}"

    app.mock.raw.clear()
    app.mock.routes["/todolists/20/todos.json"] = []
    app.refresh()
    want[0][10] = []
    assert held() == (want[0], [], want[2]), f"a real empty list was not stored: {held()}"


def lost_later_page_fails_the_project(app):
    path = "/todolists/20/todos.json"

    def held():
        return [t["content"] for s in app.cached("proj:100")["todo_sets"] if s["tool_id"] == 10 for t in s["todos"]]

    app.mock.lost_pages = {path}
    app.open()
    app.open_project(shows="Sync error")
    assert (f"/1{path}?page=2", 404) in app.mock.statuses, "page 2 was never asked for"
    screen = app.screen()
    assert "Could not load to-dos (HTTP 404)" in screen, f"no error names the to-dos:\n{screen}"
    assert "Synced just now" not in screen, "page 1 of a longer list was reported as a good sync"

    app.mock.lost_pages = set()
    app.mock.routes[path] = [todo(3002, "Direct todo", 20), todo(3003, "Page two todo", 20)]
    app.refresh()
    app.see("Synced just now")
    assert held() == ["Direct todo", "Page two todo"], held()

    app.mock.routes[path] = [todo(3002, "Direct todo", 20)]
    app.mock.lost_pages = {path}
    app.refresh()
    app.see("Sync error")
    assert held() == ["Direct todo", "Page two todo"], f"a lost page 2 cut the cache to {held()}"

    app.mock.lost_pages = set()
    app.mock.refused = {path: (404, b"")}
    app.refresh()
    app.see("Synced just now")
    assert held() == [], f"a to-do list that is gone still holds {held()}"


def held_scopes(app):
    return {scope: app.cached(scope) for _, scope, _ in SECTIONS.values()}


def fill_cache(app):
    app.mock.routes["/my/readings.json"]["reads"] = [{"id": 1, "title": "Old note"}]
    res = app.sync()
    assert res.returncode == 0, f"a good sync failed: {res.stderr.strip()}"
    held = held_scopes(app)
    assert all(held.values()), f"the first sync left a scope empty: {held}"
    return held


def assert_sync_fails(app, name, want, what):
    res = app.sync()
    assert res.returncode != 0, f"{what} was read as a good answer: {res.stdout.strip()}"
    assert f"{name} (" in res.stderr, f"the error does not name {name}: {res.stderr.strip()}"
    assert held_scopes(app) == want, f"{what} changed the cache to {held_scopes(app)}"


def empty_account(mock):
    mock.routes.update({path: [] for path, _, _ in SECTIONS.values() if path != "/my/profile.json"})
    mock.routes["/my/assignments.json"] = {"priorities": [], "non_priorities": []}
    mock.routes["/my/readings.json"] = {"unreads": [], "reads": []}
    mock.routes["/reports/schedules/upcoming.json"] = {"schedule_entries": [], "recurring_schedule_entry_occurrences": [], "assignables": []}


def wrong_shape_fails_the_sync(app):
    want = fill_cache(app)
    for name, (path, _, bodies) in SECTIONS.items():
        for body in bodies:
            app.mock.raw = {path: (body, len(body))}
            assert_sync_fails(app, name, want, f"{body!r} from {path}")


def refused_section_fails_the_sync(app):
    want = fill_cache(app)
    for name, (path, _, _) in SECTIONS.items():
        for status in (403, 404):
            app.mock.refused = {path: (status, b'{"error":"Forbidden"}')}
            assert_sync_fails(app, name, want, f"HTTP {status} from {path}")


def pings_turned_off_pass_the_sync(app):
    fill_cache(app)
    app.mock.refused = {"/circles.json": (403, b'{"error":"Pings have been disabled"}')}
    res = app.sync()
    assert res.returncode == 0, f"a company with Pings off cannot sync: {res.stderr.strip()}"
    assert app.cached("pings") == [], f"the cache still holds pings: {app.cached('pings')}"


def failed_section_shows_in_the_tui(app):
    app.open()
    app.see("Synced just now")
    for name in ("schedule", "people", "pings", "activity", "bookmarks"):
        path = SECTIONS[name][0]
        app.mock.raw = {path: (WRONG_SHAPES[0], len(WRONG_SHAPES[0]))}
        app.refresh()
        app.see("Sync error")
        app.see(f"Could not load {name}")
        app.mock.raw = {}
        app.refresh()
        app.see("Synced just now")


def real_empty_answers_clear_the_cache(app):
    fill_cache(app)
    empty_account(app.mock)
    res = app.sync()
    assert res.returncode == 0, f"real empty answers failed: {res.stderr.strip()}"
    assert json.loads(res.stdout) == {"ok": True, "projects": 0, "assignments": 0, "notifications": 0, "schedule": 0}, res.stdout
    left = [scope for scope, held in held_scopes(app).items() if held and scope != "me"]
    assert not left, f"the cache still holds {left}"

    app.launch(BASECAMP_API_URL="http://127.0.0.1:9")
    app.see("Sync error")
    assert "Task 00" not in app.screen(), "the finished task came back when the API was down"


def wrong_shape_is_not_a_list_of_accounts(app):
    app.mock.routes["/authorization.json"] = {"identity": {"id": 1}, "accounts": []}
    assert app.run("auth", "accounts", "--json").returncode == 0, "a real empty account list failed"
    for body in WRONG_SHAPES:
        app.mock.raw = {"/authorization.json": (body, len(body))}
        res = app.run("auth", "accounts", "--json")
        assert res.returncode != 0, f"{body!r} was read as an empty account list: {res.stdout.strip()}"


def auth_accounts_asks_the_api_url(app):
    def listed(what, *args):
        app.mock.statuses.clear()
        res = app.run("auth", "accounts", *args)
        assert res.returncode == 0 and "Harbor" in res.stdout, f"{what} exited {res.returncode}: {(res.stdout + res.stderr).strip()}"
        assert ("/authorization.json", 200) in app.mock.statuses, f"{what} asked {app.mock.statuses}"

    app.mock.routes["/authorization.json"] = {"identity": {"id": 1}, "accounts": [{"product": "bc3", "id": 1, "name": "Harbor"}]}
    del app.env["LAZYCAMP_AUTH_URL"]
    listed("BASECAMP_API_URL")
    app.env["BASECAMP_API_URL"] = f"{app.mock.base}/1"
    listed("BASECAMP_API_URL with an account path")
    del app.env["BASECAMP_ACCOUNT_ID"]
    listed("BASECAMP_API_URL with no account chosen")
    assert not os.path.exists(f"{app.home}/config/lazycamp/config.json"), "a one-off API URL was saved to config.json"
    del app.env["BASECAMP_API_URL"]
    listed("--api-url with no account chosen", "--api-url", app.mock.base)
    app.env["BASECAMP_ACCOUNT_ID"] = "1"
    listed("--api-url", "--api-url", app.mock.base)

    app.mock.refused = {"/authorization.json": (401, b"")}
    res = app.run("auth", "accounts", "--api-url", app.mock.base)
    assert res.returncode != 0 and "HTTP 401" in res.stderr, f"a refusal did not end the lookup: {res.stderr.strip()}"


def auth_account_clears_a_stale_name(app):
    """Switching to an id the lookup cannot name must not keep the previous account name."""
    path = f"{app.home}/config/lazycamp/config.json"
    app.mock.routes["/authorization.json"] = {"identity": {"id": 1}, "accounts": [{"product": "bc3", "id": 5, "name": "Harbor"}]}
    for name in ("LAZYCAMP_AUTH_URL", "BASECAMP_API_URL", "BASECAMP_ACCOUNT_ID"):
        del app.env[name]
    os.makedirs(os.path.dirname(path), exist_ok=True)

    def saved():
        with open(path) as fh:
            return json.load(fh)

    def switch(account_id):
        with open(path, "w") as fh:
            json.dump({"account_id": 5, "account_name": "Harbor"}, fh)
        return app.run("auth", "account", str(account_id), "--api-url", app.mock.base)

    res = switch(5)
    config = saved()
    assert res.returncode == 0 and "Harbor" in res.stdout, f"a listed account lost its name: {(res.stdout + res.stderr).strip()}"
    assert config.get("account_id") == 5 and config.get("account_name") == "Harbor", f"a listed account saved {config}"
    assert config.get("api_base_url", "") != app.mock.base, f"a one-off API URL was saved: {config}"

    res = switch(7)
    config = saved()
    assert res.returncode == 0, f"auth account 7 exited {res.returncode}: {(res.stdout + res.stderr).strip()}"
    assert "Harbor" not in res.stdout, f"auth account 7 kept the previous name: {res.stdout.strip()!r}"
    assert config.get("account_id") == 7, f"auth account 7 saved {config}"
    assert not config.get("account_name"), f"auth account 7 saved a name it did not look up: {config}"
    assert config.get("api_base_url", "") != app.mock.base, f"a one-off API URL was saved: {config}"

    app.mock.refused = {"/authorization.json": (500, b"")}
    res = switch(7)
    config = saved()
    assert "Harbor" not in res.stdout, f"a failed lookup kept the previous name: {res.stdout.strip()!r}"
    assert config.get("account_id") == 7 and not config.get("account_name"), f"a failed lookup saved {config}"


def auth_token_clears_a_stale_name(app):
    """Saving a token with an explicit account id must not keep a name that was not looked up."""
    path = f"{app.home}/config/lazycamp/config.json"
    app.mock.routes["/authorization.json"] = {"identity": {"id": 1}, "accounts": [{"product": "bc3", "id": 5, "name": "Harbor"}]}
    for name in ("LAZYCAMP_AUTH_URL", "BASECAMP_API_URL", "BASECAMP_ACCOUNT_ID"):
        del app.env[name]
    os.makedirs(os.path.dirname(path), exist_ok=True)

    def saved():
        with open(path) as fh:
            return json.load(fh)

    def save_token(*args, previous):
        with open(path, "w") as fh:
            json.dump(previous, fh)
        return app.run("auth", "token", "tok", *args, "--api-url", app.mock.base)

    res = save_token(previous={"account_id": 2, "account_name": "Old"})
    config = saved()
    assert res.returncode == 0 and "Saved credentials (account 5)." in res.stdout, f"a listed lookup failed: {(res.stdout + res.stderr).strip()}"
    assert config.get("account_id") == 5 and config.get("account_name") == "Harbor", f"a listed lookup saved {config}"
    assert config.get("api_base_url", "") != app.mock.base, f"a one-off API URL was saved: {config}"

    res = save_token("7", previous={"account_id": 5, "account_name": "Harbor"})
    config = saved()
    assert res.returncode == 0, f"auth token tok 7 exited {res.returncode}: {(res.stdout + res.stderr).strip()}"
    assert "Saved credentials (account 7)." in res.stdout, f"auth token tok 7 did not save: {res.stdout.strip()!r}"
    assert config.get("account_id") == 7, f"auth token tok 7 saved {config}"
    assert not config.get("account_name"), f"auth token tok 7 saved a name it did not look up: {config}"
    assert config.get("api_base_url", "") != app.mock.base, f"a one-off API URL was saved: {config}"


def one_off_api_url_is_never_saved(app):
    """`auth account` and `auth token` save the account they chose and nothing else."""
    path = f"{app.home}/config/lazycamp/config.json"
    saved_api = Mock()
    app.mock.routes["/authorization.json"] = {"identity": {"id": 1}, "accounts": [{"product": "bc3", "id": 1, "name": "Harbor"}]}
    for name in ("LAZYCAMP_AUTH_URL", "BASECAMP_API_URL", "BASECAMP_ACCOUNT_ID"):
        del app.env[name]
    app.env["LAZYCAMP_THEME"] = "light"
    os.makedirs(os.path.dirname(path))
    first_run = {"api_base_url": "", "theme": "auto"}
    for saved in (None, {"account_id": 2, "account_name": "Old", "api_base_url": saved_api.base, "theme": "dark"}):
        for command in (("account", "1"), ("token", "fake"), ("token", "fake", "1")):
            for args, env in ((("--api-url", app.mock.base), {}), ((), {"BASECAMP_API_URL": app.mock.base})):
                what = f"auth {' '.join(command)} with {args or env} over {saved}"
                if saved:
                    with open(path, "w") as fh:
                        json.dump(saved, fh)
                elif os.path.exists(path):
                    os.remove(path)
                app.env.update(env)
                res = app.run("auth", *command, *args)
                app.env.pop("BASECAMP_API_URL", None)
                assert res.returncode == 0, f"{what} exited {res.returncode}: {(res.stdout + res.stderr).strip()}"
                with open(path) as fh:
                    config = json.load(fh)
                want = {**(saved or first_run), "account_id": 1}
                if command != ("token", "fake", "1"):  # only this form skips the account lookup
                    want["account_name"] = "Harbor"
                else:
                    want["account_name"] = ""
                assert {k: config[k] for k in want} == want, f"{what} saved {config}"

    app.mock.statuses.clear()
    res = app.sync()
    assert res.returncode == 0, f"a plain sync after the one-off failed: {res.stderr.strip()}"
    assert ("/1/projects.json", 200) in saved_api.statuses, f"a plain sync asked the saved API for {saved_api.statuses}"
    assert not app.mock.statuses, f"a plain sync asked the one-off API for {app.mock.statuses}"


def saved_token_is_checked_at_the_api_url(app):
    """A saved token next to a `basecamp` login is checked before use. That check must not go to another API."""
    app.mock.routes["/authorization.json"] = {"identity": {"id": 1}, "accounts": [{"product": "bc3", "id": 1, "name": "Harbor"}]}
    for name in ("LAZYCAMP_AUTH_URL", "BASECAMP_API_URL", "BASECAMP_TOKEN"):
        del app.env[name]
    for path, text in {"config/lazycamp/credentials.json": '{"access_token":"saved"}', ".local/bin/basecamp": "#!/bin/sh\necho cli\n"}.items():
        os.makedirs(os.path.dirname(f"{app.home}/{path}"), exist_ok=True)
        with open(f"{app.home}/{path}", "w") as fh:
            fh.write(text)
    os.chmod(f"{app.home}/.local/bin/basecamp", 0o755)
    res = app.run("auth", "accounts", "--api-url", app.mock.base)
    assert res.returncode == 0 and "Harbor" in res.stdout, res.stderr.strip()
    assert ("/1/my/profile.json", 200) in app.mock.statuses, f"the saved token was checked elsewhere; the mock saw {app.mock.statuses}"


def requests_name_this_version(app):
    def sent():
        app.mock.agents.clear()
        for args in (("sync",), ("auth", "accounts")):
            res = app.run(*args)
            assert res.returncode == 0, res.stderr.strip()
        return set(app.mock.agents)

    def save_agent(agent):
        os.makedirs(f"{app.home}/config/lazycamp", exist_ok=True)
        with open(f"{app.home}/config/lazycamp/config.json", "w") as fh:
            json.dump({"user_agent": agent}, fh)

    app.mock.routes["/authorization.json"] = {"identity": {"id": 1}, "accounts": []}
    stock = {STOCK_AGENT.format(VERSION)}
    assert sent() == stock, f"requests say {set(app.mock.agents)}"
    save_agent(STOCK_AGENT.format("0.1"))
    assert sent() == stock, f"an older release's saved default still goes out: {set(app.mock.agents)}"
    save_agent("Harbor bot (ada@example.com)")
    assert sent() == {"Harbor bot (ada@example.com)"}, f"a chosen User-Agent was replaced by {set(app.mock.agents)}"
    app.env["BASECAMP_USER_AGENT"] = "Override (ada@example.com)"
    assert sent() == {"Override (ada@example.com)"}, f"BASECAMP_USER_AGENT lost to {set(app.mock.agents)}"


def wrong_shape_keeps_each_tools_cache(app):
    def held():
        pc = app.cached("proj:100")
        return {"/card_tables/60.json": [k["title"] for c in pc["card_tables"] if c["tool_id"] == 60 for col in c["table"]["columns"] for k in col["cards"]],
                "/todosets/10.json": [t["content"] for s in pc["todo_sets"] if s["tool_id"] == 10 for t in s["todos"]],
                "/todosets/10/hill.json": [d["label"] for d in pc["hill_chart"]["dots"]]}

    app.mock.routes["/todosets/10.json"]["todos_count"] = 1
    app.mock.routes["/buckets/100/todosets/10/todos.json"] = [todo(3001, "Loose todo", 10)]
    app.open()
    app.open_project()
    app.key("]", "]", "]")
    app.see("Main card")
    want = {"/card_tables/60.json": ["Main card"], "/todosets/10.json": ["Loose todo", "Direct todo"], "/todosets/10/hill.json": ["Launch"]}
    assert held() == want, held()
    for path in want:
        for body in WRONG_SHAPES:
            app.mock.raw = {path: (body, len(body))}
            app.refresh()
            assert held() == want, f"{body!r} from {path} changed the cache to {held()}"
            screen = app.screen()
            assert "Main card" in screen, f"{body!r} from {path} took the card off the screen"
            assert "Synced just now" not in screen, f"{body!r} from {path} was reported as a good sync"
        app.mock.raw = {}
        app.refresh()
        app.see("Synced just now")

    app.mock.routes["/card_tables/60.json"] = {"id": 60, "title": "Board 60", "lists": []}
    app.refresh()
    app.see("Synced just now")
    assert held() == {**want, "/card_tables/60.json": []}, f"a real empty card table was not stored: {held()}"
    assert "Main card" not in app.screen(), "a real empty card table left the old card on screen"


def wrong_shape_keeps_the_open_description(app):
    app.open()
    app.see("Body of task zero")
    for body in WRONG_SHAPES:
        app.mock.raw = {"/todos/1000.json": (body, len(body))}
        app.refresh()
        assert "Body of task zero" in app.screen(), f"{body!r} wiped the description"


CHECKS = [
    comment_is_sent_once_when_the_server_hangs_up, comment_is_sent_once_when_the_reply_times_out,
    comment_with_a_cut_reply_counts_as_posted, short_body_fails_the_sync, malformed_list_fails_the_sync,
    refresh_keeps_every_page_after_a_304, bad_tool_body_keeps_that_tools_cache, lost_later_page_fails_the_project,
    wrong_shape_fails_the_sync, refused_section_fails_the_sync, pings_turned_off_pass_the_sync,
    failed_section_shows_in_the_tui, real_empty_answers_clear_the_cache, wrong_shape_is_not_a_list_of_accounts,
    auth_accounts_asks_the_api_url, auth_account_clears_a_stale_name, auth_token_clears_a_stale_name, one_off_api_url_is_never_saved, saved_token_is_checked_at_the_api_url,
    requests_name_this_version, wrong_shape_keeps_each_tools_cache, wrong_shape_keeps_the_open_description,
]


def main():
    if not shutil.which("tmux"):
        print("tmux is required")
        return 1
    chosen = [c for c in CHECKS if ONLY in c.__name__]
    failed = 0
    for check in chosen:
        app = App(Mock())
        try:
            check(app)
            print(f"PASS {check.__name__}", flush=True)
        except AssertionError as e:
            failed += 1
            print(f"FAIL {check.__name__}: {e}", flush=True)
        finally:
            app.close()
    print(f"{failed} of {len(chosen)} failed")
    return 1 if failed or not chosen else 0


if __name__ == "__main__":
    sys.exit(main())
