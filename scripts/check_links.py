#!/usr/bin/env python3
"""Check every relative link and heading anchor of the Markdown files, and the pages named in mkdocs.yml."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {"build", "dist", ".venv", ".venv-build", ".git", "site", "third_party", "licenses"}


def anchors(md: Path) -> set[str]:
    out, fenced = set(), False
    for line in md.read_text("utf-8").splitlines():
        if line.startswith("```"):
            fenced = not fenced
        elif not fenced and (m := re.match(r"#{1,6}\s+(.*)", line)):
            t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", m[1]).strip().lower()
            out.add(re.sub(r"[^\w\- ]", "", t).replace(" ", "-"))
    return out


def main() -> int:
    bad = []
    files = [p for p in ROOT.rglob("*.md") if not SKIP & set(p.relative_to(ROOT).parts)]
    for f in files:
        text = re.sub(r"```.*?```", "", f.read_text("utf-8"), flags=re.S)
        for target in re.findall(r"\]\(([^)\s]+)\)", text):
            if re.match(r"[a-z]+:", target):
                continue
            path, _, anchor = target.partition("#")
            dest = (f.parent / path).resolve() if path else f
            where = f"{f.relative_to(ROOT)}: {target}"
            if ROOT != dest and ROOT not in dest.parents:
                bad.append(f"{where} (outside the repository)")
            elif not dest.exists():
                bad.append(f"{where} (missing)")
            elif anchor and dest.suffix == ".md" and anchor not in anchors(dest):
                bad.append(f"{where} (no such heading)")
    nav = ROOT / "mkdocs.yml"
    if nav.exists():
        listed = set(re.findall(r":\s+([\w/.-]+\.md)\s*$", nav.read_text("utf-8"), flags=re.M))
        bad += [f"mkdocs.yml: {p} (missing)" for p in listed if not (ROOT / "docs" / p).exists()]
        bad += [f"docs/{p}: not in mkdocs.yml" for p in
                {q.relative_to(ROOT / "docs").as_posix() for q in (ROOT / "docs").rglob("*.md")} - listed]
    print("\n".join(sorted(bad)) or f"ok  links: {len(files)} documents")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
