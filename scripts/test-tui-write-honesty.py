#!/usr/bin/env python3
"""Check that the TUI never claims a write it did not send, against the mock API in test-tui-flows.py.

Usage: scripts/test-tui-write-honesty.py [binary] [check-name-filter]
"""
import importlib.util
import os
import re
import shutil
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("flows", f"{HERE}/test-tui-flows.py")
flows = importlib.util.module_from_spec(spec)
spec.loader.exec_module(flows)
Tui, ME, BOB = flows.Tui, flows.ME, flows.BOB

CONTRACT = ('<bc-attachment sgid="sgid-contract" content-type="application/pdf" filename="contract.pdf" '
            'href="https://storage.3.basecamp.com/1/blobs/k9/download/contract.pdf" caption="Signed copy"></bc-attachment>')
DAN = ('<bc-attachment sgid="sgid-dan" content-type="application/vnd.basecamp.mention">'
       '<figure><figcaption>Dan Departed</figcaption></figure></bc-attachment>')
RICH = f'<div>Please <strong>sign</strong> the <a href="https://example.com/c">contract</a>, {DAN}</div><h2>Terms</h2>{CONTRACT}'
STAR = CONTRACT.replace("Signed copy", "Q1 *final*")
STARRED = f"<div>Please sign</div>{STAR}"
DOC_FILES = re.findall(r"<bc-attachment.*?</bc-attachment>", flows.doc(401, "")["content"])
CHECKS = []


def check(f):
    CHECKS.append(f)
    return f


