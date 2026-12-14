#!/usr/bin/env python3
"""Size that a .bit file takes in the SD8 configuration flash, and whether it may be programmed.

usage: image_size.py <top.bit>     exit code 0: usable, 1: too large, 3: larger than any proven image
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "manager/src"))
from openstagebox.flashing.backends import sdx_hid, sdx_protocol as p  # noqa: E402

image = p.strip_bit_header(Path(sys.argv[1]).read_bytes())
pages = len(p.fpga_pages(image))
print(f"{sys.argv[1]}: {len(image)} bytes in flash, {pages} pages of 2 KiB "
      f"(proven on hardware: {sdx_hid.MAX_PAGES})")
if pages > 512:
    sys.exit("image too large for the 1 MiB flash")
if pages > sdx_hid.MAX_PAGES:
    print("LARGER THAN ANY PROVEN IMAGE: tools/flashing/sd8_flash.py --allow-unproven-size", file=sys.stderr)
    sys.exit(3)
