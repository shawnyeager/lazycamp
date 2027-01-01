#!/usr/bin/env python3
"""Check that scripts/install.sh installs a `lazycamp` that starts by direct execve, as a desktop launcher does.

Serves the built artifacts in dist/ from a local HTTPS mock. Each check runs in an empty HOME whose .curlrc sends
every connection to that mock, so nothing is downloaded from GitHub. A fake token keeps lazycamp off Basecamp.

Usage: scripts/test-install.py [check-name-filter]
Needs Linux x86_64, curl, openssl, and both artifacts (`make all`). `make test-install` rebuilds them first.
"""
import contextlib
import hashlib
import http.server
import io
import json
import os
import shutil
import ssl
import subprocess
import sys
import tarfile
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ONLY = sys.argv[1] if len(sys.argv) > 1 else ""
TAG = "v9.9.9"
BUNDLE = "lazycamp-omarchy-linux-x86_64"
CHECKS = []


def read(path):
    with open(path, "rb") as f:
        return f.read()


def check(fn):
    CHECKS.append(fn)
    return fn


class Release:
    """Local stand-in for github.com and api.github.com, serving one release."""

    def __init__(self, tmp):
        self.assets, self.hits = {}, []
        release = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                release.hits.append(self.path)
                name = self.path.rsplit("/", 1)[-1]
                body = release.assets.get(name) if f"/releases/download/{TAG}/" in self.path else None
                if self.path.endswith("/releases/latest"):
                    body = json.dumps({"tag_name": TAG}).encode()
                self.send_response(200 if body is not None else 404)
                self.send_header("Content-Length", str(len(body or b"")))
                self.end_headers()
                self.wfile.write(body or b"")

            def log_message(self, *args):
                pass

        cert, key = f"{tmp}/cert.pem", f"{tmp}/key.pem"
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=mock",
                        "-keyout", key, "-out", cert], check=True, capture_output=True)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(cert, key)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.socket = tls.wrap_socket(self.server.socket, server_side=True)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def publish(self, ape, bundle):
        self.assets = {"lazycamp.com": ape, f"{BUNDLE}.tar.gz": bundle}
        sums = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in self.assets.items())
        self.assets["SHA256SUMS.txt"] = sums.encode()


class Box:
    """An empty HOME and install directory. With bin_name=None, install.sh picks its default directory."""

    def __init__(self, tmp, release, bin_name="bin", home_name="home"):
        self.home = f"{tmp}/{home_name}"
        self.bin = f"{tmp}/{bin_name}" if bin_name else f"{self.home}/.local/bin"
        self.cmd = f"{self.bin}/lazycamp"
        os.makedirs(self.home)
        with open(f"{self.home}/.curlrc", "w") as f:
            f.write(f'insecure\nnoproxy = "*"\nconnect-to = "::127.0.0.1:{release.port}"\n')
        self.env = {"HOME": self.home, "PATH": "/usr/bin:/bin", "BASECAMP_TOKEN": "fake-token",
                    "BASECAMP_ACCOUNT_ID": "1", "BASECAMP_API_URL": "http://127.0.0.1:9"}
        self.install_env = {**self.env, "LAZYCAMP_BIN_DIR": self.bin} if bin_name else self.env

    def install(self, *args, ok=True, cwd=None, bin_dir=None):
        env = {**self.install_env, "LAZYCAMP_BIN_DIR": bin_dir} if bin_dir else self.install_env
        r = subprocess.run(["/bin/sh", f"{ROOT}/scripts/install.sh", *args], cwd=cwd or self.home, text=True,
                           capture_output=True, env=env)
        assert (r.returncode == 0) == ok, f"install exit={r.returncode}\n{r.stdout}{r.stderr}"
        return r.stdout + r.stderr

    def launch(self, *args, path=None):
        """Run the command with a bare execve. Python never retries through a shell on ENOEXEC."""
        return subprocess.run([path or self.cmd, *args], env=self.env, cwd="/", capture_output=True, text=True)

    def build(self, path=None):
        r = self.launch("platform", "--json", path=path)
        assert r.returncode == 0, r
        return "ape" if json.loads(r.stdout)["cosmopolitan"] else "native"


def broken_bundle():
    """A native bundle that verifies but cannot run here, like a glibc mismatch."""
    script = b"#!/bin/sh\necho 'native cannot run here' >&2\nexit 1\n"
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        info = tarfile.TarInfo(f"{BUNDLE}/lazycamp")
        info.size, info.mode = len(script), 0o755
        tar.addfile(info, io.BytesIO(script))
    return out.getvalue()


@check
def ape_starts_by_direct_exec(tmp, release):
    box = Box(tmp, release)
    box.install("--ape")
    assert box.build() == "ape"
    assert "Cosmopolitan APE" in box.launch("doctor").stdout


@check
def ape_gets_arguments_and_returns_exit_status(tmp, release):
    box = Box(tmp, release)
    box.install("--ape")
    r = box.launch("it's two  words")
    assert r.returncode == 2 and "unknown command 'it's two  words'" in r.stderr, r


@check
def ape_starts_from_awkward_directory_and_symlink(tmp, release):
    box = Box(tmp, release, bin_name="Shawn's \"$HOME\" bin")
    box.install("--ape")
    assert box.build() == "ape"
    os.symlink(box.cmd, f"{tmp}/link")
    assert box.build(f"{tmp}/link") == "ape"


@check
def ape_starts_after_install_to_relative_directory(tmp, release):
    box = Box(tmp, release)
    box.install("--ape", cwd=tmp, bin_dir="bin")
    assert box.build() == "ape"


@check
def default_mode_falls_back_to_a_working_ape(tmp, release):
    release.publish(release.assets["lazycamp.com"], broken_bundle())
    box = Box(tmp, release)
    assert "Falling back" in box.install()
    assert box.build() == "ape"


