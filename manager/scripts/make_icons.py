#!/usr/bin/env python3
"""Application icon: an audio level. Own drawing. Writes resources/assets/icon.*"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "resources/assets"
S = 1024


def draw() -> Image.Image:
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((64, 64, 960, 960), 200, fill="#1f242c")
    for i, h in enumerate((90, 250, 420, 190, 340, 130)):
        x = 212 + i * 120
        d.rounded_rectangle((x - 30, 512 - h / 2 - 30, x + 30, 512 + h / 2 + 30), 30, fill="#7aa7f8")
    return im


OUT.mkdir(parents=True, exist_ok=True)
icon = draw()
icon.resize((256, 256), Image.LANCZOS).save(OUT / "icon.png")
icon.save(OUT / "icon.ico", sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])
icon.save(OUT / "icon.icns")

tick = Image.new("RGBA", (72, 72), (0, 0, 0, 0))          # check box mark
ImageDraw.Draw(tick).line([(17, 38), (31, 52), (56, 21)], fill="#0d1a12", width=10, joint="curve")
tick.save(OUT / "check.png")
