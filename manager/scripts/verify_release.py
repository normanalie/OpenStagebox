#!/usr/bin/env python3
"""Verify a packaged build, then write SHA256SUMS and release-manifest.json next to it.

The program is copied alone to an empty folder and started with a minimal environment, so that a
dependency on this repository or on Python would show up.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from openstagebox import __version__  # noqa: E402
from openstagebox.core.fsutil import sha256_bytes, sha256_file, write_json  # noqa: E402
from openstagebox.packages.registry import Registry  # noqa: E402
from openstagebox.platform.paths import resource_root  # noqa: E402


MACOS_ARCHS = ("arm64", "x86_64")


def self_test(program: Path, arch: str | None = None) -> dict:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        alone = Path(tmp) / "usb drive é" / program.name          # a path with spaces and accents
        alone.parent.mkdir()
        if program.is_dir():
            shutil.copytree(program, alone, symlinks=True)
            exe = alone / "Contents/MacOS/OpenStagebox-Manager"
        else:
            exe = Path(shutil.copyfile(program, alone))
        keep = ("SYSTEMROOT", "SYSTEMDRIVE", "TEMP", "TMP", "LOCALAPPDATA", "USERPROFILE", "HOME", "PROGRAMDATA",
                "PROGRAMFILES", "PROGRAMFILES(X86)", "WINDIR", "TMPDIR")
        env = {k: v for k, v in os.environ.items() if k.upper() in keep}
        env["PATH"] = os.path.join(os.environ.get("SYSTEMROOT", ""), "System32") if os.name == "nt" else "/usr/bin:/bin"
        out = Path(tmp) / "result.json"
        prefix = ["arch", f"-{arch}"] if arch else []
        r = subprocess.run(prefix + [str(exe), "self-test", "--output", str(out)], env=env, cwd=tmp, timeout=180,
                           capture_output=True)
        if not out.exists():
            sys.exit(f"ERROR: the packaged program did not run (code {r.returncode}): {r.stderr.decode(errors='replace')}")
        result = json.loads(out.read_text("utf-8"))
        if r.returncode or result["result"] != "passed" or not result["packaged"] or result["version"] != __version__:
            sys.exit("ERROR: self-test failed\n" + json.dumps(result, indent=2))
        return result


def macos_architectures(program: Path) -> list[str]:
    """Every Mach-O file of the app must hold Apple silicon and Intel code."""
    from macholib.MachO import MachO
    from macholib.mach_o import CPU_TYPE_NAMES
    wanted, missing = set(MACOS_ARCHS), []
    for f in program.rglob("*"):
        if f.is_symlink() or not f.is_file():
            continue
        with f.open("rb") as h:
            if h.read(4) not in (b"\xca\xfe\xba\xbe", b"\xcf\xfa\xed\xfe", b"\xbe\xba\xfe\xca", b"\xfe\xed\xfa\xcf"):
                continue
        names = {CPU_TYPE_NAMES.get(h.header.cputype, "?") for h in MachO(str(f)).headers}
        names = {"arm64" if n == "ARM64" else "x86_64" if n == "x86_64" else n for n in names}
        if not wanted <= names:
            missing.append(f"{f.relative_to(program)}: {', '.join(sorted(names))}")
    if missing:
        sys.exit("ERROR: not built for " + " and ".join(MACOS_ARCHS) + ":\n  " + "\n  ".join(missing))
    return list(MACOS_ARCHS)


def content(program: Path) -> list[str]:
    """Names of everything that was packaged."""
    if program.is_dir():
        return [p.relative_to(program).as_posix() for p in program.rglob("*") if p.is_file()]
    from PyInstaller.archive.readers import CArchiveReader
    return [n.replace("\\", "/") for n in CArchiveReader(str(program)).toc]


def no_manufacturer_content(program: Path) -> int:
    """No packaged file may be one of the known manufacturer payloads."""
    factory = {h for f in Registry(resource_root()).factory.values() for r in f["releases"] for h in r["sha256"].values()}
    if program.is_dir():
        blobs = [p.read_bytes() for p in program.rglob("*") if p.is_file()]
    else:
        from PyInstaller.archive.readers import CArchiveReader
        arc = CArchiveReader(str(program))
        blobs = [b for n in arc.toc if (b := arc.extract(n))]
    if any(sha256_bytes(b) in factory for b in blobs if isinstance(b, bytes)):
        sys.exit("ERROR: manufacturer firmware found in the package")
    return len(blobs)


def main() -> None:
    program = Path(sys.argv[1]).resolve()
    archs = macos_architectures(program) if program.is_dir() else []
    result = self_test(program)
    for arch in archs:                                          # Intel code under Rosetta on an Apple silicon Mac
        if arch != platform.machine() and subprocess.run(["arch", f"-{arch}", "/usr/bin/true"]).returncode == 0:
            self_test(program, arch)
    names = content(program)
    for wanted in ("THIRD_PARTY_NOTICES.md", "resource-index.json"):
        if not any(n.endswith(wanted) for n in names):
            sys.exit(f"ERROR: {wanted} is not in the package")
    checked = no_manufacturer_content(program)
    reg = Registry(resource_root())
    published = program if program.is_file() else program.parent / "OpenStagebox-Manager-macos.zip"
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True) \
        if shutil.which("git") else None
    write_json(program.parent / "release-manifest.json", {
        "application": "OpenStagebox Manager", "version": __version__,
        "built": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "source_commit": os.environ.get("OPENSTAGEBOX_COMMIT") or (commit.stdout.strip() if commit else None) or None,
        "build_system": platform.platform(), "python": platform.python_version(),
        **({"architectures": archs} if archs else {}),
        "file": {"name": published.name, "size": published.stat().st_size, "sha256": sha256_file(published)},
        "packages": [{"id": p.id, "version": p.version, "build": p.build, "validation": p.validation,
                      "redistribution": p.redistribution, "sha256": p.sha256 if p.kind == "firmware" else p.files}
                     for p in reg.firmware + reg.drivers],
        "self_test": result["checks"]})
    files = [published, program.parent / "release-manifest.json"]
    (program.parent / "SHA256SUMS").write_bytes("".join(f"{sha256_file(f)}  {f.name}\n" for f in files).encode())
    print(json.dumps(result["checks"], indent=2))
    print(f"ok  {published.name}: {published.stat().st_size / 1e6:.1f} MB, {checked} packaged files checked")


if __name__ == "__main__":
    main()
