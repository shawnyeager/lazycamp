#!/usr/bin/env python3
"""Capture sanitized, HiDPI screenshots of the real lazycamp binary across dark & light Omarchy themes."""
import html, http.server, json, os, re, shutil, socketserver, subprocess, tempfile, threading, time, unicodedata
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN = os.path.join(ROOT, "dist/lazycamp-omarchy-linux-x86_64")
OUT_DIR = os.path.join(ROOT, "assets/screenshots")
os.makedirs(OUT_DIR, exist_ok=True)


def release_minor():
    m = re.search(r'version:\s*"(\d+\.\d+)', open(os.path.join(ROOT, "package.blood")).read())
    return f"v{m.group(1)}" if m else "v1.0"


REL = release_minor()

NOW_LOCAL = datetime.now()
NOW_UTC = datetime.now(timezone.utc)
def day(delta): return (NOW_LOCAL + timedelta(days=delta)).strftime("%Y-%m-%d")
def ts(hours_ago): return (NOW_UTC - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")

MAYA = {"id": 1, "name": "Maya Lin", "title": "Staff Engineer", "email_address": "maya@example.com", "company": {"id": 10, "name": "Northstar Studio"}}
ELENA = {"id": 2, "name": "Elena Rostova", "title": "Design Lead", "email_address": "elena@example.com", "company": {"id": 10, "name": "Northstar Studio"}}
DEVON = {"id": 3, "name": "Devon Brooks", "title": "Infrastructure", "email_address": "devon@example.com", "company": {"id": 10, "name": "Northstar Studio"}}
PRIYA = {"id": 4, "name": "Priya Nair", "title": "Product", "email_address": "priya@example.com", "company": {"id": 10, "name": "Northstar Studio"}}

PROJECTS = [
    {
        "id": 1001, "name": "Northstar", "description": "Core v2 launch & onboarding", "status": "active",
        "dock": [
            {"id": 2001, "name": "todoset", "title": "To-dos", "enabled": True},
            {"id": 2002, "name": "kanban_board", "title": "Card Table", "enabled": True},
            {"id": 2003, "name": "message_board", "title": "Message Board", "enabled": True},
            {"id": 2004, "name": "chat", "title": "Campfire", "enabled": True},
            {"id": 2005, "name": "schedule", "title": "Schedule", "enabled": True},
            {"id": 2006, "name": "questionnaire", "title": "Automatic Check-ins", "enabled": True},
            {"id": 2007, "name": "vault", "title": "Docs & Files", "enabled": True},
        ],
    },
    {"id": 1002, "name": "Atlas API", "description": "Partner webhooks & SDK", "status": "active", "dock": [{"id": 2101, "name": "todoset", "title": "To-dos", "enabled": True}]},
    {"id": 1003, "name": "Fieldnotes", "description": "Customer docs & guides", "status": "active", "dock": [{"id": 2201, "name": "todoset", "title": "To-dos", "enabled": True}]},
    {"id": 1004, "name": "Harbor Ops", "description": "Billing & reliability", "status": "active", "dock": [{"id": 2301, "name": "todoset", "title": "To-dos", "enabled": True}]},
]

ASSIGNMENTS = {
    "priorities": [
        {
            "id": 5001, "content": f"Ship {REL} zero-downtime webhook replay", "title": f"Ship {REL} zero-downtime webhook replay",
            "due_on": day(-1), "completed": False, "type": "Todo", "comments_count": 2,
            "app_url": "https://3.basecamp.com/1234567/buckets/1001/todos/5001",
            "bucket": {"id": 1001, "name": "Northstar"}, "parent": {"id": 3001, "title": "Launch Checklist"},
            "assignees": [MAYA],
        },
        {
            "id": 5002, "content": "Review dark & light contrast tokens with design", "title": "Review dark & light contrast tokens with design",
            "due_on": day(0), "completed": False, "type": "Todo", "comments_count": 1,
            "app_url": "https://3.basecamp.com/1234567/buckets/1001/todos/5002",
            "bucket": {"id": 1001, "name": "Northstar"}, "parent": {"id": 3001, "title": "Launch Checklist"},
            "assignees": [MAYA, ELENA],
        },
        {
            "id": 5003, "content": "Audit OAuth PKCE refresh handling on macOS", "title": "Audit OAuth PKCE refresh handling on macOS",
            "due_on": day(0), "completed": False, "type": "Todo", "comments_count": 0,
            "app_url": "https://3.basecamp.com/1234567/buckets/1002/todos/5003",
            "bucket": {"id": 1002, "name": "Atlas API"}, "parent": {"id": 3101, "title": "Auth Hardening"},
            "assignees": [MAYA],
        },
    ],
    "non_priorities": [
        {
            "id": 5004, "content": "Publish partner rate-limit migration guide", "title": "Publish partner rate-limit migration guide",
            "due_on": day(2), "completed": False, "type": "Todo", "comments_count": 1,
            "app_url": "https://3.basecamp.com/1234567/buckets/1003/todos/5004",
            "bucket": {"id": 1003, "name": "Fieldnotes"}, "parent": {"id": 3201, "title": "Docs"},
            "assignees": [MAYA, PRIYA],
        },
        {
            "id": 5005, "content": "Verify Stripe invoice idempotency keys", "title": "Verify Stripe invoice idempotency keys",
            "due_on": day(4), "completed": False, "type": "Todo", "comments_count": 0,
            "app_url": "https://3.basecamp.com/1234567/buckets/1004/todos/5005",
            "bucket": {"id": 1004, "name": "Harbor Ops"}, "parent": {"id": 3301, "title": "Billing"},
            "assignees": [MAYA, DEVON],
        },
        {
            "id": 5006, "content": "Draft Q1 reliability retrospective notes", "title": "Draft Q1 reliability retrospective notes",
            "due_on": day(7), "completed": False, "type": "Todo", "comments_count": 0,
            "app_url": "https://3.basecamp.com/1234567/buckets/1004/todos/5006",
            "bucket": {"id": 1004, "name": "Harbor Ops"}, "parent": {"id": 3301, "title": "Billing"},
            "assignees": [MAYA],
        },
    ],
}

ROUTES = {
    "/authorization.json": {
        "identity": MAYA,
        "accounts": [
            {"id": 1234567, "name": "Northstar Studio", "product": "bc3"},
            {"id": 7654321, "name": "Fieldnotes Labs", "product": "bc3"},
        ],
    },
    "/my/profile.json": MAYA,
    "/projects.json": PROJECTS,
    "/people.json": [MAYA, ELENA, DEVON, PRIYA],
    "/my/assignments.json": ASSIGNMENTS,
    "/my/assignments/completed.json": [],
    "/my/bookmarks.json": [
        {
            "id": 9101, "created_at": ts(4), "updated_at": ts(4),
            "recording": {
                "id": 5001, "title": f"Ship {REL} zero-downtime webhook replay", "type": "Todo",
                "app_url": "https://3.basecamp.com/1234567/buckets/1001/todos/5001",
                "bucket": {"id": 1001, "name": "Northstar"}, "parent": {"id": 3001, "title": "Launch Checklist", "type": "Todolist"},
            },
        },
        {
            "id": 9102, "created_at": ts(8), "updated_at": ts(8),
            "recording": {
                "id": 7801, "title": "Release Runbook", "type": "Document",
                "app_url": "https://3.basecamp.com/1234567/buckets/1001/documents/7801",
                "bucket": {"id": 1001, "name": "Northstar"}, "parent": {"id": 2007, "title": "Docs & Files", "type": "Vault"},
            },
        },
    ],
    "/my/readings.json": {
        "unreads": [
            {"id": 6001, "readable_sgid": "sg1", "title": "Q1 Rollout Milestones", "type": "Message", "bucket_name": "Northstar", "creator": ELENA, "excerpt": "Updated launch dates and QA checklist.", "updated_at": ts(1), "recording_id": 7001},
            {"id": 6002, "readable_sgid": "sg2", "title": "Webhook retry jitter", "type": "Todo", "bucket_name": "Atlas API", "creator": DEVON, "excerpt": "Capped exponential backoff at 30s.", "updated_at": ts(3), "recording_id": 5001},
        ],
        "reads": [],
        "memories": [],
    },
    "/circles.json": [{"id": 8001, "title": "Elena Rostova", "people": [MAYA, ELENA], "lines_url": "/chats/8001/lines.json", "updated_at": ts(2)}],
    "/reports/progress.json": [{"id": 9001, "action": "completed", "target": "Landing page copy", "creator": ELENA, "bucket": {"id": 1001, "name": "Northstar"}, "created_at": ts(2)}],
    "/todos/5001.json": {
        "id": 5001, "content": f"Ship {REL} zero-downtime webhook replay", "due_on": day(-1), "completed": False,
        "assignees": [MAYA], "comments_count": 2,
        "description": "<h2>Rollout Plan</h2><p>Replay failed webhook events with <strong>exponential backoff</strong> and idempotency keys before flipping traffic.</p><blockquote><p>Keep replay throughput under 250 req/s so partner receivers stay healthy.</p></blockquote><ul><li>Verify dead-letter queue drain on staging</li><li>Confirm <code>Retry-After</code> header honoring</li><li>Run 15-minute canary soak test</li></ul>",
    },
    "/recordings/5001/comments.json": [
        {"id": 5101, "content": "<p>Staging replay drained 14,200 events cleanly in <strong>48 seconds</strong> with zero duplicates.</p>", "creator": DEVON, "created_at": ts(5)},
        {"id": 5102, "content": "<p>Looks rock solid — green light to ship once the canary soak finishes!</p>", "creator": ELENA, "created_at": ts(1)},
    ],
    "/recordings/5001/boosts.json": [
        {"id": 1, "content": "🚀", "booster": ELENA},
        {"id": 2, "content": "🔥", "booster": DEVON},
    ],
    "/todosets/2001.json": {"id": 2001, "todolists_url": "/todosets/2001/todolists.json", "app_todos_url": "/todosets/2001/todos.json"},
    "/todosets/2001/todos.json": [],
    "/todosets/2001/todolists.json": [
        {"id": 3001, "title": "Launch Checklist", "completed_ratio": "4/6", "todos_url": "/todolists/3001/todos.json", "groups_url": "/todolists/3001/groups.json"},
        {"id": 3002, "title": "Webhook Replay", "completed_ratio": "3/5", "todos_url": "/todolists/3002/todos.json", "groups_url": "/todolists/3002/groups.json"},
    ],
    "/todolists/3001/groups.json": [],
    "/todolists/3002/groups.json": [],
    "/todolists/3001/todos.json": [
        {"id": 5001, "todolist_id": 3001, "content": f"Ship {REL} zero-downtime webhook replay", "due_on": day(-1), "completed": False, "assignees": [MAYA], "comments_count": 2},
        {"id": 5002, "todolist_id": 3001, "content": "Review dark & light contrast tokens with design", "due_on": day(0), "completed": False, "assignees": [MAYA, ELENA], "comments_count": 1},
    ],
    "/todolists/3002/todos.json": [],
    "/todosets/2001/hill.json": {
        "enabled": True, "stale": False,
        "dots": [
            {"id": 3001, "label": "Launch Checklist", "color": "green", "position": 82},
            {"id": 3002, "label": "Webhook Replay", "color": "aqua", "position": 64},
            {"id": 3003, "label": "OAuth PKCE Flow", "color": "orange", "position": 38},
            {"id": 3004, "label": "Partner SDK Docs", "color": "purple", "position": 21},
        ],
    },
    "/card_tables/2002.json": {
        "id": 2002, "title": "Delivery Board",
        "lists": [
            {"id": 4001, "title": "Triage", "color": "blue", "cards_count": 1, "cards_url": "/card_tables/lists/4001/cards.json"},
            {"id": 4002, "title": "In Progress", "color": "green", "cards_count": 1, "cards_url": "/card_tables/lists/4002/cards.json"},
        ],
    },
    "/card_tables/lists/4001/cards.json": [{"id": 8101, "title": "Partner onboarding CLI", "due_on": day(3), "assignees": [PRIYA]}],
    "/card_tables/lists/4002/cards.json": [{"id": 8102, "title": "Keep-alive TLS pool", "due_on": day(1), "assignees": [MAYA], "comments_count": 2}],
    "/message_boards/2003/messages.json": [{"id": 7001, "subject": "Q1 Rollout Milestones", "content": "<p>Updated launch dates and QA checklist.</p>", "creator": ELENA, "created_at": ts(1), "comments_count": 1}],
    "/chats/2004/lines.json": [
        {"id": 7501, "content": "Staging build looks snappy — 420ms cold load!", "creator": DEVON, "created_at": ts(2)},
        {"id": 7502, "content": "Awesome, merging release notes next.", "creator": MAYA, "created_at": ts(1)},
    ],
    "/reports/schedules/upcoming.json": {
        "schedule_entries": [
            {
                "id": 7601, "summary": f"{REL} Release Go/No-Go", "starts_at": f"{day(0)}T15:00:00Z", "ends_at": f"{day(0)}T16:00:00Z",
                "all_day": False, "join_url": "https://meet.example.com/northstar-release",
                "bucket": {"id": 1001, "name": "Northstar"}, "participants": [MAYA, ELENA, DEVON],
                "description": "<p>Final release readiness check before flipping production traffic.</p><ul><li>Confirm webhook replay metrics</li><li>Verify Omarchy icon templates</li></ul>",
            },
            {
                "id": 7602, "summary": "Design System Critique", "starts_at": f"{day(0)}T18:30:00Z", "ends_at": f"{day(0)}T19:15:00Z",
                "all_day": False, "join_url": "https://meet.example.com/design-crit",
                "bucket": {"id": 1001, "name": "Northstar"}, "participants": [ELENA, PRIYA],
                "description": "<p>Walk through light &amp; dark contrast tokens.</p>",
            },
            {
                "id": 7603, "summary": "Partner SDK Office Hours", "starts_at": f"{day(2)}T17:00:00Z", "ends_at": f"{day(2)}T18:00:00Z",
                "all_day": False, "join_url": "https://meet.example.com/sdk-hours",
                "bucket": {"id": 1002, "name": "Atlas API"}, "participants": [MAYA, PRIYA],
                "description": "<p>Live Q&amp;A with early integration partners.</p>",
            },
            {
                "id": 7604, "summary": "Q1 Kickoff Offsite", "starts_at": f"{day(5)}", "ends_at": f"{day(6)}",
                "all_day": True, "bucket": {"id": 1001, "name": "Northstar"}, "participants": [MAYA, ELENA, DEVON, PRIYA],
                "description": "<p>Two-day roadmap planning.</p>",
            },
        ],
        "recurring_schedule_entry_occurrences": [
            {
                "id": 7605, "summary": "Weekly Infra Standup", "starts_at": f"{day(1)}T16:00:00Z", "ends_at": f"{day(1)}T16:30:00Z",
                "all_day": False, "bucket": {"id": 1004, "name": "Harbor Ops"}, "participants": [MAYA, DEVON],
                "description": "<p>Standing reliability sync.</p>",
            },
        ],
        "assignables": [],
    },
    "/schedules/2005/entries.json": [{"id": 7601, "summary": f"{REL} Release Go/No-Go", "starts_at": f"{day(0)}T15:00:00Z", "ends_at": f"{day(0)}T16:00:00Z", "description": "<p>Final go/no-go review.</p>"}],
    "/questionnaires/2006/questions.json": [{"id": 7701, "title": "What did you ship today?", "schedule": {"summary": "Every weekday at 4pm"}, "answers_count": 1}],
    "/vaults/2007/vaults.json": [],
    "/vaults/2007/documents.json": [{"id": 7801, "title": "Release Runbook", "content": "<p>Checklist for zero-downtime deploys.</p>", "creator": MAYA, "updated_at": ts(4)}],
    "/vaults/2007/uploads.json": [],
}

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        path = self.path.split("?")[0]
        if m := re.fullmatch(r"/\d+(/.*)", path):
            path = m[1]
        data = ROUTES.get(path)
        if data is None:
            if path.endswith(".json") and any(k in path for k in ("groups", "todos", "comments", "boosts", "vaults", "uploads", "documents", "answers", "bookmarks", "forwards")):
                data = []
            else:
                self.send_response(404); self.end_headers(); return
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

DARK_THEME = """
accent = "#7aa2f7"
cursor = "#c0caf5"
foreground = "#c0caf5"
background = "#1a1b26"
selection_foreground = "#c0caf5"
selection_background = "#283457"
hyprland_active_border = "#7aa2f7"
hyprland_inactive_border = "#3b4261"
color0 = "#15161e"
color1 = "#f7768e"
color2 = "#9ece6a"
color3 = "#e0af68"
color4 = "#7aa2f7"
color5 = "#bb9af7"
color6 = "#7dcfff"
color7 = "#a9b1d6"
color8 = "#414868"
color9 = "#f7768e"
color10 = "#9ece6a"
color11 = "#e0af68"
color12 = "#7aa2f7"
color13 = "#bb9af7"
color14 = "#7dcfff"
color15 = "#c0caf5"
"""

LIGHT_THEME = """
mode = "light"
accent = "#1e66f5"
cursor = "#4c4f69"
foreground = "#4c4f69"
background = "#eff1f5"
selection_foreground = "#4c4f69"
selection_background = "#ccd0da"
hyprland_active_border = "#1e66f5"
hyprland_inactive_border = "#bcc0cc"
color0 = "#bcc0cc"
color1 = "#d20f39"
color2 = "#40a02b"
color3 = "#df8e1d"
color4 = "#1e66f5"
color5 = "#8839ef"
color6 = "#179299"
color7 = "#5c5f77"
color8 = "#8c8fa1"
color9 = "#d20f39"
color10 = "#40a02b"
color11 = "#df8e1d"
color12 = "#1e66f5"
color13 = "#8839ef"
color14 = "#179299"
color15 = "#4c4f69"
"""

ANSI_16 = [
    "#15161e", "#f7768e", "#9ece6a", "#e0af68", "#7aa2f7", "#bb9af7", "#7dcfff", "#a9b1d6",
    "#414868", "#f7768e", "#9ece6a", "#e0af68", "#7aa2f7", "#bb9af7", "#7dcfff", "#c0caf5",
]
def idx256(n):
    if n < 16: return ANSI_16[n]
    if n >= 232:
        v = 8 + (n - 232) * 10
        return f"#{v:02x}{v:02x}{v:02x}"
    n -= 16
    r, g, b = n // 36, (n % 36) // 6, n % 6
    vals = [0, 95, 135, 175, 215, 255]
    return f"#{vals[r]:02x}{vals[g]:02x}{vals[b]:02x}"

SGR_RE = re.compile(r"\x1b\[([0-9;]*)m|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")

BOX_CHARS = set("─━│┃╭╮╰╯┌┐└┘├┤┬┴┼")

def char_width(ch):
    cp = ord(ch)
    if cp == 0xFE0F or cp == 0x200D or unicodedata.combining(ch):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    # Emoji & dingbats that occupy 2 cells in modern terminals
    if (0x1F300 <= cp <= 0x1FAFF) or (0x2600 <= cp <= 0x27BF and cp not in (0x26A0,)):
        return 2
    return 1

def draw_box_char(ch, x, y, cw, ch_h, color):
    mx = x + cw / 2.0
    my = y + ch_h / 2.0
    x1, y1 = x + cw, y + ch_h
    r = min(cw, ch_h) * 0.45
    st = f'fill="none" stroke="{color}" stroke-width="1.35" stroke-linecap="square"'
    if ch in ("─", "━"):
        return f'<line x1="{x:.2f}" y1="{my:.2f}" x2="{x1:.2f}" y2="{my:.2f}" {st}/>'
    if ch in ("│", "┃"):
        return f'<line x1="{mx:.2f}" y1="{y:.2f}" x2="{mx:.2f}" y2="{y1:.2f}" {st}/>'
    if ch == "╭":
        return f'<path d="M {mx:.2f} {y1:.2f} L {mx:.2f} {my + r:.2f} A {r:.2f} {r:.2f} 0 0 1 {mx + r:.2f} {my:.2f} L {x1:.2f} {my:.2f}" {st}/>'
    if ch == "╮":
        return f'<path d="M {x:.2f} {my:.2f} L {mx - r:.2f} {my:.2f} A {r:.2f} {r:.2f} 0 0 1 {mx:.2f} {my + r:.2f} L {mx:.2f} {y1:.2f}" {st}/>'
    if ch == "╰":
        return f'<path d="M {mx:.2f} {y:.2f} L {mx:.2f} {my - r:.2f} A {r:.2f} {r:.2f} 0 0 0 {mx + r:.2f} {my:.2f} L {x1:.2f} {my:.2f}" {st}/>'
    if ch == "╯":
        return f'<path d="M {x:.2f} {my:.2f} L {mx - r:.2f} {my:.2f} A {r:.2f} {r:.2f} 0 0 0 {mx:.2f} {my - r:.2f} L {mx:.2f} {y:.2f}" {st}/>'
    if ch == "┌":
        return f'<path d="M {mx:.2f} {y1:.2f} L {mx:.2f} {my:.2f} L {x1:.2f} {my:.2f}" {st}/>'
    if ch == "┐":
        return f'<path d="M {x:.2f} {my:.2f} L {mx:.2f} {my:.2f} L {mx:.2f} {y1:.2f}" {st}/>'
    if ch == "└":
        return f'<path d="M {mx:.2f} {y:.2f} L {mx:.2f} {my:.2f} L {x1:.2f} {my:.2f}" {st}/>'
    if ch == "┘":
        return f'<path d="M {x:.2f} {my:.2f} L {mx:.2f} {my:.2f} L {mx:.2f} {y:.2f}" {st}/>'
    if ch == "├":
        return f'<path d="M {mx:.2f} {y:.2f} L {mx:.2f} {y1:.2f} M {mx:.2f} {my:.2f} L {x1:.2f} {my:.2f}" {st}/>'
    if ch == "┤":
        return f'<path d="M {mx:.2f} {y:.2f} L {mx:.2f} {y1:.2f} M {x:.2f} {my:.2f} L {mx:.2f} {my:.2f}" {st}/>'
    if ch == "┬":
        return f'<path d="M {x:.2f} {my:.2f} L {x1:.2f} {my:.2f} M {mx:.2f} {my:.2f} L {mx:.2f} {y1:.2f}" {st}/>'
    if ch == "┴":
        return f'<path d="M {x:.2f} {my:.2f} L {x1:.2f} {my:.2f} M {mx:.2f} {y:.2f} L {mx:.2f} {my:.2f}" {st}/>'
    if ch == "┼":
        return f'<path d="M {x:.2f} {my:.2f} L {x1:.2f} {my:.2f} M {mx:.2f} {y:.2f} L {mx:.2f} {y1:.2f}" {st}/>'
    return ""

def push_cells(cells, text, fg, bg, bold, italic, under, dim):
    for ch_c in text:
        w = char_width(ch_c)
        if w == 0:
            if cells and cells[-1][0] is not None:
                prev = cells[-1]
                cells[-1] = (prev[0] + ch_c, *prev[1:])
            continue
        cells.append((ch_c, fg, bg, bold, italic, under, dim))
        if w == 2:
            cells.append((None, fg, bg, bold, italic, under, dim))

def ansi_to_svg(ansi_text, cols, rows, default_bg, default_fg, border_col):
    lines = ansi_text.split("\n")[:rows]
    while len(lines) < rows: lines.append("")
    cw, ch = 8.4, 17.5
    pad_x, pad_y = 18, 22
    w = int(cols * cw + pad_x * 2)
    h = int(rows * ch + pad_y * 2)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">',
        f'<rect x="1" y="1" width="{w - 2}" height="{h - 2}" rx="0" fill="{default_bg}" stroke="{border_col}" stroke-width="2"/>',
    ]
    for r, raw in enumerate(lines):
        fg, bg, bold, italic, under, dim = default_fg, default_bg, False, False, False, False
        pos = 0
        cells = []
        for m in SGR_RE.finditer(raw):
            seg = raw[pos:m.start()]
            if seg:
                push_cells(cells, seg, fg, bg, bold, italic, under, dim)
            pos = m.end()
            sgr = m.group(1)
            if sgr is None: continue
            codes = [int(x) if x else 0 for x in sgr.split(";")]
            i = 0
            while i < len(codes):
                c = codes[i]
                if c == 0: fg, bg, bold, italic, under, dim = default_fg, default_bg, False, False, False, False
                elif c == 1: bold = True
                elif c == 2: dim = True
                elif c == 3: italic = True
                elif c == 4: under = True
                elif c == 22: bold = False; dim = False
                elif c == 23: italic = False
                elif c == 24: under = False
                elif 30 <= c <= 37: fg = ANSI_16[c - 30]
                elif 90 <= c <= 97: fg = ANSI_16[c - 90 + 8]
                elif c == 39: fg = default_fg
                elif 40 <= c <= 47: bg = ANSI_16[c - 40]
                elif 100 <= c <= 107: bg = ANSI_16[c - 100 + 8]
                elif c == 49: bg = default_bg
                elif c == 38 and i + 2 < len(codes) and codes[i+1] == 5:
                    fg = idx256(codes[i+2]); i += 2
                elif c == 38 and i + 4 < len(codes) and codes[i+1] == 2:
                    fg = f"#{codes[i+2]:02x}{codes[i+3]:02x}{codes[i+4]:02x}"; i += 4
                elif c == 48 and i + 2 < len(codes) and codes[i+1] == 5:
                    bg = idx256(codes[i+2]); i += 2
                elif c == 48 and i + 4 < len(codes) and codes[i+1] == 2:
                    bg = f"#{codes[i+2]:02x}{codes[i+3]:02x}{codes[i+4]:02x}"; i += 4
                i += 1
        push_cells(cells, raw[pos:], fg, bg, bold, italic, under, dim)
        if r == rows - 1 and cells:
            bar_bg = cells[0][2]
            while len(cells) < cols:
                cells.append((" ", default_fg, bar_bg, False, False, False, False))
        y = pad_y + r * ch
        i = 0
        while i < len(cells):
            c_bg = cells[i][2]
            j = i + 1
            while j < len(cells) and cells[j][2] == c_bg: j += 1
            if c_bg != default_bg:
                x = pad_x + i * cw
                out.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{(j-i)*cw + 0.4:.2f}" height="{ch + 0.4:.2f}" fill="{c_bg}"/>')
            i = j
        i = 0
        while i < len(cells):
            ch_val = cells[i][0]
            if ch_val is None or ch_val == " ":
                i += 1; continue
            if ch_val in BOX_CHARS:
                out.append(draw_box_char(ch_val, pad_x + i * cw, y, cw, ch, cells[i][1]))
                i += 1; continue
            st = cells[i][1], cells[i][3], cells[i][4], cells[i][5], cells[i][6]
            j = i + 1
            while j < len(cells) and cells[j][0] is not None and cells[j][0] not in BOX_CHARS and (cells[j][1], cells[j][3], cells[j][4], cells[j][5], cells[j][6]) == st:
                j += 1
            txt = "".join(c[0] for c in cells[i:j] if c[0] is not None).rstrip(" ")
            if txt:
                x = pad_x + i * cw
                c_fg, c_b, c_it, c_u, c_d = st
                attrs = [f'x="{x:.2f}"', f'y="{y + ch - 4.0:.2f}"', f'fill="{c_fg}"',
                         'font-family="JetBrainsMono Nerd Font, monospace"', 'font-size="14"', 'xml:space="preserve"']
                if c_b: attrs.append('font-weight="700"')
                if c_it: attrs.append('font-style="italic"')
                if c_u: attrs.append('text-decoration="underline"')
                if c_d: attrs.append('opacity="0.65"')
                out.append(f'<text {" ".join(attrs)}>{html.escape(txt)}</text>')
            i = j
    out.append("</svg>")
    return "\n".join(out)

