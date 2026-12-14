#!/usr/bin/env python3
"""Original drawing of an 8-in / 8-out stagebox front panel, used by the SD8 control panel.

    python3 generate_front_panel.py --bmp sd8_face.bmp --icon sd8_icon.png

Everything is drawn here from simple shapes: no photograph, no manufacturer logo, no font file.
Only the positions of the connectors and lamps matter: devices/sd8/panel.c draws its controls at
the same coordinates (pixels of a 1536 x 514 picture). Standard library only, and the output is
the same on every computer, so that the driver build stays reproducible.
"""
import argparse
import math
import struct
import zlib

WIDTH, HEIGHT = 1536, 514                       # coordinate system shared with panel.c
JACK_X = (397, 527, 657, 787, 917, 1047, 1176, 1306)
IN_Y, OUT_Y, BODY_BOTTOM = 184, 325, 440

INK, DIM = (176, 180, 186), (120, 124, 130)
# Strokes of each character on a grid 4 wide and 6 high.
FONT = {
    "0": ["03 01 10 30 41 45 36 16 05 03"], "1": ["11 20 26", "16 36"], "2": ["01 10 30 41 42 06 46"],
    "3": ["00 40 22 32 43 45 36 16 05"], "4": ["36 30 04 44"], "5": ["40 00 02 32 43 45 36 06"],
    "6": ["30 10 01 05 16 36 45 43 32 02"], "7": ["00 40 16"],
    "8": ["12 01 10 30 41 32 12 03 05 16 36 45 43 32"],
    "A": ["06 20 46", "14 34"], "B": ["00 06 36 45 43 32 02", "32 41 30 00"], "D": ["00 06 26 44 42 20 00"],
    "E": ["40 00 06 46", "03 33"], "G": ["41 30 10 01 05 16 36 45 43 23"], "N": ["06 00 46 40"],
    "O": ["01 05 16 36 45 41 30 10 01"], "P": ["06 00 30 41 42 33 03"], "S": ["41 30 10 01 12 32 43 45 36 16 05"],
    "T": ["00 40", "20 26"], "U": ["00 05 16 36 45 40"], "X": ["00 46", "40 06"], " ": [],
}


class Canvas:
    def __init__(self, width):
        self.k = width / WIDTH
        self.w, self.h = width, math.ceil(HEIGHT * self.k)
        self.px = [[(255, 255, 255)] * self.w for _ in range(self.h)]

    def shape(self, box, distance, color, alpha=1.0):
        """Fill where distance(x, y) < 0 with a one-pixel soft edge. color: RGB or function of (x, y)."""
        k = self.k
        x0, y0, x1, y1 = box
        for j in range(max(0, int(y0 * k) - 1), min(self.h, int(y1 * k) + 2)):
            row, y = self.px[j], (j + 0.5) / k
            for i in range(max(0, int(x0 * k) - 1), min(self.w, int(x1 * k) + 2)):
                x = (i + 0.5) / k
                a = alpha * min(1.0, max(0.0, 0.5 - distance(x, y) * k))
                if a > 0:
                    c = color(x, y) if callable(color) else color
                    row[i] = tuple(int(p + (q - p) * a + 0.5) for p, q in zip(row[i], c))

    def disc(self, x, y, r, color, alpha=1.0):
        self.shape((x - r, y - r, x + r, y + r), lambda u, v: math.hypot(u - x, v - y) - r, color, alpha)

    def ring(self, x, y, r, width, color, alpha=1.0):
        m = r + width
        self.shape((x - m, y - m, x + m, y + m), lambda u, v: abs(math.hypot(u - x, v - y) - r) - width / 2,
                   color, alpha)

    def box(self, x0, y0, x1, y1, r, color, alpha=1.0):
        cx, cy, hw, hh = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 - r, (y1 - y0) / 2 - r

        def d(u, v):
            a, b = abs(u - cx) - hw, abs(v - cy) - hh
            return math.hypot(max(a, 0), max(b, 0)) + min(max(a, b), 0) - r
        self.shape((x0, y0, x1, y1), d, color, alpha)

    def line(self, xa, ya, xb, yb, width, color, alpha=1.0):
        n = (xb - xa) ** 2 + (yb - ya) ** 2 or 1

        def d(u, v):
            t = min(1, max(0, ((u - xa) * (xb - xa) + (v - ya) * (yb - ya)) / n))
            return math.hypot(u - xa - t * (xb - xa), v - ya - t * (yb - ya)) - width / 2
        self.shape((min(xa, xb) - width, min(ya, yb) - width, max(xa, xb) + width, max(ya, yb) + width), d, color, alpha)

    def text(self, s, x, y, size, color, width):
        """Centred on x, from y (top) downwards."""
        u = size / 6
        x -= (len(s) * 5.6 - 1.6) * u / 2
        for c in s:
            for stroke in FONT[c]:
                p = [(x + int(q[0]) * u, y + int(q[1]) * u) for q in stroke.split()]
                for a, b in zip(p, p[1:]):
                    self.line(*a, *b, width, color)
            x += 5.6 * u


