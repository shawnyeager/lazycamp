#!/usr/bin/env python3
"""Verify lazycamp documentation stays in sync with code and files on disk."""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DOC_FILES = [
    ROOT / "README.md",
    ROOT / "TESTING.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / "ROADMAP.md",
    ROOT / "docs" / "KEYBINDINGS.md",
    ROOT / "docs" / "PRODUCT.md",
    ROOT / "docs" / "ARCHITECTURE.md",
]

errors: list[str] = []


def check_links() -> None:
    link_re = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
    for doc in DOC_FILES:
        if not doc.exists():
            continue
        text = doc.read_text(encoding="utf-8")
        for m in link_re.finditer(text):
            href = m.group(1).strip().split("#", 1)[0].split("?", 1)[0]
            if not href or "://" in href or href.startswith("mailto:"):
                continue
            target = (doc.parent / href).resolve()
            if not target.exists():
                rel = doc.relative_to(ROOT)
                errors.append(f"{rel}: broken link target '{m.group(1)}'")


def check_versions() -> None:
    pkg = (ROOT / "package.blood").read_text(encoding="utf-8")
    cli = (ROOT / "src" / "cli.blood").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    testing = (ROOT / "TESTING.md").read_text(encoding="utf-8")

    m_pkg = re.search(r'version:\s*"([^"]+)"', pkg)
    m_cli = re.search(r'VERSION:\s*str\s*=\s*"([^"]+)"', cli)
    m_readme = re.search(r"release-v([0-9]+\.[0-9]+\.[0-9]+)", readme)
    m_testing = re.search(r"current release is `v([0-9]+\.[0-9]+\.[0-9]+)`", testing)

    if not m_pkg or not m_cli:
        errors.append("could not parse version from package.blood or src/cli.blood")
        return
    ver = m_pkg.group(1)
    if m_cli.group(1) != ver:
        errors.append(f"src/cli.blood VERSION ({m_cli.group(1)}) != package.blood ({ver})")
    if m_readme and m_readme.group(1) != ver:
        errors.append(f"README.md release badge (v{m_readme.group(1)}) != package.blood ({ver})")
    if m_testing and m_testing.group(1) != ver:
        errors.append(f"TESTING.md current release (v{m_testing.group(1)}) != package.blood ({ver})")


def check_global_help_keys_documented() -> None:
    model = (ROOT / "src" / "tui_model.blood").read_text(encoding="utf-8")
    kb = (ROOT / "docs" / "KEYBINDINGS.md").read_text(encoding="utf-8")
    # Every Global HelpEntry key token should appear in docs/KEYBINDINGS.md
    for m in re.finditer(r'HelpEntry\s*\{\s*key:\s*"([^"]+)",\s*label:\s*"([^"]+)",\s*section:\s*"Global"\s*\}', model):
        key = m.group(1)
        tokens = [t.strip() for t in re.split(r"/", key) if t.strip()]
        for tok in tokens:
            if f"`{tok}`" not in kb:
                errors.append(f"docs/KEYBINDINGS.md is missing Global help shortcut `{tok}` (from HelpEntry '{key}')")


def check_binary_sizes() -> None:
    native = ROOT / "dist" / "lazycamp-omarchy-linux-x86_64"
    tarball = ROOT / "dist" / "lazycamp-omarchy-linux-x86_64.tar.gz"
    ape = ROOT / "dist" / "lazycamp.com"
    for p in (native, tarball, ape):
        if not p.exists():
            errors.append(f"--check-sizes requires built artifact {p.relative_to(ROOT)}")
            return
    native_mb = f"{native.stat().st_size / 1_000_000:.1f} MB"
    tar_mb = f"{tarball.stat().st_size / 1_000_000:.1f} MB"
    ape_mb = f"{ape.stat().st_size / 1_000_000:.1f} MB"
    checks = [
        (ROOT / "README.md", native_mb, "native binary SI MB"),
        (ROOT / "README.md", tar_mb, "native tarball SI MB"),
        (ROOT / "README.md", ape_mb, "APE binary SI MB"),
        (ROOT / "docs" / "ARCHITECTURE.md", native_mb, "native binary SI MB"),
        (ROOT / "docs" / "ARCHITECTURE.md", tar_mb, "native tarball SI MB"),
        (ROOT / "docs" / "ARCHITECTURE.md", ape_mb, "APE binary SI MB"),
        (ROOT / "ROADMAP.md", native_mb, "native binary SI MB"),
        (ROOT / "ROADMAP.md", ape_mb, "APE binary SI MB"),
    ]
    for path, expected, label in checks:
        text = path.read_text(encoding="utf-8")
        if expected not in text:
            errors.append(f"{path.relative_to(ROOT)}: missing built {label} '{expected}'")


def main() -> int:
    check_sizes = "--check-sizes" in sys.argv[1:]
    check_links()
    check_versions()
    check_global_help_keys_documented()
    if check_sizes:
        check_binary_sizes()
    if errors:
        print("check-docs FAILED:", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    suffix = ", binary sizes" if check_sizes else ""
    print(f"check-docs OK (links, versions, global keybindings{suffix} in sync)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
