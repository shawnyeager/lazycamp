#!/usr/bin/env python3
"""Check that lazycamp recovers from a stale saved token and stays offline when a command needs no login.

Drives the real binary against a local mock, with an isolated HOME and a fake `basecamp` CLI.
It never contacts Basecamp. Run it under `unshare -rn` with loopback up to enforce that.

Usage: scripts/test-auth-recovery.py [binary] [check-name-filter]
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
CLOSED = "http://127.0.0.1:9"
SAVED, CLI = "saved-tok", "cli-tok"
TASK = {"id": 1000, "content": "Task 00", "type": "todo", "bucket": {"id": 100, "name": "Harbor"}, "parent": {"id": 20, "title": "Launch"}}
ROUTES = {
    "/authorization.json": {"identity": {"id": 1}, "accounts": [{"id": 1, "name": "Harbor", "product": "bc3"}, {"id": 42, "name": "Other", "product": "bc3"}]},
    "/my/profile.json": {"id": 1, "name": "Ada Tester"},
    "/projects.json": [{"id": 100, "name": "Harbor", "status": "active"}],
    "/my/assignments.json": {"priorities": [], "non_priorities": [TASK]},
    "/my/readings.json": {"unreads": [], "reads": []},
    "/reports/schedules/upcoming.json": {"schedule_entries": [], "recurring_schedule_entry_occurrences": [], "assignables": []},
    "/todos/1000.json": TASK,
}


class Mock:
    def __init__(self):
        self.hits = []  # (method, path, token)
        self.raw = {}  # path -> (status, body bytes)
        self.rejects = lambda path, token: False
        self.delay = 0
        mock = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def handle(self):
                try:
                    super().handle()
                except ConnectionError:
                    pass

            def answer(self, good_status):
                auth = self.headers.get("Authorization") or ""
                if not auth.startswith("Bearer "):
                    self.send_response(404)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                sent = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                path = re.sub(r"^/\d+(?=/)", "", self.path.partition("?")[0])
                token = auth.removeprefix("Bearer ")
                mock.hits.append((self.command, self.path, token))
                time.sleep(mock.delay)
                status, body = good_status, json.dumps({"id": 9999, **sent} if sent else ROUTES.get(path, [])).encode()
                if mock.rejects(path, token):
                    status, body = 401, b'{"error":"expired"}'
                elif path in mock.raw:
                    status, body = mock.raw[path]
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self.answer(200)

            def do_POST(self):
                self.answer(201)

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.srv.daemon_threads = True
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tokens(self, method="GET"):
        return [t for m, _, t in self.hits if m == method]


class App:
    def __init__(self, mock):
        self.mock = mock
        self.home = tempfile.mkdtemp(prefix="lcauth_")
        self.sock = f"lcauth{os.getpid()}"
        self.config, self.creds = f"{self.home}/config/lazycamp/config.json", f"{self.home}/config/lazycamp/credentials.json"
        self.cli_log = f"{self.home}/cli.log"
        os.makedirs(os.path.dirname(self.config))
        os.mkdir(f"{self.home}/bin")
        self.write(self.creds, json.dumps({"access_token": SAVED}))
        self.write(f"{self.home}/bin/basecamp", f"#!/bin/sh\necho \"$@\" >> {self.cli_log}\necho {CLI}\n")
        os.chmod(f"{self.home}/bin/basecamp", 0o755)
        self.env = {"HOME": self.home, "XDG_CACHE_HOME": f"{self.home}/cache", "XDG_CONFIG_HOME": f"{self.home}/config",
                    "LAZYCAMP_AUTH_URL": f"{mock.base}/authorization.json", "LAZYCAMP_POLL_SECONDS": "0",
                    "TERM": "tmux-256color", "PATH": f"{self.home}/bin:/usr/bin:/bin"}
        self.cmd = ["/bin/sh", BIN] if BIN.endswith(".com") else [BIN]

    def write(self, path, text):
        with open(path, "w") as fh:
            fh.write(text)

    def saved_config(self):
        with open(self.config) as fh:
            return json.load(fh)

    def use_mock_account(self):
        self.env |= {"BASECAMP_API_URL": self.mock.base, "BASECAMP_ACCOUNT_ID": "1"}

    def run(self, *args, **env):
        self.mock.hits.clear()
        return subprocess.run([*self.cmd, *args], env=self.env | env, capture_output=True, text=True, timeout=30)

    def source(self, *flags, **env):
        res = self.run(*flags, "auth", "status", "--json", **env)
        assert res.returncode == 0, res.stderr
        return json.loads(res.stdout)["source"]

    def cli_calls(self):
        return open(self.cli_log).read().splitlines() if os.path.exists(self.cli_log) else []

    def tmux(self, *args):
        return subprocess.run(["tmux", "-L", self.sock, *args], capture_output=True, text=True).stdout

    def screen(self):
        return self.tmux("capture-pane", "-p", "-t", "s")

    def close(self):
        self.tmux("kill-server")
        self.mock.srv.shutdown()
        shutil.rmtree(self.home, ignore_errors=True)


def wait(ready, what, timeout=6):
    end = time.monotonic() + timeout
    while not ready():
        assert time.monotonic() < end, f"timed out waiting for {what}"
        time.sleep(0.05)


def offline_commands_never_ask_for_a_login(app):
    app.use_mock_account()
    app.mock.delay = 3
    for args in (["version"], ["--version"], ["--no-color", "version"], ["--help"], ["platform", "--json"], ["nonsense"],
                 ["auth", "nonsense"], ["auth", "account"], ["auth", "token", SAVED, "1"], ["auth", "logout"]):
        t0 = time.monotonic()
        app.run(*args)
        took = time.monotonic() - t0
        assert not app.mock.hits, f"{args} sent {app.mock.hits}"
        assert not app.cli_calls(), f"{args} ran basecamp {app.cli_calls()}"
        assert took < 1, f"{args} took {took:.2f}s"
    assert not os.path.exists(app.creds), "logout left the saved token"


def flags_reach_the_token_check(app):
    app.mock.rejects = lambda path, token: token == SAVED
    flags = ["--api-url", app.mock.base, "--account", "7"]
    res = app.run(*flags, "sync", "--json")
    assert res.returncode == 0, res.stderr
    assert json.loads(res.stdout)["assignments"] == 1, res.stdout
    assert app.mock.hits[0] == ("GET", "/7/my/profile.json", SAVED), app.mock.hits[0]
    assert set(app.mock.tokens()[1:]) == {CLI}, app.mock.hits
    assert app.source(*flags) == "basecamp-cli"


def unusable_answer_drops_the_saved_token(app):
    answers = [(404, b"{}"), (403, b"{}"), (500, b""), (200, b"{}"), (200, b"<html>maintenance</html>")]
    for path, env in [("/authorization.json", {}), ("/my/profile.json", {"BASECAMP_API_URL": app.mock.base, "BASECAMP_ACCOUNT_ID": "1"})]:
        for answer in answers:
            app.mock.raw = {path: answer}
            got = app.source(**env)
            assert got == "basecamp-cli", f"{path} answered {answer} and the source stayed {got}"


def saved_token_stays_when_nothing_disproves_it(app):
    assert app.source() == "lazycamp", "accepted by /authorization.json"
    app.use_mock_account()
    assert app.source() == "lazycamp", "accepted by /my/profile.json"
    assert app.source(BASECAMP_API_URL=CLOSED) == "lazycamp", "no answer at all"
    os.remove(f"{app.home}/bin/basecamp")
    app.mock.raw = {"/my/profile.json": (404, b"{}")}
    assert app.source() == "lazycamp", "no CLI login to use instead"


def later_401_refreshes_from_the_cli(app):
    app.use_mock_account()
    probed = []
    app.mock.rejects = lambda path, token: token == SAVED and (len(probed) > 0 or probed.append(path))
    res = app.run("sync", "--json")
    assert res.returncode == 0, res.stderr
    assert app.mock.hits[0][2] == SAVED and app.mock.tokens().count(SAVED) > 1, app.mock.hits
    assert json.loads(res.stdout)["assignments"] == 1, res.stdout


def env_token_is_never_swapped(app):
    app.use_mock_account()
    app.mock.rejects = lambda path, token: token == "env-tok"
    res = app.run("sync", "--json", LAZYCAMP_TOKEN="env-tok")
    assert res.returncode == 1 and "401" in res.stderr, (res.returncode, res.stderr)
    assert set(app.mock.tokens()) == {"env-tok"} and not app.cli_calls(), (app.mock.hits, app.cli_calls())


def saving_an_account_keeps_overrides_out(app):
    overrides = {"BASECAMP_API_URL": app.mock.base, "BASECAMP_ACCOUNT_ID": "1", "LAZYCAMP_THEME": "env-theme", "BASECAMP_USER_AGENT": "env-agent"}
    on_disk = {"account_id": 5, "account_name": "Old", "api_base_url": "", "user_agent": "disk-agent", "theme": "dark", "last_project_id": 3}
    no_account = {k: v for k, v in overrides.items() if k != "BASECAMP_ACCOUNT_ID"}
    for args, env, account in [
        (["auth", "account", "42"], overrides, 42),
        (["--api-url", app.mock.base, "--account", "9", "auth", "account", "42"], {}, 42),
        (["auth", "token", SAVED, "7"], overrides, 7),
        (["auth", "token", SAVED], overrides, 1),
        (["sync"], no_account, 1),  # account discovery saves too
    ]:
        before = on_disk | ({"account_id": 0} if args == ["sync"] else {})
        app.write(app.config, json.dumps(before))
        res = app.run(*args, **env)
        assert res.returncode == 0, (args, res.stderr)
        after = app.saved_config()
        assert after["account_id"] == account, (args, after)
        for key in ("api_base_url", "user_agent", "theme", "last_project_id"):
            assert after[key] == before[key], f"{args} changed {key} to {after[key]!r}"


def open_tui_survives_an_expired_token(app):
    app.use_mock_account()
    env = [f"{k}={v}" for k, v in app.env.items()]
    app.tmux("-f", "/dev/null", "new-session", "-d", "-s", "s", "-x", "132", "-y", "36", shlex.join(["env", "-i", *env, *app.cmd]))
    wait(lambda: "Task 00" in app.screen() and "Synced" in app.screen(), "the first sync")
    assert set(app.mock.tokens()) == {SAVED}, app.mock.hits
    app.mock.rejects = lambda path, token: token == SAVED
    app.mock.hits.clear()
    app.tmux("send-keys", "-t", "s", "R")
    wait(lambda: ("GET", "/1/my/assignments.json", CLI) in app.mock.hits, "R to reload with the CLI token")
    app.tmux("send-keys", "-t", "s", "c")
    time.sleep(0.3)
    app.tmux("send-keys", "-t", "s", "-l", "ship it")
    time.sleep(0.3)
    app.tmux("send-keys", "-t", "s", "Enter")
    wait(lambda: "Comment posted" in app.screen(), "the comment to be saved")
    assert app.mock.tokens("POST") == [SAVED, CLI], app.mock.hits
    assert "401" not in app.screen(), app.screen()


CHECKS = [
    offline_commands_never_ask_for_a_login, flags_reach_the_token_check, unusable_answer_drops_the_saved_token,
    saved_token_stays_when_nothing_disproves_it, later_401_refreshes_from_the_cli, env_token_is_never_swapped,
    saving_an_account_keeps_overrides_out, open_tui_survives_an_expired_token,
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