def draw(width):
    c = Canvas(width)

    def panel(x, y):
        g = 62 - 22 * y / BODY_BOTTOM           # depends on y only: panel.c copies a column of it
        return g, g, g + 2
    c.box(84, 14, 1452, 424, 6, panel)
    c.line(96, 30, 1440, 30, 1.2, (104, 104, 108))
    c.box(84, 408, 1452, 424, 3, (26, 26, 28))
    for x0, x1, bar in ((2, 94, 80), (1442, 1534, 1456)):
        c.box(x0, 2, x1, BODY_BOTTOM - 4, 16, lambda x, y: (24 + y / 40, 24 + y / 40, 26 + y / 40))
        c.box(bar - 12, 52, bar + 12, 386, 12, (12, 12, 13))
        c.box(bar - 8, 58, bar + 8, 380, 8, lambda x, y, b=bar: (205 - 11 * abs(x - b + 2),) * 3)

    c.text("OPENSTAGEBOX", 560, 58, 26, INK, 4)
    c.text("SD8", 800, 58, 26, DIM, 3.4)

    c.disc(168, 77, 6, (255, 160, 40))          # power lamp
    c.disc(233, 77, 6, (70, 215, 90))           # port A lamp
    c.disc(268, 77, 6, (90, 90, 94))            # port B lamp, covered by panel.c
    c.text("AES50", 252, 48, 13, INK, 2.2)
    c.text("A", 233, 92, 11, INK, 2)
    c.text("B", 268, 92, 11, INK, 2)

    c.box(152, 112, 282, 302, 10, (84, 90, 96))  # two network sockets and the USB socket
    for y in (124, 217):
        c.box(180, y, 256, y + 74, 4, (196, 200, 204))
        c.box(192, y + 14, 244, y + 60, 3, (20, 20, 22))
        for i in range(8):
            c.line(199 + 5.4 * i, y + 18, 199 + 5.4 * i, y + 32, 2, (190, 160, 70))
    c.box(194, 316, 242, 370, 4, (196, 200, 204))
    c.box(205, 328, 231, 358, 6, (20, 20, 22))

    for n, x in enumerate(JACK_X, 1):
        for y in (IN_Y, OUT_Y):
            c.disc(x, y + 2, 55, (18, 18, 20), 0.7)
            c.disc(x, y, 52, (34, 34, 37))
            c.ring(x, y, 50, 2.5, (74, 74, 79))
            for s in (-1, 1):
                c.disc(x + 46 * s, y + 47 * s, 10, (58, 58, 62))
                c.line(x + 46 * s - 4, y + 47 * s + 4, x + 46 * s + 4, y + 47 * s - 4, 2.4, (20, 20, 22))
        c.disc(x, IN_Y, 38, (22, 22, 24))        # combo input: three contacts around a jack
        c.disc(x, IN_Y, 13, (52, 52, 56))
        c.disc(x, IN_Y, 9, (6, 6, 8))
        for a in (90, 210, 330):
            c.disc(x + 24 * math.cos(math.radians(a)), IN_Y + 24 * math.sin(math.radians(a)), 5, (6, 6, 8))
        c.disc(x, OUT_Y, 38, (14, 14, 16))       # XLR output: three pins
        for dx, dy in ((-18, -2), (18, -2), (0, -19)):
            c.disc(x + dx, OUT_Y + dy, 4, (214, 216, 220))
        c.text(str(n), x + 53, 125, 13, INK, 2.2)
        c.text(f"OUT {n}", x + 30, 254, 13, INK, 2.2)
    return c


def save_bmp(c, path):
    pad = bytes(-3 * c.w % 4)
    rows = b"".join(bytes(v for r, g, b in row for v in (b, g, r)) + pad for row in reversed(c.px))
    head = struct.pack("<2sIHHIIiiHHIIiiII", b"BM", 54 + len(rows), 0, 0, 54, 40, c.w, c.h, 1, 24, 0, len(rows),
                       2835, 2835, 0, 0)
    open(path, "wb").write(head + rows)


def save_png(c, path):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    # Stored (uncompressed) blocks: the bytes must not depend on the zlib version.
    raw = b"".join(b"\0" + bytes(v for p in row for v in p) for row in c.px)
    parts = [raw[i:i + 65535] for i in range(0, len(raw), 65535)]
    z = b"\x78\x01" + b"".join(struct.pack("<BHH", i == len(parts) - 1, len(p), len(p) ^ 0xFFFF) + p
                               for i, p in enumerate(parts)) + struct.pack(">I", zlib.adler32(raw))
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", c.w, c.h, 8, 2, 0, 0, 0))
                           + chunk(b"IDAT", z) + chunk(b"IEND", b""))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bmp", help="panel background, 1152 pixels wide")
    ap.add_argument("--icon", help="inventory icon, 256 pixels wide")
    a = ap.parse_args()
    if a.bmp:
        save_bmp(draw(1152), a.bmp)
    if a.icon:
        save_png(draw(256), a.icon)


if __name__ == "__main__":
    main()
