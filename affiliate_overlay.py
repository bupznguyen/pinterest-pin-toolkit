#!/usr/bin/env python3
"""Centered headline overlay for product/affiliate pins.

A simpler variant of pin_overlay.py: one headline line, auto-fitted,
centered near the top of the photo (sky/ceiling area), white text with a
dark stroke, optional translucent scrim behind the text for busy photos.

Headlines here avoid commas entirely — PIL misplaces a lone "," drawn
with stroke_width (it floats like an apostrophe); see pin_overlay.py for
the tracked-text engine that handles punctuation properly.

Config via environment variables:
  PIN_SRC_DIR   folder with source photos (default: ./src)
  PIN_OUT_DIR   output folder (default: ./out)
"""
import os
from PIL import Image, ImageDraw, ImageFont

SRC = os.environ.get("PIN_SRC_DIR", "./src")
OUT = os.environ.get("PIN_OUT_DIR", "./out")
os.makedirs(OUT, exist_ok=True)

FONT_B = os.environ.get(
    "PIN_FONT", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
ESPRESSO = (62, 47, 35)


def fit_font(draw, text, max_w, start_size, font_path=FONT_B):
    size = start_size
    while size > 12:
        f = ImageFont.truetype(font_path, size)
        bb = draw.textbbox((0, 0), text, font=f)
        if bb[2] - bb[0] <= max_w:
            return f
        size -= 4
    return ImageFont.truetype(font_path, 12)


def overlay_centered(src, dst, text, y_frac=0.045, scrim=False):
    img = Image.open(src).convert("RGB")
    W, H = img.size
    d = ImageDraw.Draw(img, "RGBA")
    f = fit_font(d, text, int(W * 0.90), int(H * 0.055))
    bb = d.textbbox((0, 0), text, font=f)
    y = int(H * y_frac)
    sw = max(2, int(f.size * 0.06))
    if scrim:
        d.rectangle([0, y - 18, W, y + (bb[3] - bb[1]) + 18],
                    fill=(30, 26, 22, 140))
    d.text((W / 2, y), text, font=f, fill="white",
           stroke_width=sw, stroke_fill=ESPRESSO, anchor="ma")
    img.save(dst, quality=92)
    print("saved", dst, img.size)


if __name__ == "__main__":
    # (source file, output file, headline, use scrim)
    jobs = [
        ("woven-basket.jpg", "woven-blanket-storage-basket-boho-living-room.jpg",
         "Beautiful Storage for Cozy Throws", False),
        ("pendant.jpg", "rattan-pendant-light-shade-boho-dining.jpg",
         "Warm Glow Woven Texture", False),
        ("plants.jpg", "black-fake-plants-dark-boho-bathroom-shelf.jpg",
         "Moody Greenery Zero Watering", True),
    ]
    for src, name, text, scrim in jobs:
        overlay_centered(os.path.join(SRC, src), os.path.join(OUT, name),
                         text, scrim=scrim)
    print("done")
