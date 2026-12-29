#!/usr/bin/env python3
"""Refuse content that must not be in this repository.

    check_publication.py               files known to Git, plus the new ones it does not ignore
    check_publication.py --tree DIR    every file of a folder (release contents)
    check_publication.py --history     every file ever committed

Rules: only known text formats and listed pictures, no compiled or captured file, no link, no private
address, account, key or workstation path, no manufacturer firmware. A private list of additional
forbidden words (one regular expression per line) can be given in OPENSTAGEBOX_DENYLIST.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT = {".md", ".py", ".c", ".h", ".v", ".ucf", ".S", ".ld", ".prj", ".xst", ".bat", ".sh", ".ps1", ".json", ".txt",
        ".yml", ".yaml", ".toml", ".spec", ".example", ".svg", ".cfg"}
NAMES = {"Makefile", "LICENSE", ".gitignore", ".gitattributes", "NOTICE"}
PICTURES = {*(f"manager/resources/assets/{n}" for n in ("check.png", "icon.icns", "icon.ico", "icon.png", "sd8_soundgrid.png",
                                                  "s16_soundgrid.png")),
            # Behringer SD8 front panel picture: owner's decision of 2026-12-18 (AGENTS.md, rule 1).
            *(f"drivers/waves-lv1/assets/{n}" for n in ("sd8_face.png", "sd8_icon.png")),
            # Behringer S16 front panel picture: owner's decision of 2026-12-22 (AGENTS.md, rule 1).
            *(f"drivers/waves-lv1/assets/{n}" for n in ("s16_face.png", "s16_icon.png")),
            # screenshots of the Manager for the installation guide (they show the same pictures)
            *(f"docs/user/images/manager/{n}.png" for n in ("home-empty", "home", "confirm", "progress", "result",
                                                            "confirmed", "driver", "factory-ready", "home-s16"))}
OUTPUTS = {".git", "build", "dist", "__pycache__", ".venv", ".venv-build", ".pytest_cache"}
MAX = 300_000
PATTERNS = {
    "private IPv4 address": r"\b(192\.168|10\.\d{1,3}|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b",
    "workstation path": r"/Users/(?!<)\w|/home/(?!<)\w|/Volumes/\w|C:\\+Users\\+\w|/private/(tmp|var)/",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY",
    "credential": r"(?i)\b(password|passwd|secret|api[_-]?key|token)\b\s*[=:]\s*['\"][^'\"]{6,}",
    "access token": r"\b(gh[pousr]_\w{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16})\b",
    "e-mail address": r"\b[\w.+-]+@(?!example\.)[\w-]+\.(com|org|net|fr|io|dev)\b",
    "vendor licence line": r"(?i)^\s*(INCREMENT|FEATURE)\s+\w+\s+(xilinxd|ISE)",
}
# Exact, justified exceptions: (file, rule)
ALLOWED = {("manager/licenses/hidapi-BSD.txt", "e-mail address"), ("manager/licenses/PyInstaller.txt", "e-mail address"),
           ("manager/licenses/Python-PSF.txt", "e-mail address"), ("scripts/check_publication.py", "private key")}


def git(*a) -> bytes:
    return subprocess.run(["git", *a], cwd=ROOT, check=True, capture_output=True).stdout


def tracked():
    if not (ROOT / ".git").exists() or not shutil.which("git"):      # source archive: same files, without Git
        for p in sorted(ROOT.rglob("*")):
            rel = p.relative_to(ROOT)
            if (p.is_symlink() or p.is_file()) and not OUTPUTS & set(rel.parts):
                yield rel.as_posix(), None if p.is_symlink() else p.read_bytes()
        return
    names = git("ls-files", "-z", "--cached", "--others", "--exclude-standard").decode().split("\0")
    for n in sorted(set(filter(None, names))):
        p = ROOT / n
        if p.is_symlink():
            yield n, None
        elif p.is_file():
            yield n, p.read_bytes()


def history():
    for line in git("rev-list", "--all", "--objects").decode().splitlines():
        oid, _, name = line.partition(" ")
        if name and git("cat-file", "-t", oid) == b"blob\n":
            yield name, git("cat-file", "blob", oid)


def tree(d: Path):
    for p in sorted(d.rglob("*")):
        if p.is_symlink() or p.is_file():
            yield p.relative_to(d).as_posix(), None if p.is_symlink() else p.read_bytes()


def problems(name: str, data: bytes | None, factory: set, extra: list, strict: bool):
    if data is None:
        yield "symbolic link"
        return
    if hashlib.sha256(data).hexdigest() in factory:
        yield "manufacturer firmware"
    path = Path(name)
    if strict and name not in PICTURES:
        if path.suffix not in TEXT and path.name not in NAMES:
            yield "file type not on the allowlist"
            return
        if len(data) > MAX:
            yield f"too large for a source file ({len(data)} bytes)"
        if b"\0" in data:
            yield "binary content"
            return
    if name in PICTURES or b"\0" in data[:8000]:
        return
    text = data.decode("utf-8", "replace")
    for rule, rx in [*PATTERNS.items(), *(("denylist", w) for w in extra)]:
        if (name, rule) not in ALLOWED and (m := re.search(rx, text, re.M)):
            yield f"{rule}: {m[0][:60]!r}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tree", type=Path)
    ap.add_argument("--history", action="store_true")
    a = ap.parse_args()
    known = json.loads((ROOT / "manager/resources/manifests/factory-sd8.json").read_text("utf-8"))
    factory = {h for r in known["releases"] for h in r["sha256"].values()}
    deny = os.environ.get("OPENSTAGEBOX_DENYLIST")
    extra = [w for w in Path(deny).read_text("utf-8").splitlines() if w and not w.startswith("#")] if deny else []
    source = tree(a.tree) if a.tree else history() if a.history else tracked()
    n, bad = 0, []
    for name, data in source:
        n += 1
        bad += [f"{name}: {p}" for p in problems(name, data, factory, extra, not a.tree)]
    print("\n".join(bad) or f"ok  publication rules: {n} files" + (f", {len(extra)} private words" if extra else ""))
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
