#!/usr/bin/env python3
"""Program a gateware on a Behringer SD8 (revision A) or S16 (Xilinx FPGA) over USB, from the command line.

    python3 tools/flashing/sd8_flash.py build/firmware/sd8/ise/top.bit --dry-run
    python3 tools/flashing/sd8_flash.py build/firmware/sd8/ise/top.bit
    python3 tools/flashing/sd8_flash.py --factory Behringer_SD8_SD16_Firmware.zip
    python3 tools/flashing/sd8_flash.py --device s16 build/firmware/s16/ise/flash.bit

For developers. Everyone else uses OpenStagebox Manager. Both share one implementation of the USB
protocol: manager/src/openstagebox/flashing.

Update mode, SD8: connect USB first, then power on. S16: hold CONFIG while you power it on, USB connected.
--dry-run opens no device.

Both stageboxes have the same FPGA, and an SD8 image must never go to an S16. An image is therefore for the SD8 unless
--device s16 says otherwise, a released file is recognised by its hash, and the USB identifier must match.
Needs hidapi (pip install hidapi), except for --dry-run.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from dataclasses import replace
from pathlib import Path

MANAGER = Path(__file__).resolve().parents[2] / "manager"
sys.path.insert(0, str(MANAGER / "src"))
from openstagebox.core.errors import ManagerError  # noqa: E402
from openstagebox.devices.base import identify  # noqa: E402
from openstagebox.flashing import factory  # noqa: E402
from openstagebox.flashing.backends import sdx_hid, sdx_protocol  # noqa: E402
from openstagebox.flashing.base import Image  # noqa: E402
from openstagebox.packages.registry import Registry  # noqa: E402

PARTITION = 512              # pages in the configuration memory: nothing larger exists
IDCODE = 0x02230093          # XC3S1400A, both stageboxes


def load(a, registry) -> tuple[str, Image]:
    device = f"behringer-{a.device}"
    if a.factory:
        f = factory.load(a.factory, registry.factory[device])
        if not registry.factory[device]["write_controller"]:
            f = replace(f, image=replace(f.image, controller=None))
        return f"Behringer firmware {f.version}, controller {f.controller_version}", f.image
    data = a.gateware.read_bytes()
    known = next((p for p in registry.firmware if p.sha256 == hashlib.sha256(data).hexdigest()), None)
    if known and known.device != device:
        raise ManagerError("WRONG_PACKAGE", f"{a.gateware.name} is {known.label}, not an image for the {a.device.upper()}")
    return a.gateware.name, Image(sdx_protocol.strip_bit_header(data), device)


def select(backend, registry, serial):
    found = [identify(r, registry.devices) for r in backend.scan()]
    if serial:
        found = [d for d in found if d.raw.serial == serial]
    if len(found) != 1:
        names = ", ".join(f"{d.name} {d.raw.serial}" for d in found) or "none"
        raise ManagerError("MULTIPLE_DEVICES" if found else "NO_DEVICE", f"stageboxes in update mode: {names}")
    if found[0].problem:
        raise ManagerError(found[0].problem, f"{found[0].raw.product!r} pid {found[0].raw.pid:04x}")
    return found[0]


def main(argv=None, api=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gateware", nargs="?", type=Path, help="ISE output (.bit or .bin) for the Xilinx revision")
    ap.add_argument("--factory", type=Path, metavar="FILE", help="official Behringer update (.zip or .exe): restores it")
    ap.add_argument("--device", choices=("sd8", "s16"), default="sd8", help="model the image is made for (default: sd8)")
    ap.add_argument("--dry-run", action="store_true", help="check the file and stop, without opening any device")
    ap.add_argument("--serial", help="USB serial number, when several stageboxes are connected")
    ap.add_argument("--allow-unproven-size", action="store_true",
                    help=f"accept more than {sdx_hid.MAX_PAGES} pages, the largest image proven on hardware")
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    a = ap.parse_args(argv)
    if bool(a.gateware) == bool(a.factory):
        ap.error("give one gateware file, or --factory")
    registry = Registry(MANAGER / "resources")
    backend = sdx_hid.SdxHidBackend(api)
    if a.allow_unproven_size:
        backend.max_pages = PARTITION
    try:
        label, image = load(a, registry)
        pages = len(sdx_protocol.fpga_pages(image.fpga))
        print(f"{label}: {len(image.fpga)} bytes, {pages} pages, SHA-256 {hashlib.sha256(image.fpga).hexdigest()}")
        if (found := sdx_protocol.xilinx_idcode(image.fpga)) != IDCODE:
            raise ManagerError("WRONG_PACKAGE", f"not an XC3S1400A configuration (IDCODE {found and hex(found)})")
        if pages > backend.max_pages:
            raise ManagerError("WRONG_PACKAGE", f"{pages} pages, at most {backend.max_pages} are proven. "
                                                "See --allow-unproven-size")
        if a.dry_run:
            print("dry run: no device opened")
            return 0
        device = select(backend, registry, a.serial)
        print(f"{device.name}, {device.revision.name}, controller {device.controller_version or 'not reported'}, serial {device.raw.serial}")
        print("This replaces the content of its configuration memory. Keep USB and mains connected.")
        if not a.yes and input("Type YES to program it: ") != "YES":
            print("cancelled, nothing written")
            return 3
        report = backend.program(device, image, lambda i, n, t: print(f"\r{t}: {i}/{n}   ", end="", flush=True))
    except (ManagerError, OSError) as e:
        print(f"\nERROR: {getattr(e, 'code', 'FILE')}: {getattr(e, 'detail', e)}", file=sys.stderr)
        return 1
    print(f"\n{report.detail}. Disconnect USB, then power the stagebox off and on.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