def capture_shot(name, base_url, theme_toml, theme_name, keys, expect_text, default_bg, default_fg, border_col, extra_args=""):
    cols, rows = 132, 34
    tmp = tempfile.mkdtemp(prefix="lc_shot_")
    sess = f"lcshot_{os.getpid()}_{name}"
    try:
        tdir = os.path.join(tmp, "state/omarchy/current/theme")
        os.makedirs(tdir, exist_ok=True)
        open(os.path.join(tdir, "colors.toml"), "w").write(theme_toml.strip() + "\n")
        open(os.path.join(tmp, "state/omarchy/current/theme.name"), "w").write(theme_name + "\n")
        open(os.path.join(tmp, "state/omarchy/current/theme.generation"), "w").write("1\n")
        cmd = (
            f"HOME={tmp} XDG_STATE_HOME={tmp}/state XDG_CONFIG_HOME={tmp}/cfg XDG_CACHE_HOME={tmp}/cache "
            f"TERM=tmux-256color COLORTERM=truecolor LAZYCAMP_TOKEN=shot-token BASECAMP_ACCOUNT_ID=1234567 "
            f"LAZYCAMP_POLL_SECONDS=0 {BIN} --api-url {base_url} {extra_args}"
        )
        subprocess.check_call(["tmux", "new-session", "-d", "-s", sess, "-x", str(cols), "-y", str(rows), cmd])
        for _ in range(40):
            time.sleep(0.15)
            plain = subprocess.check_output(["tmux", "capture-pane", "-t", sess, "-p"], text=True)
            if f"Ship {REL}" in plain and "Rollout Plan" in plain and "Syncing" not in plain:
                break
        for k, delay in keys:
            subprocess.check_call(["tmux", "send-keys", "-t", sess, k])
            time.sleep(delay)
        for _ in range(30):
            plain = subprocess.check_output(["tmux", "capture-pane", "-t", sess, "-p"], text=True)
            if expect_text in plain and "Syncing" not in plain and "Loading" not in plain:
                break
            time.sleep(0.15)
        ansi = subprocess.check_output(["tmux", "capture-pane", "-t", sess, "-e", "-p"], text=True)
        svg = ansi_to_svg(ansi, cols, rows, default_bg, default_fg, border_col)
        svg_path = os.path.join(tmp, f"{name}.svg")
        png_path = os.path.join(OUT_DIR, f"{name}.png")
        open(svg_path, "w").write(svg)
        subprocess.check_call(["rsvg-convert", "--zoom=1.5", svg_path, "-o", png_path])
        print("CAPTURED:", png_path)
    finally:
        subprocess.run(["tmux", "kill-session", "-t", sess], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shutil.rmtree(tmp, ignore_errors=True)

def main():
    if not os.path.exists(BIN):
        raise SystemExit(f"Missing binary: {BIN} (run `make omarchy` first)")
    httpd = socketserver.TCPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    base = f"http://127.0.0.1:{port}"
    try:
        capture_shot("cockpit-dark", base, DARK_THEME, "tokyo-night", [], "Rollout Plan", "#1a1b26", "#c0caf5", "#7aa2f7")
        capture_shot("cockpit-blood", base, DARK_THEME, "blood", [], "Rollout Plan", "#120a0d", "#f1e4e6", "#e63946", "--theme blood")
        capture_shot("calendar-dark", base, DARK_THEME, "tokyo-night", [("1", 0.2), ("j", 0.15), ("j", 0.15), ("Enter", 0.6)], "Release Go/No-Go", "#1a1b26", "#c0caf5", "#7aa2f7")
        capture_shot("hillchart-dark", base, DARK_THEME, "tokyo-night", [("2", 0.25), ("Enter", 1.2), ("]", 0.6)], "Hill Chart", "#1a1b26", "#c0caf5", "#7aa2f7")
        capture_shot("cockpit-light", base, LIGHT_THEME, "catppuccin-latte", [], "Rollout Plan", "#eff1f5", "#4c4f69", "#1e66f5")
    finally:
        httpd.shutdown()

if __name__ == "__main__":
    main()
