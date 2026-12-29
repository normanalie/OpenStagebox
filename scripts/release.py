#!/usr/bin/env python3
"""Build a complete OpenStagebox release from a clean checkout.

    make release
    python3 scripts/release.py --firmware /path/to/openstagebox-sd8-1.1.2.bit
    python3 scripts/release.py --rebuild-firmware          (needs the ISE computer)

 1  retrieve the validated firmware, or rebuild it and compare its content with the manifest
 2  build the LV1 driver                          6  assemble the approved resources (allowlist)
 3  make its bundle                               7  run all tests
 4  validate the manifests                        8  build the portable application for this computer
 5  verify versions and SHA-256                   9  verify the packaged application, started alone
                                                 10  write release metadata and SHA256SUMS

Stops at the first missing, unknown or unauthorized file. Nothing is published, signed or tagged.
The firmware file is found with --firmware, or in the folder named by OPENSTAGEBOX_ARTIFACTS.
On Windows, the driver needs mingw-w64 and make, or --driver with a bundle built elsewhere: only the
hashes pinned in the manifest decide.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANAGER = ROOT / "manager"
OUT = ROOT / "build/release"
ISE_OUT = ROOT / "build/firmware/sd8/ise/top.bit"
WINDOWS = os.name == "nt"
sys.path.insert(0, str(MANAGER / "src"))
from openstagebox.flashing.backends.sdx_protocol import strip_bit_header  # noqa: E402
from openstagebox.packages.registry import Registry  # noqa: E402


def run(title: str, *cmd, cwd=ROOT, **env) -> None:
    print(f"\n== {title}", flush=True)
    if subprocess.run([str(c) for c in cmd], cwd=cwd, env=os.environ | env).returncode:
        sys.exit(f"RELEASE FAILED: {title}")


def firmware(a, pkg) -> Path:
    """The validated file itself. ISE writes the build time in the header, so a rebuilt file is
    only used as a proof: its configuration data must be the validated data."""
    released = a.firmware or Path(os.environ.get("OPENSTAGEBOX_ARTIFACTS", "/nonexistent")) / Path(pkg.path).name
    if not released.is_file():
        sys.exit(f"RELEASE FAILED: validated firmware {Path(pkg.path).name} not found: use --firmware or OPENSTAGEBOX_ARTIFACTS")
    if hashlib.sha256(released.read_bytes()).hexdigest() != pkg.sha256:
        sys.exit(f"RELEASE FAILED: {released} is not the file pinned in the manifest")
    if a.rebuild_firmware:
        run("1 rebuild the firmware", "make", "firmware", "DEVICE=sd8")
        if strip_bit_header(ISE_OUT.read_bytes()) != strip_bit_header(released.read_bytes()):
            sys.exit("RELEASE FAILED: these sources do not give the validated firmware. Validate the new one on "
                     "hardware and write its manifest first.")
        print("rebuilt configuration data identical to the validated firmware")
    return released.resolve()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--firmware", type=Path)
    ap.add_argument("--rebuild-firmware", action="store_true")
    ap.add_argument("--driver", type=Path, action="append", help="bundle built on another computer, once per module")
    ap.add_argument("--skip-firmware-tests", action="store_true",
                    help="no compiler or Icarus Verilog here (recorded in the release metadata)")
    a = ap.parse_args()
    py = sys.executable
    registry = Registry(MANAGER / "resources")
    (fw,) = registry.firmware
    if OUT.exists():
        shutil.rmtree(OUT)

    print("== 1 firmware")
    bit = firmware(a, fw)
    if not a.driver:
        run("2-3 LV1 drivers and bundles", "make", "driver", "TARGET=waves-lv1")
    bundles = [x for b in a.driver or [] for x in ("--driver", b.resolve())]      # default: the build above
    stage = OUT / "resources"
    env = {"OPENSTAGEBOX_RESOURCES": str(stage)}
    run("4-6 manifests, versions, hashes, approved resources", py, "scripts/prepare_resources.py", "--firmware", bit,
        *bundles, cwd=MANAGER, **env)
    run("7 publication rules", py, "scripts/check_publication.py")
    run("7 publication rules, staged resources", py, "scripts/check_publication.py", "--tree", stage)
    run("7 documentation links", py, "scripts/check_links.py")
    if not a.skip_firmware_tests:
        run("7 firmware tests and simulations", "make", "-C", "firmware/targets/sd8", "test")
    # The Manager scripts run its tests on the staged files, package, then verify the result alone.
    if WINDOWS:
        run("7-9 Manager", "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "scripts/build.ps1",
            "-Release", "-Python", py, cwd=MANAGER, **env)
    else:
        run("7-9 Manager", "./scripts/build_macos.sh", cwd=MANAGER, PYTHON=py, **env)

    print("\n== 10 release files")
    dist = MANAGER / "dist"
    app = dist / ("OpenStagebox-Manager.exe" if WINDOWS else "OpenStagebox-Manager-macos.zip")
    # The firmware is published on its own too, for the command-line tool (Linux, development).
    files = {app.name: app, Path(fw.path).name: bit, "THIRD_PARTY_NOTICES.md": MANAGER / "THIRD_PARTY_NOTICES.md"}
    manifest = json.loads((dist / "release-manifest.json").read_text("utf-8"))
    manifest["firmware_tests"] = "skipped on this computer" if a.skip_firmware_tests else "passed"
    manifest["firmware_rebuilt_identical"] = a.rebuild_firmware
    final = OUT / "files"
    final.mkdir()
    for name, src in files.items():
        shutil.copyfile(src, final / name)
    (final / "release-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", "utf-8")
    sums = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in sorted(final.iterdir()))
    (final / "SHA256SUMS").write_bytes(sums.encode())
    print(sums + f"RELEASE READY, NOT PUBLISHED: {final}")


if __name__ == "__main__":
    main()
