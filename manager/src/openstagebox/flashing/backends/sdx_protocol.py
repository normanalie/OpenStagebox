"""SD8/SD16 and S16 USB update protocol: pure functions, no I/O.

The only implementation of this protocol in the project: tools/flashing/sd8_flash.py uses it too.
tests/test_protocol.py checks it against the reports of the flasher that programmed a real revision A
SD8. Memory rule of revision A: docs/hardware/behringer/sd8/flash-memory.md.

  Output report: 64 bytes, report ID 0 included:
      00 'F' '*' page_lo page_hi chunk(0..35) data[57] 00
  A page is 2048 bytes + checksum (u16 LE) + 2 bytes of padding = 36 chunks of 57 bytes.
  Acknowledge: 'F' '+' page_lo page_hi.   End and restart: 00 'F' '*' 'G' 00 FF.
"""
from __future__ import annotations

import struct

FPGA_PAGE_BASE = 0x1000
CONTROLLER_PAGE_BASE = 4
CONTROLLER_SIZE = 0x3000
PAGE = 0x800
CHUNK = 57
CHUNKS = 36
FINISH = bytes(1) + b"F*G\x00\xff" + bytes(58)

# Revision A update mode. A larger length field erases the whole memory, and writing page n also
# ANDs its content into page ghost_page(n). Both are neutralised by capping the length field (the
# FPGA ignores it) and by ordering the pages.
PLAIN_PAGES = 250          # up to here, the manufacturer's own order is used
LENGTH_CAP = 510716        # largest length field known not to erase everything


def checksum(page: bytes) -> int:
    c = 0
    for i, b in enumerate(page):
        x = i ^ c
        t = (x * 2) if (c & 0x8000) else ((~x) * 2 + 1)
        c = (t + b) & 0xFFFF
    return c


def page_reports(number: int, data: bytes) -> list[bytes]:
    if len(data) > PAGE:
        raise ValueError("page too long")
    body = data.ljust(PAGE, b"\0")
    body += struct.pack("<HH", checksum(body), 0)
    return [(struct.pack("<B2sHB", 0, b"F*", number, c) + body[c * CHUNK:(c + 1) * CHUNK]).ljust(64, b"\0")
            for c in range(CHUNKS)]


def is_ack(report: bytes, number: int) -> bool:
    if report[:1] == b"\0":           # some systems keep the report ID
        report = report[1:]
    return report[:4] == struct.pack("<2sH", b"F+", number)


def fpga_pages(image: bytes, length_cap: int = LENGTH_CAP) -> list[tuple[int, bytes]]:
    """(page number, data) in natural order. Page 0 starts with the length field."""
    length = len(image) if len(image) + 4 <= PLAIN_PAGES * PAGE else min(len(image), length_cap)
    stream = struct.pack(">I", length) + image
    return [(FPGA_PAGE_BASE + i // PAGE, stream[i:i + PAGE]) for i in range(0, len(stream), PAGE)]


def ghost_page(n: int) -> int:
    """Page also written, by AND, when page n is written on revision A."""
    return ((n >> 4) & 0xF) << 5 | (n & 0x1F)


def _depth(n: int, total: int) -> int:
    d = 0
    while (g := ghost_page(n)) != n and g < total:
        n, d = g, d + 1
    return d


def send_order(pages: list[tuple[int, bytes]]) -> list[tuple[int, bytes]]:
    """Every page goes before the page it damages, whose own write erases the damage.
    Page 0 is also sent first, as in every validated programming run."""
    if len(pages) <= PLAIN_PAGES:
        return pages
    total = len(pages)
    rank = sorted(range(total), key=lambda n: (-_depth(n, total), n))
    return [pages[0]] + [pages[n] for n in rank]


def controller_pages(blob: bytes) -> list[tuple[int, bytes]]:
    if len(blob) != CONTROLLER_SIZE:
        raise ValueError("controller file must be exactly 0x3000 bytes")
    return [(CONTROLLER_PAGE_BASE + k, blob[k * PAGE:(k + 1) * PAGE]) for k in range(CONTROLLER_SIZE // PAGE)]


def strip_bit_header(data: bytes) -> bytes:
    """Raw configuration stream of a Xilinx .bit file (or the data itself if it has no header)."""
    if data[:2] != b"\x00\x09":
        return data
    p = 13
    while p < len(data):
        key, p = data[p], p + 1
        if key == ord("e"):
            n = struct.unpack_from(">I", data, p)[0]
            raw = data[p + 4:p + 4 + n]
            if len(raw) != n:
                raise ValueError("truncated .bit file")
            return raw
        p += 2 + struct.unpack_from(">H", data, p)[0]
    raise ValueError("invalid .bit file")


def xilinx_idcode(image: bytes) -> int | None:
    i = image.find(b"\xaa\x99", 0, 0x200)
    j = image.find(b"\x31\xc2", i, i + 0x100) if i >= 0 else -1
    return struct.unpack_from(">I", image, j + 2)[0] if j >= 0 else None
