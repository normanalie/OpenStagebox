#!/usr/bin/env python3
"""Front panel picture of the SD8 control panel, from PNG to the BMP the DLL includes.

    python3 png_to_bmp.py sd8_face.png sd8_face.bmp

The S16 picture uses it too. The PNG is already at display size (SD8: 1152 pixels wide, 0.75 of the 1536 x 514 coordinate system of
devices/sd8/panel.c). The BMP is 24-bit, top-down, without resolution, the layout Windows reads
with StretchDIBits. Standard library only, and the output is the same on every computer, so that
the driver build stays reproducible.
"""
import argparse
import struct
import zlib


def read_png(data: bytes) -> tuple[int, int, list[bytes]]:
    """Rows of 8-bit RGB or RGBA pixels, without interlacing; alpha is dropped."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit("not a PNG file")
    pos, idat, head = 8, b"", None
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat += body
        elif kind == b"IEND":
            break
    width, height, depth, color, _, _, interlace = head
    if depth != 8 or color not in (2, 6) or interlace:
        raise SystemExit("only 8-bit RGB or RGBA PNG without interlacing")
    bpp = 3 if color == 2 else 4
    raw, stride, rows, prev = zlib.decompress(idat), width * bpp, [], bytearray(width * bpp)
    for y in range(height):
        kind, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b, c = prev[i], prev[i - bpp] if i >= bpp else 0
            if kind == 1:
                line[i] = (line[i] + a) & 255
            elif kind == 2:
                line[i] = (line[i] + b) & 255
            elif kind == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prev = line
        rows.append(bytes(line) if bpp == 3 else bytes(v for i, v in enumerate(line) if i % 4 != 3))
    return width, height, rows


def bmp(width: int, height: int, rows: list[bytes]) -> bytes:
    pad = b"\0" * (-width * 3 % 4)
    pixels = b""
    for r in rows:                                  # RGB to BGR
        line = bytearray(r)
        line[0::3], line[2::3] = r[2::3], r[0::3]
        pixels += bytes(line) + pad
    info = struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 24, 0, len(pixels), 0, 0, 0, 0)
    return struct.pack("<2sIHHI", b"BM", 14 + len(info) + len(pixels), 0, 0, 14 + len(info)) + info + pixels


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("png")
    p.add_argument("bmp")
    a = p.parse_args()
    with open(a.png, "rb") as f:
        w, h, rows = read_png(f.read())
    with open(a.bmp, "wb") as f:
        f.write(bmp(w, h, rows))


if __name__ == "__main__":
    main()