def until(cond, timeout=4.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


def ready(api, home, **kw):
    t = Tui(api, home, **kw)
    t.see("Task 00")
    t.wait("Syncing", gone=True)
    return t


def completions(api):
    return [p for _, p, _ in api.writes if p.endswith("/completion.json")]


def puts(api):
    return [b["content"] for m, p, b in api.writes if m == "PUT" and p == "/comments/77.json"]


def with_own_comment(api, home, html=RICH, **kw):
    api.routes["/recordings/1000/comments.json"] = [
        {"id": 77, "content": html, "creator": ME, "created_at": "2026-01-10T03:00:00Z"}]
    t = ready(api, home, **kw)
    t.see("Please sign")
    t.key("4", "E")
    t.see("[Attachment: contract.pdf]")
    return t


@check
def signed_out_writes_change_nothing(api, home):
    t = ready(api, home)
    t.key("q")
    t.see("EXITED")
    t = Tui(api, home, extra_env={"BASECAMP_TOKEN": "", "LAZYCAMP_TOKEN": ""})
    t.see("Task 00", 6.0)
    t.see("Not signed in")
    for key in ("Space", "D", "B", "e", "d", "c"):
        t.key(key)
        scr = t.screen()
        for claim in ("Completed", "Trashed", "Bookmarked"):
            assert claim not in scr, f"{key} claimed {claim!r} while signed out"
        assert "nothing was changed" in scr, f"{key} gave no signed-out error"
        assert "Task 00" in t.selected(), f"{key} changed local state while signed out"
    assert not api.writes, api.writes


@check
def refresh_reloads_the_open_ping(api, home):
    t = ready(api, home)
    t.workspace_row(3)
    t.see("Hey Ada ping hello")
    api.routes["/chats/800/lines.json"].append(
        {"id": 802, "content": "Second ping line", "type": "Chat::Lines::Text", "creator": BOB, "created_at": "2026-01-10T03:05:00Z"})
    t.key("R")
    t.see("Second ping line")


@check
def poll_reloads_the_open_ping(api, home):
    t = ready(api, home, extra_env={"LAZYCAMP_POLL_SECONDS": "1"})
    t.workspace_row(3)
    t.see("Hey Ada ping hello")
    api.routes["/chats/800/lines.json"].append(
        {"id": 802, "content": "Second ping line", "type": "Chat::Lines::Text", "creator": BOB, "created_at": "2026-01-10T03:05:00Z"})
    t.see("Second ping line")


@check
def refresh_reloads_the_open_checkin(api, home):
    t = ready(api, home)
    t.project(5)
    t.see("Shipped Lazycamp")
    api.routes["/questions/901/answers.json"].append(
        {"id": 911, "content": "<p>Second answer</p>", "group_on": flows.day(0), "creator": BOB, "created_at": "2026-01-10T03:05:00Z"})
    t.key("R")
    t.see("Second answer")


@check
def unchanged_comment_edit_sends_nothing(api, home):
    t = with_own_comment(api, home)
    t.key("Enter")
    time.sleep(0.5)
    assert not puts(api), f"E then Enter rewrote the comment: {puts(api)}"
    t.see("No changes made")


@check
def comment_edit_keeps_markup_and_attachments(api, home):
    t = with_own_comment(api, home)
    t.key("Home")
    t.type("Hi! ")
    t.key("End")
    t.type(" by *Friday*")
    t.key("Enter")
    assert until(lambda: puts(api)), "edit was not sent"
    want = RICH.replace("Please", "Hi! Please") + " by <em>Friday</em>"
    assert puts(api) == [want], f"\n got {puts(api)}\nwant {want}"


@check
def comment_edit_refuses_to_drop_an_attachment(api, home):
    t = with_own_comment(api, home)
    t.key("C-u")
    t.type("All new text")
    t.key("Enter")
    time.sleep(0.5)
    assert not puts(api), f"attachment dropped: {puts(api)}"
    t.see("All new text")
    t.see("keep [Attachment: contract.pdf]")


@check
def comment_edit_in_editor_keeps_attachments(api, home):
    ed = f"{home}/bin/ed.sh"
    with open(ed, "w") as fh:
        fh.write("#!/bin/sh\nsed -i 's/Please/Kindly/' \"$1\"\n")
    os.chmod(ed, 0o755)
    t = with_own_comment(api, home, extra_env={"VISUAL": ed})
    t.key("End")
    t.type(" soon")
    t.key("C-e")
    assert until(lambda: puts(api)), "editor save was not sent"
    got = puts(api)[0]
    for part in ("Kindly <strong>sign</strong>", CONTRACT, DAN, "soon"):
        assert part in got, f"{part!r} missing from {got}"
    assert got.count("Signed copy") == 1, got


@check
def failed_editor_comment_edit_reopens_the_draft(api, home):
    ed = f"{home}/bin/ed.sh"
    with open(ed, "w") as fh:
        fh.write(f"#!/bin/sh\ncp \"$1\" {home}/seed.md\nsed -i 's/Please/Kindly/' \"$1\"\ntouch \"$1\"\n")
    os.chmod(ed, 0o755)
    api.wfail = True
    t = with_own_comment(api, home, extra_env={"VISUAL": ed})
    t.key("C-e")
    t.see("Ctrl+E to reopen")
    api.wfail = False
    api.writes.clear()
    t.key("E")
    t.see("[Attachment: contract.pdf]")
    t.key("C-e")
    assert until(lambda: puts(api)), "retry was not sent"
    assert "Kindly **sign**" in open(f"{home}/seed.md").read(), "the failed draft was lost"
    assert CONTRACT in puts(api)[0] and "Kindly" in puts(api)[0], puts(api)


@check
def quit_flushes_every_queued_write(api, home):
    t = ready(api, home)
    api.wdelay = 2.0
    t0 = time.time()
    t.key("Space", "Space", "Space", "q")
    told = t.wait("changes before quitting", 1.0)
    t.see("EXITED", 12.0)
    print(f"  exited after {time.time() - t0:.1f}s with {len(completions(api))} of 3 completions sent")
    assert len(set(completions(api))) == 3, f"quit dropped writes, sent {completions(api)}"
    assert told, "quit did not say it was still saving"


@check
def quit_stays_open_when_a_write_fails(api, home):
    t = ready(api, home)
    api.wdelay, api.wfail = 1.0, True
    t.key("Space", "q")
    t.see("Could not update", 4.0)
    time.sleep(0.5)
    assert "EXITED" not in t.screen(), "quit hid a failed write"
    assert "Task 00" in t.screen(), "failed completion was not rolled back"
    t.key("q")
    t.see("EXITED", 2.0)


@check
def account_switch_waits_for_queued_writes(api, home):
    t = ready(api, home)
    api.wdelay = 1.5
    t.key("Space", "Space", "C-k")
    t.type("switch account")
    t.key("Enter")
    t.see("Northstar")
    t.key("Down", "Enter")
    t.see("before switching accounts", 1.0)
    assert until(lambda: len(completions(api)) == 2, 6.0), completions(api)


@check
def signed_out_download_does_not_claim_progress(api, home):
    t = ready(api, home)
    t.project(1)
    t.pick("Root doc 01")
    t.see("[Attachment: map.png]")
    t.key("q")
    t.see("EXITED")
    t = Tui(api, home, extra_env={"BASECAMP_TOKEN": "", "LAZYCAMP_TOKEN": ""})
    t.see("Task 00", 6.0)
    t.see("Not signed in")
    t.project(1)
    t.pick("Root doc 01")
    t.see("[Attachment: map.png]")
    t.key("d")
    time.sleep(0.4)
    scr = t.screen()
    assert "Downloading" not in scr, scr
    t.key("Enter")
    time.sleep(0.6)
    scr = t.screen()
    assert "Downloading" not in scr, scr
    assert "Saved" not in scr, scr
    assert "nothing was changed" in scr, scr
    assert t.saved() == {}, t.saved()
    assert not api.download_auth, api.download_auth


@check
def editor_comment_keeps_h2(api, home):
    ed = f"{home}/bin/ed.sh"
    with open(ed, "w") as fh:
        fh.write("#!/bin/sh\nsed -i 's/Please/Kindly/' \"$1\"\n")
    os.chmod(ed, 0o755)
    t = with_own_comment(api, home, extra_env={"VISUAL": ed})
    t.key("C-e")
    assert until(lambda: puts(api)), "editor save was not sent"
    got = puts(api)[0]
    assert "<h2>Terms</h2>" in got, got
    assert "<h1>Terms</h1>" not in got, got


@check
def second_q_force_quits_while_saving(api, home):
    t = ready(api, home)
    api.wdelay = 8.0
    t.key("Space", "q")
    t.see("Press q again", 2.0)
    t0 = time.time()
    t.key("q")
    t.see("EXITED", 3.0)
    assert time.time() - t0 < 4.0, "force quit waited for the delayed write"


@check
def second_ctrl_c_force_quits_while_saving(api, home):
    t = ready(api, home)
    api.wdelay = 8.0
    t.key("Space", "C-c")
    t.see("Saving 1 change before quitting", 2.0)
    t0 = time.time()
    t.key("C-c")
    t.see("EXITED", 3.0)
    assert time.time() - t0 < 4.0, "force quit waited for the delayed write"
    t.see("1 change could not be saved")


@check
def editor_refuses_to_drop_an_attachment(api, home):
    ed = f"{home}/bin/ed.sh"
    with open(ed, "w") as fh:
        fh.write(f"""#!/bin/sh
if [ -e {home}/seed.md ]; then cp "$1" {home}/seed2.md; printf '\\n[Attachment: contract.pdf]\\n' >> "$1"
else cp "$1" {home}/seed.md; printf 'All new text without file\\n' > "$1"; fi
""")
    os.chmod(ed, 0o755)
    t = with_own_comment(api, home, extra_env={"VISUAL": ed})
    t.key("C-e")
    assert until(lambda: os.path.exists(f"{home}/seed.md")), "editor did not open"
    time.sleep(0.5)
    assert not puts(api), f"attachment dropped: {puts(api)}"
    t.see("keep [Attachment: contract.pdf]")
    t.key("C-e")
    assert until(lambda: puts(api)), "the draft with its file named again was not sent"
    assert "All new text without file" in open(f"{home}/seed2.md").read(), "the refused draft was lost"
    got = puts(api)
    assert len(got) == 1 and got[0].count(CONTRACT) == 1 and "All new text without file" in got[0], got


@check
def editor_keeps_a_heading_with_link_and_code(api, home):
    ed = f"{home}/bin/ed.sh"
    with open(ed, "w") as fh:
        fh.write("#!/bin/sh\nsed -i 's/Please/Kindly/' \"$1\"\n")
    os.chmod(ed, 0o755)
    heading = '<h2>See <a href="https://example.com/t">Terms</a> and <code>v2</code></h2>'
    t = with_own_comment(api, home, html=f"<div>Please sign</div>{heading}{CONTRACT}", extra_env={"VISUAL": ed})
    t.key("C-e")
    assert until(lambda: puts(api)), "editor save was not sent"
    assert heading in puts(api)[0] and "Kindly sign" in puts(api)[0], puts(api)


def editor(home, script):
    """An $EDITOR that runs `script` on the draft "$1"."""
    ed = f"{home}/bin/ed.sh"
    with open(ed, "w") as fh:
        fh.write(f"#!/bin/sh\n{script}\n")
    os.chmod(ed, 0o755)
    return {"VISUAL": ed}


def drop_then_name_files(home, title, names):
    """First run keeps only the title and new text. The second adds the files back by name."""
    back = "".join(f"\\n{n}\\n" for n in names)
    return editor(home, f"""if [ -e {home}/seed.md ]; then cp "$1" {home}/seed2.md; printf '{back}' >> "$1"
else cp "$1" {home}/seed.md; printf '{title}\\n\\nAll new text without file\\n' > "$1"; fi""")


def open_doc(api, home, env, html=None, shows="[Attachment: map.png]"):
    if html:
        api.routes["/vaults/40/documents.json"][1]["content"] = html
    t = ready(api, home, extra_env=env)
    t.project(1)
    t.pick("Root doc 01")
    t.see(shows)
    return t


def open_message(api, home, env, html=RICH):
    for tool in api.routes["/projects.json"][0]["dock"]:
        if tool["name"] == "message_board":
            tool["enabled"] = True
    api.routes["/message_boards/80/messages.json"] = [
        {"id": 801, "subject": "Contract ready", "content": html, "creator": ME, "created_at": "2026-01-10T03:00:00Z"}]
    t = ready(api, home, extra_env=env)
    t.project(7)
    t.see("Contract ready")
    t.see("[Attachment: contract.pdf]")
    return t


def sent(api, path):
    return [b.get("content") for m, p, b in api.writes if m == "PUT" and p == path]


def refuses_then_takes_files_back(api, home, t, path, files, names, claim):
    t.key("C-e")
    assert until(lambda: os.path.exists(f"{home}/seed.md")), "editor did not open"
    time.sleep(0.5)
    # Only this item's path: the force-quit checks leave slow requests that the mock logs several seconds later.
    assert not sent(api, path), f"file dropped: {sent(api, path)}"
    t.see(f"keep {names[0]}")
    scr = t.screen()
    assert claim not in scr and "All new text" not in scr, f"the refused save changed the screen:\n{scr}"
    # `e` then Ctrl+E is the other way in. It must reopen the draft too, not start over from the server copy.
    t.key("e", "C-e")
    assert until(lambda: sent(api, path)), "the draft with its files named again was not sent"
    assert "All new text without file" in open(f"{home}/seed2.md").read(), "the refused draft was lost"
    got = sent(api, path)
    assert len(got) == 1 and "All new text without file" in got[0] and all(got[0].count(f) == 1 for f in files), got


@check
def document_editor_refuses_to_drop_a_file(api, home):
    names = ["[Attachment: plan.pdf]", "[Attachment: map.png]"]
    t = open_doc(api, home, drop_then_name_files(home, "Title: Root doc 01", names))
    refuses_then_takes_files_back(api, home, t, "/documents/401.json", DOC_FILES, names, "Updated document")


@check
def message_editor_refuses_to_drop_a_file(api, home):
    names = ["[Attachment: contract.pdf]"]
    t = open_message(api, home, drop_then_name_files(home, "Subject: Contract ready", names))
    refuses_then_takes_files_back(api, home, t, "/messages/801.json", [CONTRACT], names, "Updated message")


@check
def document_editor_keeps_files_downloadable(api, home):
    t = open_doc(api, home, editor(home, "sed -i 's/Doc body/Edited body/' \"$1\""))
    t.key("C-e")
    assert until(lambda: sent(api, "/documents/401.json")), "editor save was not sent"
    got = sent(api, "/documents/401.json")
    assert len(got) == 1 and "Edited body 401" in got[0] and all(got[0].count(f) == 1 for f in DOC_FILES), got
    t.see("Edited body 401")
    t.see("[Attachment: plan.pdf]")
    t.key("d")
    t.see("Download File")
    t.key("Enter")
    t.see("Saved plan.pdf")
    assert t.saved() == {"plan.pdf": flows.BLOB}, list(t.saved())


@check
def message_editor_keeps_the_original_file(api, home):
    t = open_message(api, home, editor(home, "sed -i 's/Please/Kindly/' \"$1\""))
    t.key("C-e")
    assert until(lambda: sent(api, "/messages/801.json")), "editor save was not sent"
    got = sent(api, "/messages/801.json")
    assert len(got) == 1, got
    for part in ("Kindly <strong>sign</strong>", CONTRACT, DAN):
        assert got[0].count(part) == 1, f"{part!r} missing from {got[0]}"
    assert got[0].count("Signed copy") == 1, got[0]
    t.see("Kindly sign")
    t.key("d")
    t.see("Saved contract.pdf")
    assert t.saved() == {"contract.pdf": flows.BLOB}, list(t.saved())


def saves_a_markdown_caption_once(api, t, path):
    t.key("C-e")
    assert until(lambda: sent(api, path)), "editor save was not sent"
    want = f"<div>Kindly sign<br>{STAR}</div>"
    assert sent(api, path) == [want], f"\n got {sent(api, path)}\nwant {want}"


@check
def comment_editor_does_not_repeat_a_markdown_caption(api, home):
    t = with_own_comment(api, home, html=STARRED, extra_env=editor(home, "sed -i 's/Please/Kindly/' \"$1\""))
    saves_a_markdown_caption_once(api, t, "/comments/77.json")


@check
def message_editor_does_not_repeat_a_markdown_caption(api, home):
    t = open_message(api, home, editor(home, "sed -i 's/Please/Kindly/' \"$1\""), html=STARRED)
    saves_a_markdown_caption_once(api, t, "/messages/801.json")


@check
def document_editor_does_not_repeat_a_markdown_caption(api, home):
    t = open_doc(api, home, editor(home, "sed -i 's/Please/Kindly/' \"$1\""), html=STARRED, shows="[Attachment: contract.pdf]")
    saves_a_markdown_caption_once(api, t, "/documents/401.json")


@check
def unmatched_check_filter_fails(api, home):
    r = flows.subprocess.run([sys.executable, os.path.abspath(__file__), flows.BIN, "no-such-check"], capture_output=True, text=True)
    assert r.returncode == 1 and "passed" not in r.stdout, f"exit {r.returncode}: {r.stdout}{r.stderr}"


def main():
    if not shutil.which("tmux"):
        print("tmux not found", file=sys.stderr)
        return 1
    api, failed, ran = flows.Api(), 0, 0
    for f in CHECKS:
        if flows.ONLY not in f.__name__:
            continue
        ran += 1
        api.reset()
        home = tempfile.mkdtemp(prefix="bcwrite_")
        os.mkdir(f"{home}/bin")
        try:
            f(api, home)
            print(f"PASS {f.__name__}", flush=True)
        except AssertionError as e:
            failed += 1
            print(f"FAIL {f.__name__}: {e}", flush=True)
        finally:
            flows.subprocess.run(["tmux", "-L", f"bcflow{os.getpid()}", "kill-server"], capture_output=True)
            shutil.rmtree(home, ignore_errors=True)
    if ran == 0:
        print(f"FAIL: no write-honesty check matches {flows.ONLY!r}", file=sys.stderr)
        return 1
    print(f"{failed} failed" if failed else "all write-honesty checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
