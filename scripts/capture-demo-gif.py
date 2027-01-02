#!/usr/bin/env python3
"""Record a 10-15s looping hero GIF of the real lazycamp binary against the sanitized mock server.

Drives `dist/lazycamp-omarchy-linux-x86_64` in tmux, renders vector frames with the same
ANSI-to-SVG renderer used by `capture-screenshots.py`, and encodes a crisp looping GIF with ffmpeg.

Usage: ./scripts/capture-demo-gif.py [output-path]
Requires: tmux, rsvg-convert, ffmpeg
"""
import importlib.util
import json
import os
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_PATH = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "assets/screenshots/demo.gif"))

spec = importlib.util.spec_from_file_location("shots", os.path.join(ROOT, "scripts/capture-screenshots.py"))
shots = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shots)


class DemoHandler(shots.Handler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw)
        except Exception:
            body = {}
        reply = json.dumps({"ok": True, **body}).encode()
        self.send_response(201)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)


def main():
    for tool in ("tmux", "rsvg-convert", "ffmpeg"):
        if not shutil.which(tool):
            raise SystemExit(f"Missing required tool: {tool}")
    if not os.path.exists(shots.BIN):
        raise SystemExit(f"Missing binary: {shots.BIN} (run `make omarchy` first)")

    cols, rows = 132, 34
    default_bg, default_fg, border_col = "#1a1b26", "#c0caf5", "#7aa2f7"
    tmp = tempfile.mkdtemp(prefix="lc_gif_")
    sess = f"lcgif_{os.getpid()}"
    httpd = socketserver.TCPServer(("127.0.0.1", 0), DemoHandler)
    port = httpd.server_address[1]
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    base = f"http://127.0.0.1:{port}"

    try:
        tdir = os.path.join(tmp, "state/omarchy/current/theme")
        os.makedirs(tdir, exist_ok=True)
        with open(os.path.join(tdir, "colors.toml"), "w") as fh:
            fh.write(shots.DARK_THEME.strip() + "\n")
        with open(os.path.join(tmp, "state/omarchy/current/theme.name"), "w") as fh:
            fh.write("tokyo-night\n")
        with open(os.path.join(tmp, "state/omarchy/current/theme.generation"), "w") as fh:
            fh.write("1\n")

        cmd = (
            f"HOME={tmp} XDG_STATE_HOME={tmp}/state XDG_CONFIG_HOME={tmp}/cfg XDG_CACHE_HOME={tmp}/cache "
            f"TERM=tmux-256color COLORTERM=truecolor LAZYCAMP_TOKEN=shot-token BASECAMP_ACCOUNT_ID=1234567 "
            f"LAZYCAMP_POLL_SECONDS=0 {shots.BIN} --api-url {base}"
        )
        subprocess.check_call(["tmux", "new-session", "-d", "-s", sess, "-x", str(cols), "-y", str(rows), cmd])

        def pane_plain():
            return subprocess.check_output(["tmux", "capture-pane", "-t", sess, "-p"], text=True)

        def pane_ansi():
            return subprocess.check_output(["tmux", "capture-pane", "-t", sess, "-e", "-p"], text=True)

        def wait_for(needle, timeout=6.0):
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                plain = pane_plain()
                if needle in plain and "Syncing" not in plain and "Loading" not in plain:
                    return
                time.sleep(0.12)
            raise SystemExit(f"Timed out waiting for {needle!r} on screen:\n{pane_plain()}")

        def send(key, settle=0.28):
            subprocess.check_call(["tmux", "send-keys", "-t", sess, key])
            time.sleep(settle)

        frames = []  # list of (ansi_text, duration_seconds)

        def snap(duration):
            ansi = pane_ansi()
            if frames and frames[-1][0] == ansi:
                frames[-1] = (ansi, frames[-1][1] + duration)
            else:
                frames.append((ansi, duration))

        # 1. Open cockpit on Tasks (~2.7s)
        wait_for(f"Ship {shots.REL}")
        wait_for("Rollout Plan")
        snap(1.1)

        # 2. Move through tasks and between panels ([3] -> [4] Details -> [1] Workspace) (~2.6s)
        send("j", 0.25); snap(0.45)
        send("j", 0.25); snap(0.45)
        send("k", 0.20); send("k", 0.20); snap(0.35)
        send("4", 0.25); snap(0.55)
        send("j", 0.18); send("j", 0.18); send("j", 0.20); snap(0.50)

        # 3. Switch to Workspace -> Calendar, step through days, toggle Agenda (~4.0s)
        send("1", 0.25); snap(0.35)
        send("j", 0.20); snap(0.25)
        send("j", 0.20); snap(0.30)
        send("Enter", 0.30)
        wait_for("Release Go/No-Go")
        snap(0.95)
        send("l", 0.25); snap(0.45)
        send("l", 0.25); snap(0.45)
        send("v", 0.30); snap(0.85)
        send("v", 0.25); snap(0.40)

        # 4. Jump to Projects -> Northstar -> Hill Chart and nudge a dot along the ridge (~4.3s)
        send("2", 0.25); snap(0.35)
        send("Enter", 0.35)
        wait_for("To-dos")
        snap(0.60)
        send("]", 0.35)
        wait_for("Hill Chart")
        snap(0.85)
        send("j", 0.25); snap(0.45)
        send("L", 0.30); snap(0.50)
        send("L", 0.30); snap(0.50)
        send("L", 0.30); snap(0.60)
        send("H", 0.30); snap(0.95)

        total_dur = sum(d for _, d in frames)
        pngs = []
        for idx, (ansi, dur) in enumerate(frames):
            svg = shots.ansi_to_svg(ansi, cols, rows, default_bg, default_fg, border_col)
            svg_path = os.path.join(tmp, f"frame_{idx:03d}.svg")
            png_path = os.path.join(tmp, f"frame_{idx:03d}.png")
            with open(svg_path, "w") as fh:
                fh.write(svg)
            subprocess.check_call(["rsvg-convert", "--zoom=1.1", svg_path, "-o", png_path])
            pngs.append((png_path, dur))

        concat_path = os.path.join(tmp, "frames.ffconcat")
        with open(concat_path, "w") as fh:
            fh.write("ffconcat version 1.0\n")
            for png_path, dur in pngs:
                fh.write(f"file '{png_path}'\n")
                fh.write(f"duration {dur:.3f}\n")
            fh.write(f"file '{pngs[-1][0]}'\n")

        palette_path = os.path.join(tmp, "palette.png")
        os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
        subprocess.check_call([
            "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", concat_path,
            "-vf", "palettegen=max_colors=128:stats_mode=diff", palette_path,
        ])
        subprocess.check_call([
            "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", concat_path,
            "-i", palette_path,
            "-lavfi", "paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle",
            "-loop", "0", OUT_PATH,
        ])
        size = os.path.getsize(OUT_PATH)
        print(f"CAPTURED: {OUT_PATH} ({len(pngs)} frames, {total_dur:.1f}s, {size / 1000:.1f} KB / {size / 1_000_000:.2f} MB)")
    finally:
        subprocess.run(["tmux", "kill-session", "-t", sess], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        httpd.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
