#!/usr/bin/env python3
"""Assemble the resources embedded in the Manager into an isolated staging folder.

    prepare_resources.py                                stage from the default build outputs
    prepare_resources.py --firmware sd8.bit --firmware s16.bit --driver "SD8 Control.bundle"
    prepare_resources.py --check                        verify an existing staging folder only

Sources of truth:
  firmware   build outputs of firmware/targets/, or the released files given with --firmware (once per model) or
             found in the folder named by OPENSTAGEBOX_ARTIFACTS
  driver     build output of drivers/waves-lv1 (make driver TARGET=waves-lv1), or --driver
  the rest   manager/resources, tracked: icons, device definitions, manifests

Nothing is compiled here. The hashes pinned in the manifests decide what is accepted: an artifact
from another build is refused until its manifest is updated on purpose (--accept-driver after a
review of the driver; by hand for a firmware, which must be validated on hardware first). Only the
names listed here and in the manifests are packaged: anything else stops the build.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
sys.path.insert(0, str(ROOT / "src"))
from openstagebox.core.fsutil import sha256_bytes, sha256_file, tree_hashes, write_json  # noqa: E402
from openstagebox.flashing.backends import sdx_hid, sdx_protocol  # noqa: E402
from openstagebox.packages.registry import INDEX, Registry  # noqa: E402
from openstagebox.platform.paths import STAGED  # noqa: E402

TRACKED = ROOT / "resources"
ALLOWED = {
    *(f"assets/{n}" for n in ("check.png", "icon.icns", "icon.ico", "icon.png", "sd8_soundgrid.png", "s16_soundgrid.png")),
    *(f"devices/{n}.json" for n in ("sd8", "sd16", "s16", "s32", "dl8", "dl16", "dl32")),
    "manifests/factory-sd8.json", "manifests/factory-s16.json", "manifests/firmware-sd8-1.1.2.json",
    "manifests/firmware-s16-1.1.1.json", "manifests/driver-waves-lv1-sd8-1.1.2.0.json",
    "manifests/driver-waves-lv1-s16-1.0.1.0.json",
}
DRIVER_BUILDS = REPO / "drivers/waves-lv1/build"          # bundle/SD8 Control.bundle, s16/bundle/S16 Control.bundle
FIRMWARE_BUILDS = {"behringer-sd8": REPO / "build/firmware/sd8/ise/top.bit", "behringer-s16": REPO / "build/firmware/s16/ise/flash.bit"}
# Second barrier: names that must never be embedded, whatever the lists say.
FORBIDDEN_NAMES = re.compile(r"(behringer|midas).*firmware|mcu_app|fpga_xc3s|fpga_lfe5"
                             r"|\.(pcap|pcapng|key|pem|pfx|p12|raw|log|c|h|v|i64|gpr|zip|exe)$", re.I)


def fail(msg: str) -> None:
    sys.exit(f"ERROR: {msg}")


def stage_tracked(res: Path) -> None:
    found = {p.relative_to(TRACKED).as_posix() for p in TRACKED.rglob("*") if p.is_file() and p.name != ".DS_Store"}
    if found != ALLOWED:
        fail(f"manager/resources does not match the allowlist: {sorted(found ^ ALLOWED)}")
    if res == TRACKED or TRACKED in res.parents:
        fail("the staging folder must be outside manager/resources")
    if res.exists():
        if any(res.iterdir()) and not (res / "manifests").is_dir():
            fail(f"{res} is not a staging folder: refusing to replace it")
        shutil.rmtree(res)
    for rel in sorted(ALLOWED):
        (res / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(TRACKED / rel, res / rel)


def find_firmware(p, explicit: list[Path]) -> Path:
    """The file that has the pinned hash, among the known places."""
    folder = os.environ.get("OPENSTAGEBOX_ARTIFACTS")
    places = explicit or [*([Path(folder) / Path(p.path).name] if folder else []), FIRMWARE_BUILDS[p.device]]
    for f in places:
        if f.is_file() and sha256_file(f) == p.sha256:
            return f
    seen = "; ".join(f"{f}: {'other content' if f.is_file() else 'missing'}" for f in places)
    fail(f"no file matches {p.id} ({p.sha256[:16]}...). {seen}. Give the released file with --firmware or "
         "OPENSTAGEBOX_ARTIFACTS; a new build needs its own reviewed manifest.")


def stage_firmware(res: Path, explicit: list[Path]) -> None:
    for p in Registry(res).firmware:
        source = find_firmware(p, explicit)
        p.file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, p.file)
        print(f"firmware {p.id} <- {source}")


def stage_driver(res: Path, source: Path, accept: bool) -> None:
    if not source.is_dir():
        fail(f"{source} not found: run `make driver TARGET=waves-lv1` first")
    name, d = next(((p.name, d) for p in (res / "manifests").glob("driver-waves-lv1-*.json")
                    if (d := json.loads(p.read_text("utf-8")))["bundle"] == source.name), (None, None))
    if not d:
        fail(f"no manifest for {source.name}")
    files = tree_hashes(source)
    if files.keys() != d["files"].keys():
        fail(f"unexpected bundle content: {sorted(files.keys() ^ d['files'].keys())}")
    if d["files"] != files:
        if not accept:
            changed = [f for f in files if files[f] != d["files"][f]]
            fail(f"{source} differs from {name}: {changed}. Another compiler version changes the DLL. "
                 "Review the build, then use --accept-driver.")
        d["files"] = files
        for folder in (TRACKED, res):
            write_json(folder / "manifests" / name, d)
    shutil.copytree(source, res / d["path"], copy_function=shutil.copyfile)
    print(f"driver {d['id']} <- {source} ({len(files)} files)")


def check(res: Path) -> None:
    """Everything the release depends on. Stops at the first problem."""
    reg = Registry(res)
    factory = {h for f in reg.factory.values() for r in f["releases"] for h in r["sha256"].values()}
    wanted = ALLOWED | {INDEX} | {p.path for p in reg.firmware} | {f"{p.path}/{f}" for p in reg.drivers for f in p.files}
    for p in sorted(res.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(res).as_posix()
        data = p.read_bytes()
        if rel not in wanted:
            fail(f"{rel} is not on the allowlist")
        if p.is_symlink() or FORBIDDEN_NAMES.search(p.name) or sha256_bytes(data) in factory:
            fail(f"{rel} must not be distributed")
        if rel.startswith("firmware/") and sha256_bytes(sdx_protocol.strip_bit_header(data)) in factory:
            fail(f"{rel} contains the manufacturer firmware")
    if missing := [r for r in sorted(wanted - {INDEX}) if not (res / r).is_file()]:
        fail(f"missing: {missing}")
    for p in reg.firmware:
        img = p.firmware_image()
        idcode = sdx_protocol.xilinx_idcode(img)
        device = next((d for d in reg.devices if d.id == p.device), None)
        if not device or not device.enabled:
            fail(f"{p.id}: device {p.device} is not enabled")
        for rev in p.revisions:
            r = next((r for r in device.revisions if r.id == rev), None)
            if not r or not r.supported or r.fpga_idcode != idcode:
                fail(f"{p.id}: not compatible with revision {rev}")
        pages = len(sdx_protocol.fpga_pages(img))
        if pages > sdx_hid.MAX_PAGES:
            fail(f"{p.id}: {pages} pages, at most {sdx_hid.MAX_PAGES} are proven on hardware")
        print(f"ok  {p.id}: {p.size} bytes, {pages} pages, {p.sha256[:16]}")
    for p in reg.drivers:
        p.verify()
        wfi = next(v for v in p.file.rglob("*.wfi")).read_bytes()
        m = re.search(rb'<version value="([0-9.]+)"/>', wfi)
        if not m or m[1].decode() not in p.compatible_firmware:
            fail(f"{p.id}: the firmware version announced to LV1 is not a compatible one")
        print(f"ok  {p.id}: {len(p.files)} files, tried with LV1 {', '.join(p.validated_lv1_versions) or '(none)'}")
    for p in reg.firmware:
        if not any(reg.compatible(p, d) for d in reg.drivers):
            fail(f"{p.id}: no compatible driver")


def write_index(res: Path) -> None:
    files = {k: v for k, v in tree_hashes(res).items() if k != INDEX}
    write_json(res / INDEX, {"files": files})
    print(f"index: {len(files)} files in {res}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--firmware", type=Path, action="append", help="released gateware (.bit), once per model")
    ap.add_argument("--driver", type=Path, action="append", help="compiled LV1 module (.bundle folder), once per module")
    ap.add_argument("--accept-driver", action="store_true", help="pin the hashes of a new, reviewed driver build")
    ap.add_argument("--stage", type=Path, default=Path(os.environ.get("OPENSTAGEBOX_RESOURCES") or STAGED),
                    help="staging folder (replaced)")
    ap.add_argument("--check", action="store_true", help="verify the staging folder without changing it")
    a = ap.parse_args()
    res = a.stage.resolve()
    if a.check:
        check(res)
        if bad := Registry(res).verify_index():
            fail(f"resource index out of date: {bad}")
        return
    stage_tracked(res)
    stage_firmware(res, a.firmware or [])
    for source in a.driver or [DRIVER_BUILDS / "bundle/SD8 Control.bundle", DRIVER_BUILDS / "s16/bundle/S16 Control.bundle"]:
        stage_driver(res, source, a.accept_driver)
    check(res)
    write_index(res)


if __name__ == "__main__":
    main()
