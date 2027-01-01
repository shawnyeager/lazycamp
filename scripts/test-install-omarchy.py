#!/usr/bin/env python3
"""Check that what install-omarchy.sh installs starts by direct execve and from its desktop entry.

A shell hides the bug: when execve fails with "Exec format error", the shell runs the file as a script instead.
subprocess does not, so these checks start every binary with subprocess.
Each install runs from a copy of the checkout layout with an isolated HOME. It never contacts Basecamp.

Usage: scripts/test-install-omarchy.py [dist-dir]
"""
import filecmp
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else f"{ROOT}/dist")
NATIVE = "lazycamp-omarchy-linux-x86_64"
APE = "lazycamp.com"
# The real omarchy-launch-tui opens a terminal window. This one starts the program in place, without a shell.
LAUNCH_TUI = """#!/usr/bin/env python3
import itertools, os, sys
argv = list(itertools.dropwhile(lambda arg: arg.startswith("--"), sys.argv[1:]))
os.execv(argv[0], argv)
"""


def search_paths(tmp):
    """Return a PATH without Omarchy and a PATH with it, whichever of the two this machine is."""
    plain, omarchy = f"{tmp}/plain-bin", f"{tmp}/omarchy-bin"
    os.makedirs(plain)
    os.makedirs(omarchy)
    for name in os.listdir("/usr/bin"):
        if not name.startswith("omarchy-"):
            os.symlink(f"/usr/bin/{name}", f"{plain}/{name}")
    with open(f"{omarchy}/omarchy-launch-tui", "w") as stub:
        stub.write(LAUNCH_TUI)
    os.chmod(stub.name, 0o755)
    return plain, f"{omarchy}:{plain}"


def env(home, path="/usr/bin:/bin"):
    # No session bus or XDG_RUNTIME_DIR, so the omarchy-* commands cannot reach the running desktop.
    return {"PATH": path, "HOME": home, "TERM": "dumb", "BASECAMP_TOKEN": "install-fake-token",
            "BASECAMP_ACCOUNT_ID": "1", "BASECAMP_API_URL": "http://127.0.0.1:9"}


def execve(environ, *argv):
    try:
        done = subprocess.run(argv, env=environ, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    except OSError as error:
        return f"{error.strerror} (errno {error.errno})"
    return done.stdout.strip() if done.returncode == 0 else f"exit {done.returncode}: {done.stderr.strip()}"


def checkout(tmp, name, artifacts):
    tree = f"{tmp}/{name}"
    os.makedirs(f"{tree}/scripts")
    os.makedirs(f"{tree}/dist")
    os.symlink(f"{ROOT}/assets", f"{tree}/assets")
    shutil.copy2(f"{ROOT}/scripts/install-omarchy.sh", f"{tree}/scripts/")
    for artifact in artifacts:
        shutil.copy2(f"{DIST}/{artifact}", f"{tree}/dist/")
    return tree


def install(tree, environ, *args):
    os.makedirs(environ["HOME"], exist_ok=True)
    subprocess.run([f"{tree}/scripts/install-omarchy.sh", *args], env=environ, check=True, stdout=subprocess.DEVNULL)


def desktop_launch(environ, *args):
    """Start the desktop entry's command as a launcher does. Return its Exec line and the output."""
    with open(f"{environ['HOME']}/.local/share/applications/lazycamp.desktop") as entry:
        line = next(line for line in entry if line.startswith("Exec=")).rstrip("\n")
    # Decode in the order of the Desktop Entry Specification: string escapes, field codes, then quoting.
    # sh removes double quotes by the same rules as the specification.
    command = line.removeprefix("Exec=").replace("\\\\", "\\").replace("%%", "%")
    words = subprocess.run(["/bin/sh", "-c", f"printf '%s\\0' {command}"], env=environ, capture_output=True, text=True)
    if words.returncode:
        return line, f"cannot parse: {words.stderr.strip()}"
    return line, execve(environ, *words.stdout.split("\0")[:-1], *args)


def is_ape(output):
    return output.startswith("lazycamp ") and "cosmopolitan APE" in output


def is_native(output):
    return output.startswith("lazycamp ") and "APE" not in output


def main():
    failures = 0

    def check(name, ok, detail):
        nonlocal failures
        failures += not ok
        print(f"  {'ok  ' if ok else 'FAIL'} {name}: {detail}")

    with tempfile.TemporaryDirectory(prefix="lazycamp_install_") as tmp:
        full = checkout(tmp, "full", [NATIVE, APE])
        ape_only = checkout(tmp, "ape-only", [APE])

        for name, tree, args, home in [
            ("ape", full, ["ape"], f"{tmp}/home-ape"),
            ("native missing", ape_only, [], f"{tmp}/home-fallback"),
            ("ape, HOME with a quote and a space", full, ["ape"], f"{tmp}/o'brien home"),
        ]:
            install(tree, env(home), *args)
            command = f"{home}/.local/bin/lazycamp"
            version = execve(env(home), command, "version")
            check(f"{name}: lazycamp starts", is_ape(version), version)
            platform = execve(env(home), command, "platform", "--json")
            check(f"{name}: lazycamp passes its arguments on",
                  platform.startswith("{") and json.loads(platform)["cosmopolitan"] is True, platform)
            installed = f"{home}/.local/bin/{APE}"
            check(f"{name}: {APE} is the built APE",
                  os.path.isfile(installed) and filecmp.cmp(installed, f"{DIST}/{APE}", shallow=False), installed)

        raw = execve(env(f"{tmp}/home-ape"), f"{DIST}/{APE}", "version")
        print(f"  note raw {APE} by direct execve: {raw}")

        for name, home in [("native", f"{tmp}/home-native"), ("native over ape", f"{tmp}/home-ape")]:
            install(full, env(home))
            command = f"{home}/.local/bin/lazycamp"
            version = execve(env(home), command, "version")
            check(f"{name}: lazycamp starts", is_native(version), version)
            check(f"{name}: lazycamp is the built binary", filecmp.cmp(command, f"{DIST}/{NATIVE}", shallow=False), command)
            installed = os.listdir(f"{home}/.local/bin")
            check(f"{name}: nothing else is left in ~/.local/bin", installed == ["lazycamp"], installed)

        for name, command in [("no lazycamp", None), ("the user's own lazycamp", f'#!/bin/sh\nexec {APE} "$@"\n')]:
            home = f"{tmp}/home-user-{command is None}"
            os.makedirs(f"{home}/.local/bin")
            user_file = f"{home}/.local/bin/{APE}"
            with open(user_file, "w") as f:
                f.write("the user's file")
            if command:
                with open(f"{home}/.local/bin/lazycamp", "w") as f:
                    f.write(command)
            install(full, env(home))
            install(full, env(home))
            check(f"native over {name}: the user's {APE} is kept", os.path.isfile(user_file), user_file)

        plain, omarchy = search_paths(tmp)
        for desktop, path in [("Omarchy", omarchy), ("no-Omarchy", plain)]:
            for home in ["home", "o'brien home", 'a "b" $HOME `c` \\d 100%u']:
                environ = env(f"{tmp}/{desktop}/{home}", path)
                for args, expected in [(["ape"], is_ape), ([], is_native)]:
                    install(full, environ, *args)
                    line, version = desktop_launch(environ, "version")
                    check(f"{desktop}, {' '.join(args) or 'native'}, HOME {home}: the desktop entry starts lazycamp",
                          line.startswith("Exec=omarchy-launch-tui ") == (path == omarchy) and expected(version),
                          f"{line} -> {version}")

    print("FAILED" if failures else "PASSED")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
