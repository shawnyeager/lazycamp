#!/usr/bin/env python3
"""Drive the real TUI in tmux against a synthetic Basecamp API and check user-visible behavior.

Usage: scripts/test-tui-flows.py [binary] [check-name-filter]
"""
import datetime as dt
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
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else f"{ROOT}/dist/lazycamp-omarchy-linux-x86_64")
ONLY = sys.argv[2] if len(sys.argv) > 2 else ""

ME = {"id": 1, "name": "Ada Tester", "email_address": "ada@harbor.test", "title": "Engineer", "attachable_sgid": "sgid-ada"}
BOB = {"id": 2, "name": "Bob Builder", "email_address": "bob@harbor.test", "title": "Designer", "attachable_sgid": "sgid-bob"}
CAROL = {"id": 3, "name": "Carol Danvers", "email_address": "carol@harbor.test", "title": "Pilot", "attachable_sgid": "sgid-carol"}
BUCKET = {"id": 100, "name": "Harbor"}
APP = "https://app.basecamp.com/1/buckets/100"
TODAY = dt.datetime.now(dt.timezone(dt.timedelta(hours=-6))).date()
# Every byte value, embedded chunk framing, and invalid UTF-8: any text round-trip or bad framing changes it.
BLOB = bytes(range(256)) * 700 + b"\r\n0\r\n\r\n\xff\xfe\x00tail"
CAP = 32 * 1024 * 1024


def day(n):
    return (TODAY + dt.timedelta(days=n)).isoformat()


def todo(i, title, parent=20, due=None, body=None, assignees=None, completed=False, steps=None):
    return {"id": i, "content": title, "title": title, "type": "todo", "completed": completed, "due_on": due,
            "description": f"<p>{body or f'Body of {title}'} <a href='https://example.com/ext/{i}'>Zone of genius</a></p>",
            "has_description": True, "comments_count": 1,
            "assignees": [ME, BOB] if assignees is None else assignees,
            "bucket": BUCKET, "parent": {"id": parent, "title": "Launch"}, "app_url": f"{APP}/todos/{i}",
            "steps": steps or [], "subtasks_count": len(steps or []),
            "subtasks_completed_count": sum(1 for s in (steps or []) if s.get("completed"))}


