#!/usr/bin/env python3
"""Neutral S16 front panel, drawn by this script: no manufacturer picture.

    python3 neutral_face.py face.bmp

It lets anyone build and test the S16 module without a picture of the stagebox. Same size and same
connector positions as devices/s16/panel.c expects (1600 x 426, 0.8 of 2000 x 533). It has no text:
do not use it for a module meant for LV1.
"""
import sys

from png_to_bmp import bmp

W, H, K = 1600, 426, 0.8
IN_X, OUT_X = (167, 275, 383, 490, 598, 706, 814, 922), (1080, 1188, 1296, 1404, 1511, 1619, 1727, 1835)
XLR = [(x, y) for y in (119, 281) for x in IN_X] + [(x, 281) for x in OUT_X]


def main():
    rows = [bytearray(bytes((58, 58, 60)) * W if y < 296 else bytes((235, 235, 235)) * W) for y in range(H)]
    for cx, cy in ((x * K, y * K) for x, y in XLR):
        for y in range(int(cy - 38), int(cy + 39)):
            for x in range(int(cx - 38), int(cx + 39)):
                d = (x - cx) ** 2 + (y - cy) ** 2
                if d < 37 ** 2:
                    rows[y][3 * x:3 * x + 3] = bytes((20, 20, 22) if d < 34 ** 2 else (95, 95, 98))
    with open(sys.argv[1], "wb") as f:
        f.write(bmp(W, H, [bytes(r) for r in rows]))


if __name__ == "__main__":
    main()