@check
def ape_replaces_an_earlier_raw_ape(tmp, release):
    box = Box(tmp, release)
    os.makedirs(box.bin)
    shutil.copy(f"{ROOT}/dist/lazycamp.com", box.cmd)
    box.install("--ape")
    box.install("--ape")
    assert box.build() == "ape"
    assert not [n for n in os.listdir(box.bin) if n.startswith(".")], os.listdir(box.bin)


@check
def failed_ape_install_keeps_the_working_command(tmp, release):
    box = Box(tmp, release)
    box.install("--ape")
    before = {n: read(f"{box.bin}/{n}") for n in os.listdir(box.bin)}
    release.publish(b"#!/bin/sh\nexit 1\n", release.assets[f"{BUNDLE}.tar.gz"])
    assert "does not run on this system" in box.install("--ape", ok=False)
    release.assets["lazycamp.com"] = b"tampered"
    assert "SHA-256 mismatch" in box.install("--ape", ok=False)
    assert before == {n: read(f"{box.bin}/{n}") for n in os.listdir(box.bin)}
    assert box.build() == "ape"


@check
def native_installs_only_the_native_binary(tmp, release):
    for args in (["--native"], []):
        box = Box(f"{tmp}/{len(args)}", release)
        box.install(*args)
        assert os.listdir(box.bin) == ["lazycamp"], os.listdir(box.bin)
        assert read(box.cmd) == read(f"{ROOT}/dist/{BUNDLE}")
        assert box.build() == "native"


@check
def native_over_ape_removes_the_unused_ape(tmp, release):
    box = Box(tmp, release, bin_name="Shawn's \"$HOME\" bin")
    box.install("--ape")
    box.install("--native")
    assert os.listdir(box.bin) == ["lazycamp"], os.listdir(box.bin)
    assert box.build() == "native"


@check
def native_over_ape_removes_the_ape_of_the_other_installer(tmp, release):
    def install_omarchy(box, mode):
        subprocess.run([f"{ROOT}/scripts/install-omarchy.sh", mode], env=box.env, check=True, capture_output=True)

    box = Box(f"{tmp}/1", release, bin_name="home/.local/bin")
    box.install("--ape")
    install_omarchy(box, "native")
    assert os.listdir(box.bin) == ["lazycamp"], os.listdir(box.bin)
    box = Box(f"{tmp}/2", release, bin_name="home/.local/bin")
    install_omarchy(box, "ape")
    box.install("--native")
    assert os.listdir(box.bin) == ["lazycamp"], os.listdir(box.bin)


@check
def native_keeps_a_lazycamp_com_it_did_not_install(tmp, release):
    for name, command in [("none", None), ("script", b'#!/bin/sh\nexec lazycamp.com "$@"\n')]:
        box = Box(f"{tmp}/{name}", release)
        os.makedirs(box.bin)
        for path, content in [(f"{box.bin}/lazycamp.com", b"the user's file"), (box.cmd, command)]:
            if content:
                with open(path, "wb") as f:
                    f.write(content)
        box.install("--native")
        box.install("--native")
        assert read(f"{box.bin}/lazycamp.com") == b"the user's file"


@check
def failed_native_install_keeps_the_working_ape(tmp, release):
    box = Box(tmp, release)
    box.install("--ape")
    release.publish(release.assets["lazycamp.com"], broken_bundle())
    box.install("--native", ok=False)
    assert box.build() == "ape"


@check
def forced_native_fails_without_falling_back(tmp, release):
    release.publish(release.assets["lazycamp.com"], broken_bundle())
    box = Box(tmp, release)
    out = box.install("--native", ok=False)
    assert "the native binary does not run on this system; use --ape instead" in out, out
    assert os.listdir(box.bin) == [], os.listdir(box.bin)
    assert not any(h.endswith("lazycamp.com") for h in release.hits), release.hits


@check
def bundle_has_the_current_omarchy_installer(tmp, release):
    with tarfile.open(fileobj=io.BytesIO(release.assets[f"{BUNDLE}.tar.gz"])) as tar:
        packed = tar.extractfile(f"{BUNDLE}/install-omarchy.sh").read()
    assert packed == read(f"{ROOT}/scripts/install-omarchy.sh"), "stale bundle: run `make omarchy`"


@check
def native_in_the_default_directory_quotes_the_desktop_entry(tmp, release):
    for args in (["--native"], []):
        box = Box(f"{tmp}/{len(args)}", release, bin_name=None, home_name="o'brien home")
        box.install(*args)
        assert box.build() == "native"
        entry = read(f"{box.home}/.local/share/applications/lazycamp.desktop").decode()
        line = next(line for line in entry.splitlines() if line.startswith("Exec="))
        assert line.endswith(f'"{box.cmd}"'), line


def main():
    ape, bundle = read(f"{ROOT}/dist/lazycamp.com"), read(f"{ROOT}/dist/{BUNDLE}.tar.gz")
    failed = ran = 0
    for fn in CHECKS:
        if ONLY not in fn.__name__:
            continue
        ran += 1
        with tempfile.TemporaryDirectory(prefix="lazycamp_install_") as tmp:
            release = Release(tmp)
            release.publish(ape, bundle)
            with contextlib.closing(release.server.socket):
                try:
                    fn(tmp, release)
                    print(f"  ok    {fn.__name__}")
                except (AssertionError, OSError) as e:
                    failed += 1
                    print(f"  FAIL  {fn.__name__}: {e!r}")
                release.server.shutdown()
    print(f"{failed} of {ran} failed")
    return 1 if failed or not ran else 0


if __name__ == "__main__":
    sys.exit(main())