ASSIGN = [todo(1000 + i, f"Task {i:02d}", due=day(i // 8 - 1 if i < 24 else 3 + i)) for i in range(40)]
ASSIGN.append(todo(1050, "Sha un a", due=day(60)))
CARD = {"id": 2000, "content": "Shauna lead", "title": "Shauna lead", "type": "card", "completed": False,
        "due_on": day(70), "has_description": True, "comments_count": 0, "bucket": BUCKET,
        "parent": {"id": 61, "title": "Triage"}, "app_url": f"{APP}/card_tables/cards/2000"}
ASSIGN.append(CARD)
BY_ID = {t["id"]: t for t in ASSIGN}


def note(i, title, section="inbox", unread=False):
    return {"id": i, "title": title, "type": "Comment", "section": section, "bucket_name": "Harbor", "creator": BOB,
            "unread_count": 1 if unread else 0, "readable_sgid": f"sgid{i}", "content_excerpt": f"Excerpt {i}",
            "created_at": "2026-01-10T03:00:00Z", "updated_at": "2026-01-10T03:00:00Z",
            "app_url": f"{APP}/todos/{1000 + i % 40}"}


def card(i, title, col, steps=None):
    return {"id": i, "title": title, "content": f"<p>Card body {i}</p>", "due_on": day(5), "bucket": BUCKET,
            "parent": {"id": col, "title": "Col"}, "app_url": f"{APP}/card_tables/cards/{i}",
            "steps": steps or [], "subtasks_count": len(steps or []),
            "subtasks_completed_count": sum(1 for s in (steps or []) if s.get("completed"))}


def doc(i, title, vault=40):
    body = f"<p>Doc body {i}</p>"
    if i == 401:
        body += ('<bc-attachment sgid="s1" content-type="application/pdf" filename="plan.pdf" '
                 'href="https://storage.3.basecamp.com/1/blobs/k1/download/plan.pdf"></bc-attachment>'
                 '<bc-attachment sgid="s2" content-type="image/png" filename="map.png" '
                 'href="https://storage.3.basecamp.com/1/blobs/k2/download/map.png"></bc-attachment>')
    if i == 400:
        paras = "".join(f"<p>Paragraph {k} of long handbook text.</p>" for k in range(45))
        body = f"<h2>Overview</h2><p>First needle appears here.</p>{paras}<p>Second needle sits at the bottom.</p>"
    parent_title = "Strategy" if vault == 41 else "Docs & Files"
    return {"id": i, "title": title, "content": body, "creator": BOB, "parent": {"id": vault, "title": parent_title},
            "updated_at": "2026-01-10T03:00:00Z", "app_url": f"{APP}/documents/{i}"}


def upload(base, i, filename, kind="ok"):
    return {"id": i, "title": filename, "filename": filename, "content_type": "application/octet-stream", "byte_size": len(BLOB),
            "creator": BOB, "parent": {"id": 41, "title": "Strategy"}, "created_at": "2026-01-10T03:00:00Z", "app_url": f"{APP}/uploads/{i}",
            "download_url": f"{base}/buckets/100/uploads/{i}/download/{kind}"}


def routes(base):
    dock = [{"id": 10, "name": "todoset", "title": "To-dos", "enabled": True, "position": 1},
            {"id": 40, "name": "vault", "title": "Docs & Files", "enabled": True, "position": 2},
            {"id": 50, "name": "schedule", "title": "Schedule", "enabled": True, "position": 3},
            {"id": 70, "name": "chat", "title": "Campfire", "enabled": True, "position": 4},
            {"id": 60, "name": "kanban_board", "title": "Card Table", "enabled": True, "position": 5},
            {"id": 90, "name": "questionnaire", "title": "Automatic Check-ins", "enabled": True, "position": 6},
            {"id": 11, "name": "todoset", "title": "Learning", "enabled": True, "position": 7},
            {"id": 80, "name": "message_board", "title": "Message Board", "enabled": False, "position": 8},
            {"id": 64, "name": "kanban_board", "title": "Ops Board", "enabled": True, "position": 9},
            {"id": 95, "name": "inbox", "title": "Email Forwards", "enabled": True, "position": 10}]

    def tl(i, title, ratio):
        return {"id": i, "title": title, "name": title, "completed_ratio": ratio, "bucket": BUCKET,
                "todos_url": f"{base}/todolists/{i}/todos.json", "groups_url": f"{base}/todolists/{i}/groups.json"}

    future = f"{day(10)}T13:30:00.000Z"
    return {
        "/authorization.json": {"identity": ME, "accounts": [
            {"id": 1, "name": "Harbor", "product": "bc3"},
            {"id": 2, "name": "Northstar", "product": "bc3"},
        ]},
        "/my/profile.json": ME,
        "/people.json": [ME, BOB, CAROL],
        "/my/bookmarks.json": [],
        "/circles.json": [{"id": 800, "title": "Bob Builder", "lines_url": f"{base}/chats/800/lines.json",
                           "people": [BOB], "updated_at": "2026-01-10T03:00:00Z",
                           "app_url": "https://app.basecamp.com/1/circles/800"}],
        "/chats/800/lines.json": [{"id": 801, "content": "Hey Ada ping hello", "type": "Chat::Lines::Text",
                                   "creator": BOB, "created_at": "2026-01-10T03:00:00Z"}],
        "/reports/progress.json": [{"id": 850, "action": "completed", "target": "Launch checklist",
                                    "creator": BOB, "bucket": BUCKET, "created_at": "2026-01-10T03:00:00Z",
                                    "app_url": f"{APP}/todos/3002"}],
        "/projects.json": [{"id": 100, "name": "Harbor", "status": "active", "dock": dock}],
        "/my/assignments.json": {"priorities": [], "non_priorities": list(ASSIGN)},
        "/my/readings.json": {"unreads": [note(1, "Unread note", unread=True)],
                              "reads": [note(i, f"Read note {i:02d}") for i in range(2, 30)],
                              "memories": [], "bubble_ups": [note(99, "Bubbled call sheet", "bubbles")],
                              "bubble_ups_count": 1, "scheduled_bubble_ups": []},
        "/todosets/10.json": {"id": 10, "todos_count": 1, "todos_url": f"{base}/buckets/100/todosets/10/todos.json"},
        "/buckets/100/todosets/10/todos.json": [todo(3001, "Loose todo", parent=10)],
        "/todosets/11.json": {"id": 11, "todos_count": 0, "todos_url": f"{base}/buckets/100/todosets/11/todos.json"},
        "/todolists/20/todos.json": [todo(3002, "Direct todo", steps=[{"id": 3301, "title": "Draft outline", "completed": False}])],
        "/todolists/20/todos.json?completed=true": [todo(3006, "Finished launch todo", completed=True)],
        "/todosets/10/todolists.json": [tl(20, "Launch", "0/3"), tl(23, "Shipped", "2/2")],
        "/todolists/23/todos.json": [],
        "/todolists/23/groups.json": [dict(tl(24, "Wrap", "2/2"), parent={"id": 23})],
        "/todolists/23/todos.json?completed=true": [],
        "/todolists/24/todos.json": [],
        "/todolists/24/todos.json?completed=true": [todo(3007, "Finished grouped todo", parent=24, completed=True)],
        "/todolists/20/groups.json": [dict(tl(21, "Phase two", "0/2"), parent={"id": 20})],
        "/todolists/21/todos.json": [todo(3003, "Grouped todo A", parent=21), todo(3004, "Grouped todo B", parent=21)],
        "/todosets/11/todolists.json": [tl(22, "Reading", "0/1")],
        "/todolists/22/todos.json": [todo(3005, "Second tool todo", parent=22)],
        "/vaults/40/vaults.json": [{"id": 41, "title": "Strategy", "documents_count": 1, "parent": {"id": 40},
                                    "app_url": f"{APP}/vaults/41"}],
        "/vaults/40/documents.json": [doc(400 + i, f"Root doc {i:02d}") for i in range(40)],
        "/vaults/41/documents.json": [doc(499, "Nested doc", 41)],
        "/vaults/41/uploads.json": [upload(base, 451, "report.pdf"), upload(base, 452, "chunky.bin", "chunked"),
                                    upload(base, 453, "../../evil/.bashrc"), upload(base, 454, "short.bin", "short"),
                                    upload(base, 455, "huge.bin", "huge"), upload(base, 456, "hugechunks.bin", "hugechunked"),
                                    upload(base, 457, "gone.bin", "gone"), upload(base, 458, "slow.bin", "slow")],
        "/schedules/50/entries.json": [{"id": 500, "summary": "Breakfast", "starts_at": future, "ends_at": future,
                                        "all_day": False, "join_url": "https://meet.example.com/breakfast",
                                        "participants": [ME, BOB], "app_url": f"{APP}/schedule_entries/500"}],
        "/reports/schedules/upcoming.json": {
            "schedule_entries": [
                {"id": 501, "summary": "Today Standup", "starts_at": f"{day(0)}T15:00:00.000Z", "ends_at": f"{day(0)}T15:30:00.000Z",
                 "all_day": False, "join_url": "https://meet.example.com/standup",
                 "bucket": BUCKET, "participants": [ME, BOB], "app_url": f"{APP}/schedule_entries/501"},
                {"id": 500, "summary": "Breakfast", "starts_at": future, "ends_at": future,
                 "all_day": False, "join_url": "https://meet.example.com/breakfast",
                 "bucket": BUCKET, "participants": [ME, BOB], "app_url": f"{APP}/schedule_entries/500"},
            ],
            "recurring_schedule_entry_occurrences": [],
            "assignables": [],
        },
        "/chats/70/lines.json": [{"id": 700 + i, "content": f"chat line {i:02d}", "type": "Chat::Lines::Text",
                                  "creator": ME if i % 2 else BOB, "created_at": f"2026-01-10T{i // 4 + 1:02d}:{i % 4}0:00Z"}
                                 for i in reversed(range(30))],
        "/card_tables/60.json": {"id": 60, "title": "Board", "lists": [
            dict({"id": c, "title": n, "type": k, "cards_url": f"{base}/card_tables/lists/{c}/cards.json"},
                 **({"on_hold": {"id": 71, "cards_count": 1, "cards_url": f"{base}/card_tables/lists/71/cards.json"}} if c == 61 else {}))
            for c, n, k in [(61, "Triage", "Kanban::Triage"), (62, "Doing", "Kanban::Column"), (63, "Done", "Kanban::DoneColumn")]]},
        "/card_tables/64.json": {"id": 64, "title": "Ops Board", "lists": [
            {"id": 65, "title": "Inbox", "type": "Kanban::Triage", "cards_url": f"{base}/card_tables/lists/65/cards.json"}]},
        "/card_tables/lists/61/cards.json": [card(600 + i, f"Card {i:02d}", 61, steps=[{"id": 6100, "title": "Card step", "completed": False}] if i == 0 else None) for i in range(20)],
        "/card_tables/lists/62/cards.json": [card(650, "Existing card", 62)],
        "/card_tables/lists/63/cards.json": [card(680, "Already done", 63)],
        "/card_tables/lists/65/cards.json": [card(660, "Ops card", 65)],
        "/card_tables/lists/71/cards.json": [card(670, "Held card", 71)],
        "/card_tables/cards/650.json": card(650, "Existing card", 62),
        "/card_tables/cards/2000.json": card(2000, "Shauna lead", 61),
        "/card_tables/cards/600.json": card(600, "Card 00", 61, steps=[{"id": 6100, "title": "Card step", "completed": False}]),
        "/card_tables/cards/680.json": card(680, "Already done", 63),
        "/card_tables/columns/61.json": {"id": 61, "parent": {"id": 60, "type": "Kanban::Board"},
                                         "on_hold": {"id": 71, "cards_count": 1, "cards_url": f"{base}/card_tables/lists/71/cards.json"}},
        "/card_tables/columns/62.json": {"id": 62, "parent": {"id": 60, "type": "Kanban::Board"}},
        "/card_tables/columns/63.json": {"id": 63, "parent": {"id": 60, "type": "Kanban::Board"}},
        "/todos/3002.json": todo(3002, "Direct todo", steps=[{"id": 3301, "title": "Draft outline", "completed": False}]),
        "/inboxes/95/inbox_forwards.json": [
            {"id": 960, "subject": "Logo feedback", "title": "Logo feedback", "from": None, "creator": BOB, "replies_count": 1,
             "content": '<p>Make it <strong>pop</strong></p><bc-attachment sgid="s3" content-type="image/png" filename="logo.png" '
                        'href="https://storage.3.basecamp.com/1/blobs/k3/download/logo.png"></bc-attachment>',
             "replies_url": f"{base}/buckets/100/inbox_forwards/960/replies.json",
             "app_url": f"{APP}/inbox_forwards/960", "created_at": "2026-01-10T03:00:00Z"},
            {"id": 961, "subject": "Vendor quote", "title": "Vendor quote", "from": "Henry Bowman", "creator": BOB, "replies_count": 0,
             "content": "<p>Quote attached</p>", "app_url": f"{APP}/inbox_forwards/961", "created_at": "2026-01-10T03:00:00Z"}],
        "/inbox_forwards/960/replies.json": [{"id": 962, "content": "<p>More rainbow, please</p>", "creator": ME, "created_at": "2026-01-10T03:00:00Z"}],
        "/buckets/100/dock/doors.json": [
            {"id": 970, "title": "Brand kit", "type": "Door", "url": "https://www.figma.com/file/abc", "app_url": f"{APP}/doors/970",
             "description": "<div>Logos</div>", "service": {"name": "Figma", "code": "figma"}, "position": 1}],
        "/questionnaires/90/questions.json": [{"id": 901, "title": "What did you ship today?", "paused": False,
                                               "answers_count": 1, "schedule": {"summary": "Every weekday"}}],
        "/questions/901/answers.json": [{"id": 910, "content": "<p>Shipped Lazycamp</p>", "group_on": day(0),
                                         "creator": BOB, "created_at": "2026-01-10T03:00:00Z"}],
    }


class Storage(http.server.BaseHTTPRequestHandler):
    """Signed-URL file host. It runs on its own port, so it is a different origin from the API."""
    protocol_version = "HTTP/1.1"
    log = []

    def log_message(self, *a):
        pass

    def do_GET(self):
        if not self.path.startswith("/signed/"):
            self.send_response(404)
            self.end_headers()
            return
        kind = self.path.rsplit("/", 1)[-1]
        Storage.log.append((kind, self.headers.get("Authorization")))
        chunked = "chunked" in kind
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        if chunked:
            self.send_header("Transfer-Encoding", "chunked")
        else:
            size = {"huge": CAP + 1, "short": len(BLOB) + 1, "slow": 4 * len(BLOB)}.get(kind, len(BLOB))
            self.send_header("Content-Length", str(size))
        self.end_headers()
        try:
            if kind == "chunked":
                at = 0
                for n in [1, 2, 3, 16383, 16384, 16385, len(BLOB)]:
                    part = BLOB[at:at + n]
                    at += n
                    self.wfile.write(b"%X;ext=1\r\n%s\r\n" % (len(part), part))
                    self.wfile.flush()
                    time.sleep(0.01)
                self.wfile.write(b"0\r\nX-Trailer: 1\r\n\r\n")
            elif kind == "hugechunked":
                part = b"\0" * (1 << 20)
                for _ in range(40):
                    self.wfile.write(b"100000\r\n%s\r\n" % part)
            elif kind != "huge":
                self.wfile.write(BLOB)
            if kind == "slow":
                self.wfile.flush()
                time.sleep(6)
        except ConnectionError:
            pass
        if kind in ("short", "slow", "huge", "hugechunked"):
            self.close_connection = True


class Api:
    def __init__(self):
        self.routes = {}
        self.reset()
        api = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def handle(self):
                try:
                    super().handle()
                except ConnectionError:
                    pass  # The client quits without waiting for a pending fetch.

            def send(self, code, payload, extra_headers=None):
                raw = b"" if payload is None else json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                if extra_headers:
                    for k, v in extra_headers.items():
                        self.send_header(k, v)
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                parsed = urllib.parse.urlparse(self.path)
                p = parsed.path
                account = 1
                if m := re.fullmatch(r"/(\d+)(/.*)", p):
                    account = int(m[1]); p = m[2]
                    parsed = parsed._replace(path=p)
                q = urllib.parse.parse_qs(parsed.query)
                api.gets.append(p)
                api.account = account
                if m := re.search(r"/download/(\S+)$", p):
                    api.download_auth.append(self.headers.get("Authorization"))
                    if m[1] == "gone":
                        return self.send(404, {})
                    return self.send(302, {}, {"Location": f"{api.storage}/signed/{m[1]}"})
                time.sleep(api.delay)
                if p in api.missing:
                    return self.send(404, {})
                if api.fail and re.search(api.fail, p):
                    return self.send(500, {})
                # Optional 12-page Link pagination test mode on todolist 20
                if api.paginate_pages > 1 and p == "/todolists/20/todos.json":
                    pg = int(q.get("page", ["1"])[0])
                    hdrs = {}
                    if pg < api.paginate_pages:
                        hdrs["Link"] = f'<{api.base}/todolists/20/todos.json?page={pg + 1}>; rel="next"'
                    return self.send(200, [todo(4000 + pg, f"Page {pg:02d} todo")], hdrs)
                if p == "/authorization.json":
                    return self.send(200, api.routes["/authorization.json"])
                if account == 2 and p == "/my/assignments.json":
                    north = todo(9001, "Northstar only task")
                    return self.send(200, {"priorities": [], "non_priorities": [north]})
                if account == 2 and p == "/projects.json":
                    return self.send(200, [{"id": 200, "name": "Northstar", "status": "active", "dock": []}])
                if p == "/my/bookmarks.json":
                    return self.send(200, api.bookmarks)
                if p == "/search.json":
                    query = (q.get("q", [""])[0]).lower()
                    kinds = q.get("type_names[]", []) + q.get("type", [])
                    bids = [int(x) for x in (q.get("bucket_ids[]", []) + q.get("bucket_id", [])) if x.isdigit()]
                    corpus = [
                        {"id": 3002, "type": "Todo", "title": "Direct todo", "plain_text_content": "Direct <em>todo</em> body",
                         "bucket": BUCKET, "parent": {"id": 20, "title": "Launch", "type": "Todolist"},
                         "creator": ME, "updated_at": "2026-01-10T03:00:00Z", "app_url": f"{APP}/todos/3002", "comments_count": 1},
                        {"id": 777, "type": "Kanban::Step", "title": "Step inside direct", "plain_text_content": "Sub-step detail",
                         "bucket": BUCKET, "parent": {"id": 3002, "title": "Direct todo", "type": "Todo"},
                         "creator": BOB, "updated_at": "2026-01-10T03:00:00Z", "app_url": f"{APP}/todos/3002", "comments_count": 0},
                        {"id": 650, "type": "Kanban::Card", "title": "Existing card", "plain_text_content": "Card body 650",
                         "bucket": BUCKET, "parent": {"id": 62, "title": "Doing", "type": "Kanban::Column"},
                         "creator": BOB, "updated_at": "2026-01-10T03:00:00Z", "app_url": f"{APP}/card_tables/cards/650", "comments_count": 0},
                        {"id": 499, "type": "Document", "title": "Nested doc", "plain_text_content": "Deep <em>strategy</em> note",
                         "bucket": BUCKET, "parent": {"id": 41, "title": "Strategy", "type": "Vault"},
                         "creator": BOB, "updated_at": "2026-01-10T03:00:00Z", "app_url": f"{APP}/documents/499", "comments_count": 0},
                        {"id": 500, "type": "Schedule::Entry", "title": "Breakfast", "plain_text_content": "Morning sync",
                         "bucket": BUCKET, "parent": {"id": 50, "title": "Schedule", "type": "Schedule"},
                         "creator": ME, "updated_at": "2026-01-10T03:00:00Z", "app_url": f"{APP}/schedule_entries/500", "comments_count": 0},
                    ]
                    out = [r for r in corpus
                           if (not query or query in r["title"].lower() or query in r.get("plain_text_content", "").lower())
                           and (not kinds or r["type"] in kinds)
                           and (not bids or r["bucket"]["id"] in bids)]
                    return self.send(200, out)
                keyed = p + (("?" + parsed.query) if parsed.query else "")
                if keyed in api.routes:
                    return self.send(200, api.routes[keyed])
                if p in api.routes:
                    if "completed=true" in (parsed.query or "") and p.endswith("/todos.json"):
                        return self.send(200, [])
                    return self.send(200, api.routes[p])
                if m := re.fullmatch(r"/todos/(\d+)\.json", p):
                    t = BY_ID.get(int(m[1]))
                    return self.send(200, t) if t and t["type"] == "todo" else self.send(404, {})
                if m := re.fullmatch(r"/documents/(\d+)\.json", p):
                    want = int(m[1])
                    for key, rows in api.routes.items():
                        if key.endswith("/documents.json") and isinstance(rows, list):
                            for row in rows:
                                if row.get("id") == want:
                                    return self.send(200, row)
                    return self.send(404, {})
                if m := re.fullmatch(r"/messages/(\d+)\.json", p):
                    want = int(m[1])
                    for key, rows in api.routes.items():
                        if key.endswith("/messages.json") and isinstance(rows, list):
                            for row in rows:
                                if row.get("id") == want:
                                    return self.send(200, row)
                    return self.send(404, {})
                if m := re.fullmatch(r"/uploads/(\d+)\.json", p):
                    want = int(m[1])
                    for key, rows in api.routes.items():
                        if key.endswith("/uploads.json") and isinstance(rows, list):
                            for row in rows:
                                if row.get("id") == want:
                                    return self.send(200, row)
                    return self.send(404, {})
                if m := re.fullmatch(r"/recordings/(\d+)/comments\.json", p):
                    return self.send(200, [{"id": 9, "content": f"<p>Comment on {m[1]}</p>", "creator": BOB,
                                            "created_at": "2026-01-10T03:00:00Z"}])
                if m := re.fullmatch(r"/recordings/(\d+)/boosts\.json", p):
                    return self.send(200, [])
                if p.endswith("/hill.json"):
                    return self.send(404, {})
                self.send(200, [])

            def write(self):
                p = urllib.parse.urlparse(self.path).path
                if m := re.fullmatch(r"/(\d+)(/.*)", p):
                    p = m[2]
                n = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(n) or b"{}")
                if api.wdelay > 0:
                    time.sleep(api.wdelay)
                api.writes.append((self.command, p, body))
                if api.wfail:
                    return self.send(500, {})
                if re.search(r"completion|moves|unreads|status/trashed|status/active", p):
                    if "/steps/" in p and p.endswith("/completions.json"):
                        return self.send(200, {"id": 6100, "title": "Card step", "completed": body.get("completion") == "on"})
                    return self.send(204, None)
                if p.endswith("/steps.json") or p.endswith("/subtasks.json"):
                    return self.send(201, {"id": 9998, "title": body.get("title", "Step"), "completed": False})
                if p.endswith("/on_hold.json"):
                    return self.send(200, {"id": 61, "on_hold": {"id": 71, "cards_count": 0, "cards_url": "/card_tables/lists/71/cards.json"}})
                if m := re.fullmatch(r"/recordings/(\d+)/bookmark\.json", p):
                    rid = int(m[1])
                    if self.command == "DELETE":
                        api.bookmarks = [b for b in api.bookmarks if b.get("recording", {}).get("id") != rid]
                        return self.send(204, None)
                    rec = BY_ID.get(rid) or {"id": rid, "title": f"Recording {rid}", "type": "Todo",
                                            "bucket": BUCKET, "app_url": f"{APP}/todos/{rid}"}
                    entry = {"id": 7000 + rid, "created_at": "2026-02-01T00:00:00Z", "updated_at": "2026-02-01T00:00:00Z",
                             "recording": rec}
                    api.bookmarks = [entry] + [b for b in api.bookmarks if b.get("recording", {}).get("id") != rid]
                    return self.send(201, entry)
                if p == "/circles.json" and self.command == "POST":
                    ids = body.get("user_ids") or []
                    pid = ids[0] if ids else 0
                    person = BOB if pid == 2 else CAROL if pid == 3 else ME
                    created = {"id": 8800 + pid, "title": person["name"], "people": [person],
                               "lines_url": f"{api.base}/chats/{8800 + pid}/lines.json",
                               "app_url": f"https://app.basecamp.com/1/circles/{8800 + pid}",
                               "updated_at": "2026-02-01T00:00:00Z"}
                    api.circles.append(created)
                    api.routes["/circles.json"] = api.circles
                    api.routes[f"/chats/{8800 + pid}/lines.json"] = []
                    return self.send(201, created)
                self.send(201, dict(body, id=9999, creator=ME, created_at="2026-02-01T00:00:00Z"))

            do_POST = do_PUT = do_DELETE = write

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"
        files = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Storage)
        files.daemon_threads = True
        self.storage = f"http://127.0.0.1:{files.server_address[1]}"
        threading.Thread(target=files.serve_forever, daemon=True).start()
        self.reset()
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def reset(self):
        self.gets, self.writes, self.delay, self.wdelay, self.fail, self.wfail = [], [], 0, 0, "", False
        self.paginate_pages = 1
        self.download_auth, self.missing = [], set()
        Storage.log.clear()
        self.bookmarks, self.circles, self.account = [], [], 1
        if hasattr(self, "base"):
            self.routes = routes(self.base)
            self.circles = list(self.routes["/circles.json"])


class Tui:
    def __init__(self, api, home, cols=132, rows=36, extra_env=None, extra_args=""):
        self.sock = f"bcflow{os.getpid()}"
        self.home = home
        env = {"HOME": home, "XDG_CACHE_HOME": f"{home}/cache", "XDG_CONFIG_HOME": f"{home}/config",
               "XDG_STATE_HOME": f"{home}/state",
               "BASECAMP_TOKEN": "fake", "BASECAMP_ACCOUNT_ID": "1", "BASECAMP_API_URL": api.base,
               "LAZYCAMP_AUTH_URL": f"{api.base}/authorization.json",
               "LAZYCAMP_POLL_SECONDS": "0",
               "TZ": "Etc/GMT+6", "TERM": "tmux-256color", "COLORTERM": "truecolor", "PATH": f"{home}/bin:/usr/bin:/bin"}
        if extra_env:
            env.update(extra_env)
        cmd = " ".join(f"{k}={shlex.quote(v)}" for k, v in env.items())
        run = f"/bin/sh {shlex.quote(BIN)}" if BIN.endswith(".com") else shlex.quote(BIN)
        if extra_args:
            run = f"{run} {extra_args}"
        self.tm("kill-server")
        self.tm("-f", "/dev/null", "new-session", "-d", "-s", "s", "-x", str(cols), "-y", str(rows),
                f"env -i {cmd} {run}; echo EXITED; sleep 30")

    def tm(self, *a):
        return subprocess.run(["tmux", "-L", self.sock, *a], capture_output=True, text=True).stdout

    def screen(self):
        return self.tm("capture-pane", "-p", "-t", "s")

    def ansi(self):
        return self.tm("capture-pane", "-e", "-p", "-t", "s")

    def key(self, *keys, pause=0.08):
        for k in keys:
            self.tm("send-keys", "-t", "s", k)
            time.sleep(pause)

    def type(self, text):
        self.tm("send-keys", "-t", "s", "-l", text)
        time.sleep(0.1)

    def wait(self, text, timeout=4.0, gone=False):
        end = time.time() + timeout
        while time.time() < end:
            if (text in self.screen()) != gone:
                return True
            time.sleep(0.05)
        return False

    def see(self, text, timeout=4.0):
        assert self.wait(text, timeout), f"expected {text!r} on screen"

    def selected(self):
        return "\n".join(l[22:] for l in self.screen().splitlines() if "▸" in l[22:])

    def workspace_row(self, idx):
        """Focus [1]-Workspace, move to row idx (0..4), and enter [3]-Main."""
        self.key("1")
        self.key("g")
        if idx > 0:
            self.key(*["j"] * idx, pause=0.05)
        self.key("Enter")

    def project(self, tabs=0):
        self.see("Task 00")
        self.key("C-k")
        self.type("Harbor")
        self.key("Enter")
        self.see("Direct todo")
        self.wait("Syncing", gone=True)
        if tabs > 0:
            self.key(*["Tab"] * tabs)


    def pick(self, text):
        """Filter [3]-Main down to one row."""
        self.key("/", "C-u")
        self.type(text)
        self.key("Enter")
        self.see(text)
        assert text in self.selected(), f"{text!r} not selected: {self.selected()}"

    def saved(self, dest="Downloads"):
        """Every file in the download directory, hidden parts included."""
        d = f"{self.home}/{dest}"
        return {n: open(f"{d}/{n}", "rb").read() for n in os.listdir(d)} if os.path.isdir(d) else {}


CHECKS = []


def check(f):
    CHECKS.append(f)
    return f


@check
def cold_start_loads_detail(t, api):
    t.see("Body of Task 00")


@check
def filter_is_literal_and_loads_card_detail(t, api):
    t.see("Task 00")
    t.key("/")
    t.type("Shauna")
    t.key("Enter")
    time.sleep(0.2)
    assert "Sha un a" not in t.screen(), "fuzzy noise in filter results"
    t.see("Card body 2000")


@check
def comments_seen_elsewhere_do_not_block_detail(t, api):
    t.see("Body of Task 00")
    t.workspace_row(1)  # Notifications
    t.see("Comment on 1001")
    t.workspace_row(0)  # Assignments
    t.key("j")
    t.see("Body of Task 01")


@check
def selection_stays_visible(t, api):
    t.see("Task 00")
    t.key(*["j"] * 26, pause=0.03)
    time.sleep(0.3)
    assert "Task 26" in t.selected(), "assignment selection scrolled off screen"
    t.workspace_row(1)
    t.key(*["j"] * 20, pause=0.03)
    time.sleep(0.3)
    assert "Read note" in t.selected(), "notification selection scrolled off screen"


@check
def project_lists_scroll(t, api):
    t.project(1)
    t.see("Root doc 00")
    t.key(*["j"] * 35, pause=0.03)
    time.sleep(0.3)
    assert "Root doc 34" in t.selected(), "doc selection scrolled off screen"
    t.key("Tab", "Tab", "Tab")
    t.see("Card 00")
    t.key(*["j"] * 15, pause=0.03)
    time.sleep(0.3)
    assert "Card 15" in t.selected(), "card selection scrolled off screen"


@check
def fast_scroll_coalesces_and_quit_is_prompt(t, api):
    t.see("Task 00")
    t.key("j")
    t.see("Body of Task 01")
    api.delay = 0.25
    api.gets.clear()
    t.key(*["j"] * 15, pause=0.01)
    t.see("Body of Task 16", 3.5)
    assert len(api.gets) <= 10, f"{len(api.gets)} requests for one burst of scrolling"
    t.key(*["j"] * 10, pause=0.01)
    t.key("q")
    t.see("EXITED", 1.5)


@check
def failed_fetch_keeps_cache(t, api):
    t.see("Task 00")
    t.wait("Syncing", gone=True)
    api.fail = "assignments|readings"
    t.key("R")
    time.sleep(0.3)
    t.wait("Syncing", gone=True)
    scr = t.screen()
    assert "Task 00" in scr, "a failed fetch wiped cached assignments"
    assert "error" in scr.splitlines()[-1].lower() or "fail" in scr.lower(), "failure not reported"
    api.fail = ""
    t.project()
    api.fail = "/todos.json"
    t.key("R")
    time.sleep(0.3)
    t.wait("Syncing", gone=True)
    assert "Direct todo" in t.screen(), "a failed fetch wiped cached to-dos"


@check
def ctrl_chords_do_not_mutate(t, api):
    t.see("Task 00")
    t.key("C-x", "C-a")
    time.sleep(0.3)
    assert not api.writes, f"unexpected write {api.writes}"
    t.key("Space")
    time.sleep(0.4)
    assert api.writes and api.writes[0][1] == "/todos/1000/completion.json", "Space no longer completes"


@check
def toast_expires(t, api):
    t.see("Task 00")
    t.key("Space")
    assert t.wait("j/k", 1, gone=True), "no feedback after completing"
    t.see("j/k", 6)


@check
def paste_and_failed_draft(t, api):
    t.see("Task 00")
    t.key("c")
    t.tm("set-buffer", "pasted words")
    t.tm("paste-buffer", "-p", "-t", "s")
    t.see("pasted words")
    api.wfail = True
    t.key("Enter")
    time.sleep(0.5)
    assert api.writes, "comment was not sent"
    t.see("pasted words")
    api.wfail = False
    t.key("Enter")
    time.sleep(0.5)
    assert len(api.writes) == 2, "draft could not be retried"


@check
def bubble_ups_and_rollback(t, api):
    t.see("Task 00")
    t.workspace_row(1)
    t.see("Unread note")
    api.wfail = True
    t.key("e")
    time.sleep(0.5)
    assert api.writes and api.writes[0][1] == "/my/unreads.json"
    t.key("Tab")
    t.see("Unread note")
    t.key("Tab")
    t.see("Bubbled call sheet")


@check
def local_time(t, api):
    t.see("Task 00")
    t.workspace_row(1)
    t.see("Jan 9")
    t.workspace_row(0)
    t.project(2)
    t.key("v")
    t.see("07:30")


@check
def all_todos_present(t, api):
    t.project()
    for s in ["Loose todo", "Grouped todo A", "Phase two"]:
        t.see(s, 1)
    assert "Second tool todo" not in t.screen(), "second todoset leaked onto the first To-dos tab"
    for _ in range(8):
        if "Second tool todo" in t.screen():
            break
        t.key("]")
    t.see("Second tool todo")
    assert not any("message_boards" in g for g in api.gets), "fetched a disabled tool"


@check
def folders_open(t, api):
    t.project(1)
    t.see("Strategy")
    t.key("Enter")
    t.see("Nested doc")
    t.key("Escape")
    t.see("Root doc 00")


@check
def downloads_are_exact_private_and_never_clobber(t, api):
    t.project(1)
    t.key("Enter")
    t.see("Nested doc")
    t.pick("report.pdf")
    t.key("d")
    t.see("Saved report.pdf (175 KB)")
    assert t.saved() == {"report.pdf": BLOB}, {k: len(v) for k, v in t.saved().items()}
    with open(f"{t.home}/Downloads/report.pdf", "wb") as fh:
        fh.write(b"edited by the user")
    t.key("d")
    t.see("Saved report (1).pdf")
    assert t.saved() == {"report.pdf": b"edited by the user", "report (1).pdf": BLOB}
    # The API hop is authenticated. The signed-URL host never sees the token.
    assert api.download_auth == ["Bearer fake"] * 2, api.download_auth
    assert Storage.log == [("ok", None)] * 2, Storage.log
    t.pick("chunky.bin")
    t.key("d")
    t.see("Saved chunky.bin")
    assert t.saved()["chunky.bin"] == BLOB, "chunked body changed on the way to disk"
    t.pick("bashrc")
    t.key("d")
    t.see("Saved evil_bashrc")
    assert t.saved()["evil_bashrc"] == BLOB
    outside = [n for n in os.listdir(t.home) + os.listdir(os.path.dirname(t.home)) if n in ("evil", ".bashrc")]
    assert not outside, f"download escaped its directory: {outside}"
    assert not api.writes, api.writes


@check
def failed_downloads_leave_no_file(t, api):
    t.project(1)
    t.key("Enter")
    t.see("Nested doc")
    for name, why in [("short.bin", "connection closed"), ("huge.bin", "32 MB limit"), ("hugechunks.bin", "32 MB limit"), ("gone.bin", "HTTP 404")]:
        t.pick(name)
        t.key("d")
        t.see(f"Could not download {name}", 8)
        assert why in t.screen(), f"{name} failed without its reason: {t.screen().splitlines()[-1]}"
        assert t.saved() == {}, f"{name} left {list(t.saved())}"


@check
def quitting_mid_download_is_prompt_and_clean(t, api):
    t.project(1)
    t.key("Enter")
    t.see("Nested doc")
    t.pick("slow.bin")
    t.key("d")
    t.see("Downloading slow.bin · 175 KB")
    assert [n for n in t.saved() if n.endswith(".part")], "expected a part file while downloading"
    t.key("Escape")
    t.see("Nested doc")
    t.key("k", "k")
    assert "hugechunks.bin" in t.selected(), "keyboard blocked by a download"
    t.key("q")
    t.see("EXITED", 1.5)
    assert t.saved() == {}, f"quit left {list(t.saved())}"


@check
def attachments_download_through_the_api_host(t, api):
    t.project(1)
    t.pick("Root doc 01")
    t.see("[Attachment: map.png]")
    t.key("d")
    t.see("Download File")
    t.key("j", "Enter")
    t.see("Saved map.png")
    assert t.saved() == {"map.png": BLOB}
    assert "/blobs/k2/download/map.png" in api.gets, "storage link was not moved to the API host"
    assert api.download_auth == ["Bearer fake"] and Storage.log == [("map.png", None)], (api.download_auth, Storage.log)


@check
def docs_trash_and_undo(t, api):
    t.project(1)
    t.pick("Root doc 07")
    t.key("D")
    t.see("Trashed Root doc 07")
    t.key("Escape")
    t.see("Root doc 08")
    assert "Root doc 07" not in t.selected() and "◦ Root doc 07" not in t.screen()
    t.key("u")
    t.see("Restored Root doc 07")
    assert "Root doc 07" in t.selected(), t.selected()
    time.sleep(0.4)
    assert [w[:2] for w in api.writes] == [("PUT", "/recordings/407/status/trashed.json"), ("PUT", "/recordings/407/status/active.json")], api.writes
    # Nested folder, refused by the server: the doc comes back
    t.key("g", "/", "C-u")
    t.type("Strategy")
    t.key("Enter", "Enter")
    t.see("Nested doc")
    api.wfail = True
    t.key("D")
    t.see("Could not trash Nested doc", 2.5)
    assert "Nested doc" in t.selected(), t.selected()


@check
def email_forwards_are_readable_and_read_only(t, api):
    t.project()
    t.key("[", "[")
    t.see("Logo feedback")
    for s in ["Vendor quote", "From Bob Builder", "1 reply", "pop", "Replies (1)", "More rainbow, please"]:
        t.see(s)
    assert "/recordings/960/comments.json" not in api.gets, "forwards have no comments endpoint"
    t.key("c")
    t.see("read-only in the API")
    t.key("4", "c")
    t.see("read-only in the API")
    t.key("d")
    t.see("Saved logo.png")
    assert t.saved() == {"logo.png": BLOB} and not api.writes, api.writes


@check
def forwards_fall_back_to_the_inbox_route(t, api):
    api.routes["/inboxes/95/forwards.json"] = api.routes.pop("/inboxes/95/inbox_forwards.json")
    api.missing.add("/inboxes/95/inbox_forwards.json")
    t.project()
    t.key("[", "[")
    t.see("Vendor quote")


@check
def forwards_and_doors_sync_alongside_todos(t, api):
    t.see("Task 00")
    t.wait("Syncing", gone=True)
    api.delay = 0.15
    api.gets.clear()
    t.project()
    # To-dos need a second round trip. The new fetches must not wait for the first.
    second = api.gets.index("/todolists/20/todos.json")
    for p in ["/buckets/100/dock/doors.json", "/inboxes/95/inbox_forwards.json"]:
        assert api.gets.index(p) < second, f"{p} waited for to-dos: {api.gets}"


@check
def chat_is_chronological(t, api):
    t.project(3)
    t.see("chat line 29")
    s = t.screen()
    assert "chat line 00" not in s and s.index("chat line 28") < s.index("chat line 29"), "chat order wrong"
    t.key(*["k"] * 60, pause=0.02)
    t.see("chat line 00")


@check
def moved_card_keeps_selection(t, api):
    t.project(4)
    t.see("Card 00")
    t.key("L")
    time.sleep(0.5)
    assert api.writes and api.writes[0][1] == "/card_tables/cards/600/moves.json"
    assert "Card 00" in t.selected(), f"selection left the moved card: {t.selected()}"


@check
def card_assignment_completes_by_moving(t, api):
    t.see("Task 00")
    t.key("/")
    t.type("Shauna")
    t.key("Enter")
    t.see("Card body 2000")
    t.key("Space")
    t.see("Completed")
    t.key("u")
    t.see("Reopened")
    time.sleep(0.4)
    moves = [(w[1], w[2].get("column_id")) for w in api.writes]
    assert moves == [("/card_tables/cards/2000/moves.json", 63), ("/card_tables/cards/2000/moves.json", 61)], moves


@check
def card_todo_completeness_flows(t, api):
    t.project()
    t.see("Direct todo")
    for _ in range(8):
        if "Direct todo" in t.selected():
            break
        t.key("j")
    assert "Direct todo" in t.selected(), f"expected Direct todo selected: {t.selected()}"
    t.key("4")
    t.see("Draft outline")
    t.key("2")
    t.key("3")
    t.key("4")
    t.see("Draft outline")
    t.key("1")
    t.see("Completed step")
    end = time.time() + 3
    while time.time() < end and not any(p == "/subtasks/3301/completion.json" for _, p, _ in api.writes):
        time.sleep(0.05)
    assert any(m == "POST" and p == "/subtasks/3301/completion.json" for m, p, _ in api.writes), api.writes
    t.key("a")
    t.type("New todo step")
    t.key("Enter")
    end = time.time() + 3
    while time.time() < end and not any(p == "/recordings/3002/subtasks.json" for _, p, _ in api.writes):
        time.sleep(0.05)
    assert any(p == "/recordings/3002/subtasks.json" for _, p, _ in api.writes), api.writes
    t.key("Escape")
    t.key("C")
    t.see("Finished launch todo")
    t.see("Finished grouped todo")
    t.key("C")
    t.key("]")
    t.key("]")
    t.key("]")
    t.key("]")
    t.see("Card 00")
    t.key("w")
    t.see("Held card")
    t.key("w")
    t.see("Card 00")
    api.wfail = True
    t.key("W")
    t.see("failed", 2.5)
    for _ in range(24):
        if "Card 00" in t.selected():
            break
        t.key("j")
    t.see("Card 00")
    assert "Card 00" in t.selected(), f"expected Card 00 restored after hold rollback: {t.selected()}"
    api.wfail = False
    t.key("W")
    time.sleep(0.4)
    assert any(p == "/card_tables/cards/600/moves.json" and w.get("column_id") == 71 for _, p, w in api.writes), api.writes
    t.key("w")
    t.see("Card 00")
    t.key("j")
    time.sleep(0.1)
    assert "Card 00" in t.selected(), f"expected Card 00 selected in on-hold: {t.selected()}"
    api.wfail = True
    t.key("W")
    t.see("failed", 2.5)
    t.see("Card 00")
    t.key("j")
    assert "Card 00" in t.selected(), f"expected Card 00 still selected after hold rollback: {t.selected()}"
    api.wfail = False
    t.key("W")
    time.sleep(0.3)
    t.key("w")
    t.key("g")
    for _ in range(24):
        if "Card 00" in t.selected():
            break
        t.key("j")
    t.see("Card 00")
    assert "Card 00" in t.selected(), f"expected Card 00 selected after leaving on-hold: {t.selected()}"
    t.key("Space")
    t.see("Completed")
    t.key("u")
    t.see("Reopened")
    time.sleep(0.4)
    assert any(p == "/card_tables/cards/600/moves.json" and w.get("column_id") == 63 for _, p, w in api.writes), api.writes
    t.key("l")
    t.key("l")
    t.see("Already done")
    t.key("Space")
    t.see("Reopened")
    time.sleep(0.4)
    reopen = [w.get("column_id") for _, p, w in api.writes if p == "/card_tables/cards/680/moves.json"]
    assert reopen and reopen[-1] != 63, reopen
    t.key("h")
    t.key("h")
    t.key("g")
    for _ in range(24):
        if "Card 00" in t.selected():
            break
        t.key("j")
    assert "Card 00" in t.selected(), f"expected Card 00 selected before details: {t.selected()}"
    t.key("4")
    t.see("Card step")
    t.key("1")
    end = time.time() + 3
    while time.time() < end and not any(p == "/card_tables/steps/6100/completions.json" for _, p, _ in api.writes):
        time.sleep(0.05)
    assert any(p == "/card_tables/steps/6100/completions.json" for _, p, _ in api.writes), api.writes
    t.key("Escape")
    for _ in range(8):
        if "Ops card" in t.screen():
            break
        t.key("]")
    t.see("Ops card")
    t.key("Space")
    t.see("no Done column")
    t.key("[")
    t.key("[")
    t.key("[")
    t.see("Card 00")
    t.key("g")
    for _ in range(24):
        if "Card 00" in t.selected():
            break
        t.key("j")
    api.wfail = True
    t.key("Space")
    t.see("Could not", 2.5)
    api.wfail = False


@check
def bookmarks_toggle_view_and_jump(t, api):
    t.see("Task 00")
    t.key("B")
    t.see("Bookmarked")
    end = time.time() + 3
    while time.time() < end and not any(p.endswith("/bookmark.json") for _, p, _ in api.writes):
        time.sleep(0.05)
    assert any(m == "POST" and p.endswith("/bookmark.json") for m, p, _ in api.writes), api.writes
    t.workspace_row(7)
    t.see("Task 00")
    t.key("Enter")
    t.see("Harbor")


@check
def start_new_ping_from_people_and_pings(t, api):
    t.see("Task 00")
    t.workspace_row(5)
    t.see("Bob Builder")
    if "Ada Tester" in t.selected() or "Ada" in t.selected():
        t.key("j")
    t.key("i")
    t.see("Bob Builder")
    writes_before = len([1 for m, p, _ in api.writes if p.endswith("/circles.json")])
    t.key("Escape")
    t.workspace_row(3)
    t.key("a")
    t.see("Start a Ping")
    t.type("j")
    t.see("j")
    t.key("Escape")
    t.key("a")
    t.see("Start a Ping")
    t.key("Enter")
    t.see("Bob Builder")
    assert len([1 for m, p, _ in api.writes if p.endswith("/circles.json")]) == writes_before, api.writes
    t.key("Escape")
    t.workspace_row(5)
    t.see("Carol Danvers")
    for _ in range(4):
        if "Carol" in t.selected():
            break
        t.key("j")
    t.key("i")
    end = time.time() + 3
    while time.time() < end and not any(m == "POST" and p.endswith("/circles.json") for m, p, _ in api.writes):
        time.sleep(0.05)
    posts = [b for m, p, b in api.writes if m == "POST" and p.endswith("/circles.json")]
    assert posts and posts[-1].get("user_ids") == [3], posts
    t.see("Carol Danvers")


@check
def account_switcher_swaps_live_data(t, api):
    t.see("Task 00")
    t.key("@")
    t.see("Switch account")
    t.see("Northstar")
    t.key("Down")
    t.key("Enter")
    t.see("Northstar only task", 6.0)
    t.see("@Northstar", 3.0)
    assert "Task 00" not in t.screen()
    # Pressing @ again pre-selects Northstar (index 1); Up + Enter switches back to account 1.
    t.key("@")
    t.see("Switch account")
    t.key("Up")
    t.key("Enter")
    t.see("Task 00", 6.0)
    assert "Northstar only task" not in t.screen()


@check
def account_switcher_nonblocking_and_refresh_error(t, api):
    t.see("Task 00")
    t.wait("Syncing", gone=True)
    # Startup background fetch resolves the real account name badge without pressing @.
    t.see("@Harbor", 4.0)
    # Open once to populate cached accounts, then close.
    t.key("@")
    t.see("Northstar")
    t.key("Escape")
    # A later /authorization.json 500 must surface a warning instead of silently reopening stale accounts.
    api.fail = r"authorization\.json"
    t.key("@")
    t.see("Northstar")
    t.see("Refresh failed", 4.0)
    api.fail = ""
    t.key("Escape")
    # A slow /authorization.json must NOT freeze the UI event loop: Esc and ? respond immediately.
    api.delay = 2.0
    t0 = time.time()
    t.key("@")
    t.see("Switch account", 1.0)
    t.key("Escape")
    t.key("?")
    t.see("Keyboard Reference", 1.2)
    elapsed = time.time() - t0
    assert elapsed < 1.5, f"@ blocked the UI thread for {elapsed:.2f}s while /authorization.json was delayed"
    api.delay = 0


@check
def bookmark_http_500_rolls_back(t, api):
    t.see("Task 00")
    api.wfail = True
    t.key("B")
    t.see("Could not bookmark", 3.0)
    api.wfail = False
    t.workspace_row(7)
    t.see("0 items")
    assert "Task 00" not in t.selected()


@check
def osc52_yank_emits_sequence(t, api):
    t.see("Task 00")
    log = tempfile.mktemp(prefix="osc52_")
    t.tm("pipe-pane", "-t", "s", "-o", f"cat >> {shlex.quote(log)}")
    t.key("y")
    t.see("Copied URL to clipboard")
    time.sleep(0.25)
    raw = open(log, "rb").read() if os.path.exists(log) else b""
    blob = raw + t.ansi().encode("utf-8", "replace")
    assert b"]52;c;" in blob, blob[:400]
    if os.path.exists(log):
        os.remove(log)


@check
def read_only_blocks_bookmark_and_ping_but_allows_yank(t, api):
    t.tm("kill-server")
    home = tempfile.mkdtemp(prefix="bcflow_ro_")
    os.mkdir(f"{home}/bin")
    ro = Tui(api, home, extra_args="--read-only")
    try:
        ro.see("Task 00")
        ro.key("B")
        ro.see("Read-only")
        ro.key("y")
        ro.see("Copied URL to clipboard")
        ro.workspace_row(3)
        ro.key("a")
        ro.see("Read-only")
        assert not any(p.endswith("/bookmark.json") or p.endswith("/circles.json") for _, p, _ in api.writes), api.writes
    finally:
        ro.tm("kill-server")
        shutil.rmtree(home, ignore_errors=True)


@check
def help_fits(t, api):
    t.see("Task 00")
    t.key("?")
    t.see("Keyboard Reference")
    scr = t.screen()
    assert "Quit" in scr, "help overlay clips its last row"
    # Verify modal stays front-most on z-axis: panel [3]'s right-border scrollbar must not slice through Help text!
    assert "Complete/reopen to-do or card" in scr, "panel chrome bled over Help modal"
    assert "Move list, Card cols, or Calendar days" in scr, "panel scrollbar sliced through Help modal"


@check
def lazygit_panels_focus_and_zoom(t, api):
    t.see("Task 00")
    scr = t.screen()
    for lbl in ["[1]─Workspace", "[2]─Projects", "[3]─Tasks", "[4]─Details"]:
        assert lbl in scr, f"missing LazyGit panel frame {lbl!r}"
    t.key("+")
    t.see("Half ·")
    assert "[1]─Workspace" not in t.screen(), "Half zoom should hide left column"
    t.key("+")
    t.see("Full ·")
    assert "[4]─Details" not in t.screen(), "Full zoom should expand focused panel"
    t.key("_", "_")
    t.see("[1]─Workspace")
    t.see("[4]─Details")


@check
def nonblocking_async_writes_and_rollback(t, api):
    t.see("Task 00")
    api.wdelay = 0.8
    t0 = time.time()
    t.key("Space", pause=0.04)
    # Must respond to keyboard navigation immediately while the 0.8s write is in flight
    t.key("j", "j", "j", pause=0.04)
    elapsed = time.time() - t0
    assert elapsed < 0.6, f"UI blocked during async write ({elapsed:.2f}s)"
    # Task 00 optimistically moved to Done immediately, so j/j/j lands on Task 04 without waiting!
    assert "Task 04" in t.selected(), f"keyboard frozen or optimistic move missed during write: {t.selected()}"
    # Wait for first write to land
    end = time.time() + 3.0
    while len(api.writes) < 1 and time.time() < end:
        time.sleep(0.05)
    assert len(api.writes) == 1, "async write never reached server"
    # Now trigger HTTP 500 write and verify rollback + error toast
    api.wdelay = 0
    api.wfail = True
    t.key("Space")
    t.see("Could not", 2.5)


@check
def checkins_pings_activity_people_and_boosts(t, api):
    t.see("Task 00")
    # Boost Task 00 via 'b' -> '1'
    t.key("b", "1")
    time.sleep(0.4)
    assert any("/boosts.json" in w[1] for w in api.writes), f"boost not sent: {api.writes}"
    # Calendar (row 2): Month grid (Today Standup + Details), Agenda tab (Breakfast), and inline create
    t.workspace_row(2)
    t.see("Su")
    t.see("Today Standup")
    t.see("Participants:")
    t.see("Join meeting")
    t.key("]")
    t.see("Breakfast")
    t.key("a")
    t.type("Sprint Retro | 14:00-15:00")
    t.key("Enter")
    t.see("Added event")
    assert any("/schedules/50/entries.json" in w[1] for w in api.writes), f"schedule create not sent: {api.writes}"
    # Pings
    t.workspace_row(3)
    t.see("Bob Builder")
    t.see("Hey Ada ping hello")
    # Activity
    t.workspace_row(4)
    t.see("Launch checklist")
    # People
    t.workspace_row(5)
    t.see("Ada Tester")
    # Check-ins (tab 5 in Harbor)
    t.workspace_row(0)
    t.project(5)
    t.see("What did you ship today?")
    t.see("Shipped Lazycamp")


@check
def universal_slash_search_in_documents_and_panes(t, api):
    # Open Harbor -> Docs (tab 1), select Root doc 00 (index 1, after Strategy/ folder)
    t.project(1)
    t.see("Root doc 00")
    t.key("j")
    t.see("First needle appears here.")
    # Focus [4] Details and '/' search inside the document
    t.key("4", "/")
    t.type("needle")
    t.see("1/2")
    t.key("Enter", "n")
    t.see("Second needle sits at the bottom.")
    t.see("2/2")
    t.key("N")
    t.see("First needle appears here.")
    # Esc clears detail search, second Esc returns to [3] Main
    t.key("Escape", "Escape")
    # '/' search in Card Table (tab 4 -> 3 tabs from Docs)
    t.key("Tab", "Tab", "Tab")
    t.see("Card 00")
    t.key("/")
    t.type("Existing")
    t.key("Enter")
    t.see("Existing card")
    t.key("Escape")
    # '/' search in Campfire (tab 3 -> '[' from Card Table)
    t.key("[")
    t.see("chat line 29")
    t.key("/")
    t.type("line 05")
    t.key("Enter")
    t.see("chat line 05")
    t.key("Escape")
    # '/' search in [2] Projects sidebar
    t.key("2", "/")
    t.type("Harb")
    t.see("Harbor")
    t.key("Escape")


@check
def edit_due_assign_trash_and_undo(t, api):
    t.see("Task 00")
    t.wait("Syncing", gone=True)
    # 1. Edit Task 00 title inline via 'e'
    t.key("e")
    t.type(" renamed")
    t.key("Enter")
    t.see("Task 00 renamed")
    end = time.time() + 3.0
    while not any(w[0] == "PUT" and w[1] == "/todos/1000.json" for w in api.writes) and time.time() < end:
        time.sleep(0.05)
    assert any(w[0] == "PUT" and w[1] == "/todos/1000.json" and w[2].get("content") == "Task 00 renamed" for w in api.writes), api.writes

    # 2. Quick due-date shorthand via 'd' -> clear + 'tmrw'
    t.key("d")
    t.key("C-u")
    t.type("tmrw")
    t.key("Enter")
    t.see("Tmrw")
    end = time.time() + 3.0
    while not any(w[0] == "PUT" and w[1] == "/todos/1000.json" and w[2].get("due_on") == day(1) for w in api.writes) and time.time() < end:
        time.sleep(0.05)
    assert any(w[0] == "PUT" and w[1] == "/todos/1000.json" and w[2].get("due_on") == day(1) for w in api.writes), api.writes

    # 3. Cold-start Assignments assignee picker preserves BOTH Ada (1) and Bob (2) and sends notify=true
    t.key("A")
    t.see("Assignees (2 selected)")
    t.key("Enter")
    t.see("Assigned")
    end = time.time() + 3.0
    while not any(w[0] == "PUT" and w[1] == "/todos/1000.json" and w[2].get("assignee_ids") == [1, 2] and w[2].get("notify") is True for w in api.writes) and time.time() < end:
        time.sleep(0.05)
    assert any(w[0] == "PUT" and w[1] == "/todos/1000.json" and w[2].get("assignee_ids") == [1, 2] and w[2].get("notify") is True for w in api.writes), api.writes

    # 4. Trash via 'D' + Undo restore via 'u'
    t.key("D")
    t.see("Trashed")
    assert "Task 00 renamed" not in t.selected()
    end = time.time() + 3.0
    while not any(w[0] == "PUT" and w[1] == "/recordings/1000/status/trashed.json" for w in api.writes) and time.time() < end:
        time.sleep(0.05)
    assert any(w[0] == "PUT" and w[1] == "/recordings/1000/status/trashed.json" for w in api.writes), api.writes

    t.key("u")
    t.see("Restored")
    t.see("Task 00 renamed")
    end = time.time() + 3.0
    while not any(w[0] == "PUT" and w[1] == "/recordings/1000/status/active.json" for w in api.writes) and time.time() < end:
        time.sleep(0.05)
    assert any(w[0] == "PUT" and w[1] == "/recordings/1000/status/active.json" for w in api.writes), api.writes

    # 4b. HTTP 500 write rollback on edit (restores draft & original title) and trash (restores item)
    api.wfail = True
    t.key("e")
    t.type(" doomed")
    t.key("Enter")
    t.see("Could not update to-do", 2.5)
    t.key("Escape")
    t.see("Task 00 renamed")
    assert "doomed" not in t.screen(), "rolled-back title suffix remained on screen"
    t.key("D")
    t.see("Could not trash", 2.5)
    t.see("Task 00 renamed")
    api.wfail = False

    # 5. Edit Card 00 title and clear due date in Harbor -> Card Table (tab 4)
    t.project(4)
    t.see("Card 00")
    t.key("e")
    t.type(" edited")
    t.key("Enter")
    t.see("Card 00 edited")
    t.key("d")
    t.key("C-u")
    t.type("clear")
    t.key("Enter")
    t.see("Cleared due date")
    end = time.time() + 3.0
    while not any(w[0] == "PUT" and w[1] == "/card_tables/cards/600.json" and "due_on" in w[2] and w[2]["due_on"] is None for w in api.writes) and time.time() < end:
        time.sleep(0.05)
    assert any(w[0] == "PUT" and w[1] == "/card_tables/cards/600.json" and "due_on" in w[2] and w[2]["due_on"] is None for w in api.writes), api.writes


@check
def global_search_and_jump_to_context(t, api):
    t.see("Task 00")
    t.wait("Syncing", gone=True)
    # 1. First-open nested Document jump (Harbor not loaded yet!): Ctrl+K -> "strategy" -> Enter
    #    Verifies plain_text_content <em> stripping, nested folder open, AND background project sync (Esc up sees Strategy/ & Root doc 00!)
    t.key("C-k")
    t.type("strategy")
    t.key("Enter")
    t.see("Nested doc")
    t.see("Doc body 499")
    assert "/search.json" in api.gets, f"expected /search.json call: {api.gets}"
    t.key("Enter")
    t.see("Docs › Strategy")
    t.see("Nested doc")
    assert "Nested doc" in t.selected(), f"expected Nested doc selected after nested folder jump: {t.selected()}"
    t.wait("Syncing", gone=True)
    t.key("Escape")
    t.see("Strategy/")
    t.see("Root doc 00")

    # 2. Press 'S', search "Existing", switch type tab to Cards (All -> To-dos -> Cards), jump to Doing -> Existing card
    t.key("S")
    t.key("C-u")
    t.type("Existing")
    t.key("Enter")
    t.see("Existing card")
    t.see("[Card]")
    t.key("]", "]")
    t.see("Existing card")
    t.see("Card body 650")
    t.key("Enter")
    t.see("Doing")
    t.see("Existing card")
    assert "Existing card" in t.selected(), f"expected Existing card selected after jump: {t.selected()}"

    # 3. Kanban::Step search hit jumps cleanly to its parent todo (Direct todo, NOT Loose todo)
    t.key("C-k")
    t.type("Sub-step")
    t.key("Enter")
    t.see("Step inside direct")
    t.key("Enter")
    t.see("Direct todo")
    assert "Direct todo" in t.selected(), f"expected parent Direct todo selected for Kanban::Step: {t.selected()}"

    # 4. Jump-to-context ('f') from Activity uses recording URL id (3002 -> Direct todo, NOT event id 850 -> Loose todo)
    t.workspace_row(4)
    t.see("Launch checklist")
    t.key("f")
    t.see("Direct todo")
    assert "Direct todo" in t.selected(), f"expected Direct todo selected after Activity jump: {t.selected()}"


@check
def main_g_and_G_jump_tasks_and_docs(t, api):
    t.see("Task 00")
    t.wait("Syncing", gone=True)
    t.project()
    t.see("Direct todo")
    t.key("G")
    last = t.selected()
    t.key("g")
    assert "Direct todo" in t.selected() or "Loose todo" in t.selected() or "Grouped todo" in t.selected(), t.selected()
    first = t.selected()
    assert first != last, f"G then g did not move Tasks selection: {first!r} vs {last!r}"
    t.key("G")
    assert t.selected() == last, f"G did not return to last Task: {t.selected()!r} vs {last!r}"
    t.key("]")
    t.see("Root doc 00")
    t.key("G")
    assert "Root doc 39" in t.selected(), f"G did not select last Doc: {t.selected()}"
    t.key("g")
    assert "Strategy" in t.selected() or "Root doc 00" in t.selected(), f"g did not select first Docs row: {t.selected()}"


@check
def bookmarked_document_shows_fetched_body(t, api):
    api.bookmarks = [{
        "id": 9001, "created_at": "2026-02-01T00:00:00Z", "updated_at": "2026-02-01T00:00:00Z",
        "recording": {"id": 499, "title": "Nested doc", "type": "Document", "bucket": BUCKET,
                      "parent": {"id": 41, "title": "Strategy", "type": "Vault"},
                      "app_url": f"{APP}/documents/499"},
    }]
    t.see("Task 00")
    t.wait("Syncing", gone=True)
    t.key("R")
    t.wait("Syncing", gone=True)
    t.workspace_row(7)
    t.see("Nested doc")
    t.wait("Syncing", gone=True)
    t.see("Doc body 499", 6.0)
    assert "No description." not in t.screen(), t.screen()
    assert "/documents/499.json" in api.gets, api.gets


@check
def notification_f_opens_nested_document_folder(t, api):
    api.routes["/my/readings.json"] = {
        "unreads": [{
            "id": 77, "title": "Nested doc", "type": "Document", "section": "inbox", "bucket_name": "Harbor",
            "creator": BOB, "unread_count": 1, "readable_sgid": "sgid77", "content_excerpt": "Deep strategy note",
            "created_at": "2026-01-10T03:00:00Z", "updated_at": "2026-01-10T03:00:00Z",
            "app_url": f"{APP}/documents/499",
        }],
        "reads": [], "memories": [], "bubble_ups": [], "bubble_ups_count": 0, "scheduled_bubble_ups": [],
    }
    t.see("Task 00")
    t.wait("Syncing", gone=True)
    t.key("R")
    t.wait("Syncing", gone=True)
    t.workspace_row(1)
    t.see("Nested doc")
    t.key("f")
    t.see("Docs › Strategy", 6.0)
    t.see("Nested doc")
    assert "Nested doc" in t.selected(), f"expected Nested doc selected after notification jump: {t.selected()}"
    t.key("Escape")
    t.see("Strategy/")
    t.see("Root doc 00")
    assert "/documents/499.json" in api.gets, api.gets


def run_custom_env_checks(api):
    """Checks that need custom startup env (poll timer, Omarchy theme hot-reload, >10 page pagination)."""
    failed = 0
    ran = 0

    def run_one(name, fn):
        nonlocal failed, ran
        if ONLY not in name:
            return
        ran += 1
        api.reset()
        home = tempfile.mkdtemp(prefix="bcflow_")
        os.mkdir(f"{home}/bin")
        t = None
        try:
            t = fn(home)
            print(f"PASS {name}", flush=True)
        except (AssertionError, ValueError) as e:
            failed += 1
            print(f"FAIL {name}: {e}", flush=True)
            if ONLY and t is not None:
                print(t.screen())
        finally:
            if t is not None:
                t.tm("kill-server")
            shutil.rmtree(home, ignore_errors=True)

    def auto_background_poll_timer(home):
        t = Tui(api, home, extra_env={"LAZYCAMP_POLL_SECONDS": "1"})
        t.see("Task 00")
        t.wait("Syncing", gone=True)
        api.routes["/my/assignments.json"]["non_priorities"] = [
            todo(1999, "Auto-polled task 99", due=day(-1))
        ] + list(ASSIGN)
        t.see("Auto-polled task 99", timeout=4.5)
        return t

    def omarchy_live_theme_hot_reload(home):
        tdir = f"{home}/state/omarchy/current/theme"
        os.makedirs(tdir, exist_ok=True)
        with open(f"{tdir}/colors.toml", "w") as fh:
            fh.write('mode = "dark"\nbackground = "#060f12"\nforeground = "#a9c0bf"\naccent = "#7fc9c4"\nselection = "#17333a"\n')
        with open(f"{home}/state/omarchy/current/theme.generation", "w") as fh:
            fh.write("gen-dark-1\n")
        t = Tui(api, home)
        t.see("Task 00")
        assert "48;2;6;15;18" in t.ansi(), "did not pick up Omarchy Periphery dark background #060f12"
        with open(f"{tdir}/colors.toml", "w") as fh:
            fh.write('mode = "light"\nbackground = "#eff1f5"\nforeground = "#4c4f69"\naccent = "#1e66f5"\nselection = "#ccd0da"\n')
        with open(f"{home}/state/omarchy/current/theme.generation", "w") as fh:
            fh.write("gen-light-2\n")
        end = time.time() + 3.0
        ok = False
        while time.time() < end:
            if "48;2;239;241;245" in t.ansi():
                ok = True
                break
            time.sleep(0.1)
        assert ok, "did not hot-reload Omarchy light theme background #eff1f5"
        return t

    def pagination_past_ten_pages(home):
        api.paginate_pages = 12
        t = Tui(api, home)
        t.see("Task 00")
        t.key("C-k")
        t.type("Harbor")
        t.key("Enter")
        t.see("Page 01 todo", timeout=4.0)
        t.wait("Syncing", gone=True)
        t.key("G")
        t.see("Page 12 todo", timeout=3.0)
        return t

    def external_links_open_in_browser(home):
        opened_log = f"{home}/opened.txt"
        xdg = f"{home}/bin/xdg-open"
        with open(xdg, "w") as fh:
            fh.write(f"#!/bin/sh\necho \"$1\" >> {shlex.quote(opened_log)}\nexit 0\n")
        os.chmod(xdg, 0o755)
        t = Tui(api, home)
        t.see("Zone of genius")
        t.see("Open in Basecamp")

        def read_urls():
            return open(opened_log).read().splitlines() if os.path.exists(opened_log) else []

        def wait_count(n, timeout=2.5):
            end = time.time() + timeout
            while time.time() < end:
                if len(read_urls()) >= n:
                    return True
                time.sleep(0.05)
            return False

        def click_text(needle):
            lines = t.screen().splitlines()
            for r, line in enumerate(lines):
                c = line.find(needle)
                if c >= 0:
                    seq = f"\x1b[<0;{c + 2};{r + 1}M\x1b[<0;{c + 2};{r + 1}m"
                    hex_bytes = [f"{b:02x}" for b in seq.encode()]
                    t.tm("send-keys", "-t", "s", "-H", *hex_bytes)
                    return
            raise AssertionError(f"could not locate {needle!r} on screen")

        # 1. 'o' opens Basecamp app_url
        t.key("o")
        assert wait_count(1), f"'o' did not launch browser: {read_urls()}"
        assert read_urls()[0] == f"{APP}/todos/1000", read_urls()

        # 2. 'O' opens external link from Details body
        t.key("O")
        assert wait_count(2), f"'O' did not launch external link: {read_urls()}"
        assert read_urls()[1] == "https://example.com/ext/1000", read_urls()

        # 3. Mouse click on rendered external link opens external URL
        click_text("Zone of genius")
        assert wait_count(3), f"click on external link did not open browser: {read_urls()}"
        assert read_urls()[2] == "https://example.com/ext/1000", read_urls()

        # 4. Mouse click on 'Open in Basecamp' opens Basecamp URL
        click_text("Open in Basecamp")
        assert wait_count(4), f"click on Open in Basecamp did not open browser: {read_urls()}"
        assert read_urls()[3] == f"{APP}/todos/1000", read_urls()

        # 5. Doors: Enter and 'o' open the destination, not Basecamp's redirector
        t.project()
        t.key("[")
        t.see("Brand kit")
        t.see("https://www.figma.com/file/abc")
        t.key("Enter")
        assert wait_count(5), f"Enter on a Door did not launch browser: {read_urls()}"
        t.key("o")
        assert wait_count(6), f"'o' on a Door did not launch browser: {read_urls()}"
        assert read_urls()[4:] == ["https://www.figma.com/file/abc"] * 2, read_urls()

        # 6. Help uses '[ ]' instead of ambiguous '[ / ]'
        t.key("?")
        t.see("Keyboard Reference")
        assert "[ / ]" not in t.screen(), "ambiguous '[ / ]' still present in Help"
        return t

    def editor_authoring_and_mentions(home):
        ed_log = f"{home}/editor.log"
        ed_mode = f"{home}/editor_mode.txt"
        ed_script = f"{home}/bin/fake-editor"
        with open(ed_script, "w") as fh:
            fh.write(
                "#!/bin/sh\n"
                f"MODE=$(cat {shlex.quote(ed_mode)} 2>/dev/null || echo comment)\n"
                f"PERM=$(stat -c '%a' \"$1\" 2>/dev/null || stat -f '%Lp' \"$1\")\n"
                f"printf 'RUN:%s:%s:%s\\n' \"$MODE\" \"$PERM\" \"$1\" >> {shlex.quote(ed_log)}\n"
                "case \"$MODE\" in\n"
                "  comment)\n"
                "    printf '# Launch Check\\n\\n- Ping @Bob Builder\\n- Ready!\\n' > \"$1\"\n"
                "    ;;\n"
                "  faildraft)\n"
                "    printf 'Line one\\n\\nLine two for @Ada Tester\\n' > \"$1\"\n"
                "    ;;\n"
                "  verify_seed)\n"
                f"    cp \"$1\" {shlex.quote(home + '/reopened_seed.md')}\n"
                "    touch \"$1\"\n"
                "    ;;\n"
                "  exit1_keep)\n"
                "    printf 'KEEP THIS DRAFT LINE\\n' > \"$1\"\n"
                "    exit 1\n"
                "    ;;\n"
                "  quit_nosave)\n"
                "    exit 0\n"
                "    ;;\n"
                "  newdoc)\n"
                "    printf 'Title: Ops Guide\\n\\n# Steps\\n\\n- Check with @Bob Builder\\n' > \"$1\"\n"
                "    ;;\n"
                "esac\n"
                "exit 0\n"
            )
        os.chmod(ed_script, 0o755)
        with open(ed_mode, "w") as fh:
            fh.write("comment")

        # 1. --read-only blocks Ctrl+E BEFORE opening $VISUAL or creating any draft file
        ro_t = Tui(api, home, extra_env={"VISUAL": ed_script}, extra_args="--read-only")
        try:
            ro_t.see("Task 00")
            ro_t.wait("Syncing", gone=True)
            ro_t.key("C-e")
            ro_t.see("Read-only mode")
            assert not os.path.exists(ed_log), "editor must not run in --read-only mode"
            assert not api.writes, f"expected zero writes in --read-only mode: {api.writes}"
        finally:
            ro_t.tm("kill-server")

        # 2. Live write session: @mention Tab completion + UTF-8 @José + Ctrl+E $EDITOR + 0600 file + exit 1 keep + :q no-post + HTTP 500 recovery + Docs
        t = Tui(api, home, extra_env={"VISUAL": ed_script})
        t.see("Task 00")
        t.wait("Syncing", gone=True)

        # 2a. Inline @Name Tab completion + UTF-8 @José safety (no trap!) -> expands <bc-attachment sgid="sgid-bob">
        t.key("c")
        t.type("Ping @Bo")
        t.see("Bob Builder")
        t.key("Tab")
        t.type("and @José please review")
        t.key("Enter")
        end = time.time() + 4.0
        while time.time() < end and not any(p == "/recordings/1000/comments.json" for _, p, _ in api.writes):
            time.sleep(0.05)
        c1 = [b for m, p, b in api.writes if m == "POST" and p == "/recordings/1000/comments.json"]
        assert c1 and '<bc-attachment sgid="sgid-bob"></bc-attachment>' in c1[-1].get("content", "") and "@José" in c1[-1].get("content", ""), f"bad mention/utf8 comment: {c1}"

        # 2b. Direct Ctrl+E opens $VISUAL on 0600 temp file, converts Markdown + @mentions, deletes temp file, and repaints cleanly
        api.writes.clear()
        t.key("C-e")
        end = time.time() + 4.0
        while time.time() < end and not any(p == "/recordings/1000/comments.json" for _, p, _ in api.writes):
            time.sleep(0.05)
        t.see("Task 00")
        log_lines = open(ed_log).read().splitlines()
        assert log_lines and log_lines[0].startswith("RUN:comment:600:"), f"expected 0600 temp file: {log_lines}"
        tmp_used = log_lines[0].split(":", 3)[3]
        assert not os.path.exists(tmp_used), f"temp draft file was not deleted: {tmp_used}"
        c2 = [b for m, p, b in api.writes if m == "POST" and p == "/recordings/1000/comments.json"]
        assert c2, f"expected comment POST after Ctrl+E: {api.writes}"
        h2 = c2[-1].get("content", "")
        assert "<h1>Launch Check</h1>" in h2 and '<bc-attachment sgid="sgid-bob"></bc-attachment>' in h2, f"bad editor HTML: {h2}"

        # 2c. Quitting editor without saving (:q / untouched mtime) from inline compose does NOT surprise-post
        api.writes.clear()
        with open(ed_mode, "w") as fh:
            fh.write("quit_nosave")
        t.key("c")
        t.type("half a thought")
        t.key("C-e")
        t.see("closed without saving")
        time.sleep(0.25)
        assert not api.writes, f":q without saving must not post: {api.writes}"
        t.key("Escape")

        # 2d. Non-zero editor exit (exit 1) preserves written draft so next Ctrl+E reopens it
        api.writes.clear()
        with open(ed_mode, "w") as fh:
            fh.write("exit1_keep")
        t.key("C-e")
        t.see("status 1")
        with open(ed_mode, "w") as fh:
            fh.write("verify_seed")
        t.key("C-e")
        end = time.time() + 4.0
        while time.time() < end and not any(p == "/recordings/1000/comments.json" for _, p, _ in api.writes):
            time.sleep(0.05)
        assert "KEEP THIS DRAFT LINE" in open(f"{home}/reopened_seed.md").read(), "non-zero exit dropped draft"

        # 2e. Failed multi-line submission preserves full multi-line draft when reopened via Ctrl+E
        api.writes.clear()
        api.wfail = True
        with open(ed_mode, "w") as fh:
            fh.write("faildraft")
        t.key("C-e")
        t.see("Ctrl+E to reopen")
        api.wfail = False
        api.writes.clear()
        with open(ed_mode, "w") as fh:
            fh.write("verify_seed")
        t.key("C-e")
        end = time.time() + 4.0
        while time.time() < end and not any(p == "/recordings/1000/comments.json" for _, p, _ in api.writes):
            time.sleep(0.05)
        reopened = open(f"{home}/reopened_seed.md").read()
        assert "Line one\n\nLine two for @Ada Tester" in reopened, f"multi-line draft lost newlines: {reopened!r}"
        c3 = [b for m, p, b in api.writes if m == "POST" and p == "/recordings/1000/comments.json"]
        assert c3 and '<bc-attachment sgid="sgid-ada"></bc-attachment>' in c3[-1].get("content", ""), f"retry failed: {c3}"

        # 2f. Docs creation via 'a' -> Ctrl+E creates active Basecamp document with Markdown + @mention
        api.writes.clear()
        with open(ed_mode, "w") as fh:
            fh.write("newdoc")
        t.key("C-k")
        t.type("Harbor")
        t.key("Enter")
        t.see("Direct todo")
        t.wait("Syncing", gone=True)
        for _ in range(8):
            if "Root doc 00" in t.screen():
                break
            t.key("]")
            time.sleep(0.1)
        t.see("Root doc 00")
        t.key("a")
        t.key("C-e")
        end = time.time() + 4.0
        while time.time() < end and not any(p == "/vaults/40/documents.json" for _, p, _ in api.writes):
            time.sleep(0.05)
        d1 = [b for m, p, b in api.writes if m == "POST" and p == "/vaults/40/documents.json"]
        assert d1 and d1[-1].get("title") == "Ops Guide" and d1[-1].get("status") == "active", f"bad doc POST: {d1}"
        assert "<h1>Steps</h1>" in d1[-1].get("content", "") and '<bc-attachment sgid="sgid-bob"></bc-attachment>' in d1[-1].get("content", ""), f"bad doc HTML: {d1}"
        t.see("Ops Guide")
        return t

    def read_only_blocks_card_todo_writes(home):
        t = Tui(api, home, extra_args="--read-only")
        t.see("Task 00")
        t.wait("Syncing", gone=True)
        t.project(4)
        t.see("Card 00")
        t.key("Space")
        t.see("Read-only")
        t.key("W")
        t.see("Read-only")
        t.key("4")
        t.key("1")
        t.see("Read-only")
        assert not api.writes, api.writes
        return t

    def read_only_stays_visible_during_sync(home):
        t = Tui(api, home, extra_args="--read-only")
        t.see("Task 00")
        t.wait("Syncing", gone=True)
        api.delay = 0.8
        t.key("R")
        t.see("Syncing", 2.0)
        assert "RO" in t.screen(), t.screen()
        t.wait("Syncing", gone=True, timeout=6.0)
        api.delay = 0
        return t

    def unauthenticated_cached_startup_shows_not_signed_in(home):
        t = Tui(api, home)
        t.see("Task 00")
        t.wait("Syncing", gone=True)
        t.key("q")
        time.sleep(0.3)
        t.tm("kill-server")
        t = Tui(api, home, extra_env={"BASECAMP_TOKEN": "", "LAZYCAMP_TOKEN": ""})
        t.see("Task 00", 6.0)
        t.see("Not signed in")
        t.see("cached")
        return t

    def read_only_downloads_to_xdg_dir(home):
        t = Tui(api, home, extra_env={"XDG_DOWNLOAD_DIR": f"{home}/new/inbox"}, extra_args="--read-only")
        t.see("Task 00")
        t.wait("Syncing", gone=True)
        t.project(1)
        t.key("Enter")
        t.see("Nested doc")
        t.pick("report.pdf")
        t.key("d")
        t.see("Saved report.pdf")
        assert t.saved("new/inbox") == {"report.pdf": BLOB} and t.saved() == {}
        assert not api.writes, api.writes
        return t

    def account_name_resolves_and_persists_without_company_fallback(home):
        cfg_dir = f"{home}/config/lazycamp"
        os.makedirs(cfg_dir, exist_ok=True)
        cfg_path = f"{cfg_dir}/config.json"
        with open(cfg_path, "w") as fh:
            json.dump({"account_id": 1, "account_name": "", "api_base_url": api.base}, fh)
        api.routes["/my/profile.json"] = {**ME, "company": {"name": "WrongCo"}}
        t = Tui(api, home, extra_env={"BASECAMP_ACCOUNT_ID": "", "BASECAMP_API_URL": ""})
        t.see("Task 00")
        t.see("@Harbor", 4.0)
        assert "@WrongCo" not in t.screen(), t.screen()
        end = time.time() + 4.0
        saved = {}
        while time.time() < end:
            with open(cfg_path) as fh:
                saved = json.load(fh)
            if saved.get("account_name") == "Harbor":
                break
            time.sleep(0.05)
        assert saved.get("account_name") == "Harbor", f"expected persisted account_name=Harbor, got {saved}"
        assert saved.get("api_base_url") == api.base, f"expected api_base_url preserved, got {saved}"
        return t

    run_one("account_name_resolves_and_persists_without_company_fallback", account_name_resolves_and_persists_without_company_fallback)
    run_one("read_only_stays_visible_during_sync", read_only_stays_visible_during_sync)
    run_one("unauthenticated_cached_startup_shows_not_signed_in", unauthenticated_cached_startup_shows_not_signed_in)
    run_one("read_only_downloads_to_xdg_dir", read_only_downloads_to_xdg_dir)
    run_one("auto_background_poll_timer", auto_background_poll_timer)
    run_one("omarchy_live_theme_hot_reload", omarchy_live_theme_hot_reload)
    run_one("pagination_past_ten_pages", pagination_past_ten_pages)
    run_one("external_links_open_in_browser", external_links_open_in_browser)
    run_one("editor_authoring_and_mentions", editor_authoring_and_mentions)
    run_one("read_only_blocks_card_todo_writes", read_only_blocks_card_todo_writes)
    return failed, ran


def main():
    if not shutil.which("tmux"):
        print("FAIL: tmux not found, so no TUI flow check can run", file=sys.stderr)
        return 1
    api = Api()
    failed = 0
    ran = 0
    for f in CHECKS:
        if ONLY not in f.__name__:
            continue
        ran += 1
        api.reset()
        home = tempfile.mkdtemp(prefix="bcflow_")
        os.mkdir(f"{home}/bin")
        t = Tui(api, home)
        try:
            f(t, api)
            print(f"PASS {f.__name__}", flush=True)
        except (AssertionError, ValueError) as e:
            failed += 1
            print(f"FAIL {f.__name__}: {e}", flush=True)
            if ONLY:
                print(t.screen())
        finally:
            t.tm("kill-server")
            shutil.rmtree(home, ignore_errors=True)
    custom_failed, custom_ran = run_custom_env_checks(api)
    failed += custom_failed
    ran += custom_ran
    if ran == 0:
        print("FAIL: no TUI flow check ran", file=sys.stderr)
        return 1
    print(f"{failed} failed" if failed else "all TUI flow checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
