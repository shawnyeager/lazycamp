#!/usr/bin/env python3
"""Check that what install-omarchy.sh installs starts by direct execve, the way a desktop launcher starts it.

A shell hides the bug: when execve fails with "Exec format error", the shell runs the file as a script instead.
subprocess does not, so these checks start every binary with subprocess.
Each install runs from a copy of the checkout layout with an isolated HOME. It never contacts Basecamp.

Usage: scripts/test-install-omarchy.py [dist-dir]
"""
import filecmp
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else f"{ROOT}/dist")
NATIVE = "lazycamp-omarchy-linux-x86_64"
APE = "lazycamp.com"


def env(home):
    # No session bus or XDG_RUNTIME_DIR, so the omarchy-* commands cannot reach the running desktop.
    return {"PATH": "/usr/bin:/bin", "HOME": home, "TERM": "dumb", "BASECAMP_TOKEN": "install-fake-token",
            "BASECAMP_ACCOUNT_ID": "1", "BASECAMP_API_URL": "http://127.0.0.1:9"}


def execve(home, *argv):
    try:
        done = subprocess.run(argv, env=env(home), stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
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


def install(tree, home, *args):
    os.makedirs(home, exist_ok=True)
    subprocess.run([f"{tree}/scripts/install-omarchy.sh", *args], env=env(home), check=True, stdout=subprocess.DEVNULL)


def launcher_program(home):
    # On Omarchy, Exec is `omarchy-launch-tui <options> <program>`. That command opens a terminal, so take the program.
    with open(f"{home}/.local/share/applications/lazycamp.desktop") as entry:
        return shlex.split(next(line for line in entry if line.startswith("Exec=")).removeprefix("Exec="))[-1]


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
            install(tree, home, *args)
            command = f"{home}/.local/bin/lazycamp"
            version = execve(home, command, "version")
            check(f"{name}: lazycamp starts", is_ape(version), version)
            platform = execve(home, command, "platform", "--json")
            check(f"{name}: lazycamp passes its arguments on",
                  platform.startswith("{") and json.loads(platform)["cosmopolitan"] is True, platform)
            installed = f"{home}/.local/bin/{APE}"
            check(f"{name}: {APE} is the built APE",
                  os.path.isfile(installed) and filecmp.cmp(installed, f"{DIST}/{APE}", shallow=False), installed)

        home = f"{tmp}/home-ape"
        version = execve(home, launcher_program(home), "version")
        check("ape: the program in the desktop entry starts", is_ape(version), version)
        print(f"  note raw {APE} by direct execve: {execve(home, f'{DIST}/{APE}', 'version')}")

        for name, home in [("native", f"{tmp}/home-native"), ("native over ape", f"{tmp}/home-ape")]:
            install(full, home)
            command = f"{home}/.local/bin/lazycamp"
            version = execve(home, command, "version")
            check(f"{name}: lazycamp starts", is_native(version), version)
            check(f"{name}: lazycamp is the built binary", filecmp.cmp(command, f"{DIST}/{NATIVE}", shallow=False), command)

    print("FAILED" if failures else "PASSED")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
