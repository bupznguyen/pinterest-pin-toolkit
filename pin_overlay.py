#!/usr/bin/env python3
"""Pinterest pin builder: photo + PIL headline overlay -> 1000x1500 pin.

The overlay engine used to produce a decor channel's weekly pin batches:
tracked (letter-spaced) display type with a thick stroke, placed in the
upper "wall area" of the photo so it never covers the subject.

Hard-won lessons baked in:
- PIL misplaces a lone "," or "-" drawn with stroke_width (it floats like
  an apostrophe). draw_tracked() therefore always draws those characters
  glued to their preceding character.
- Output filenames are keyword slugs (see seo_filenames.py) — Pinterest
  reads the filename as an SEO signal.
- Every pin ships with alt text; the builder writes alt-texts.md next to
  the images.

Config via environment variables:
  PIN_FONT   path to a display .ttf (default: ./fonts/display.ttf)
  PIN_DIR    folder with source photos + output (default: ./pins)
"""
from PIL import Image, ImageDraw, ImageFont
import os

OUT = os.environ.get("PIN_DIR", "./pins")
FONT = os.environ.get("PIN_FONT", "./fonts/display.ttf")

W, H = 1000, 1500
INK = "#161616"


def font(sz):
    return ImageFont.truetype(FONT, sz)


def tracked_width(draw, text, fnt, tracking):
    widths = [draw.textlength(ch, font=fnt) for ch in text]
    return sum(widths) + tracking * fnt.size * (len(text) - 1)


def draw_tracked(draw, cx, y_top, text, fnt, fill, stroke_w, stroke_fill,
                 tracking=0.10):
    # NOTE: PIL misplaces a lone "," or "-" drawn with stroke_width (it
    # floats like an apostrophe), so a comma/hyphen is always drawn glued
    # to its preceding character.
    widths = [draw.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + tracking * fnt.size * (len(text) - 1)
    x = cx - total / 2
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if i + 1 < n and text[i + 1] in ",-":
            draw.text((x, y_top), ch + text[i + 1], font=fnt, fill=fill,
                      stroke_width=stroke_w, stroke_fill=stroke_fill,
                      anchor="lt")
            x += widths[i] + widths[i + 1] + tracking * fnt.size * 2
            i += 2
        else:
            draw.text((x, y_top), ch, font=fnt, fill=fill,
                      stroke_width=stroke_w, stroke_fill=stroke_fill,
                      anchor="lt")
            x += widths[i] + tracking * fnt.size
            i += 1


def fit_size(draw, text, max_w, start=140, tracking=0.10):
    sz = start
    while sz > 40 and tracked_width(draw, text, font(sz), tracking) > max_w:
        sz -= 4
    return sz


def headline_block(img, lines, center_y, cx=W / 2, max_w=900, start=140,
                   fill="white", stroke_fill=INK, stroke_ratio=11,
                   tracking=0.10):
    draw = ImageDraw.Draw(img)
    sizes = [fit_size(draw, ln, max_w, start, tracking) for ln in lines]
    sz = min(sizes)
    fnt = font(sz)
    line_h = int(sz * 1.28)
    sw = max(2, sz // stroke_ratio)
    y = center_y - (len(lines) * line_h) / 2
    for ln in lines:
        draw_tracked(draw, cx, y, ln, fnt, fill, sw, stroke_fill, tracking)
        y += line_h


def photo_pin(src_name, dst_name, lines, center_y, **kw):
    src = os.path.join(OUT, src_name)
    img = Image.open(src).convert("RGB").resize((W, H), Image.LANCZOS)
    headline_block(img, lines, center_y, **kw)
    img.save(os.path.join(OUT, dst_name), "JPEG", quality=92)
    print("saved", dst_name, img.size)


if __name__ == "__main__":
    # Example jobs: (source photo, keyword-slug output, headline lines,
    # vertical centre of the headline block). Adjust per photo so the
    # headline sits on a plain area and never covers the subject.
    photo_pin("photo-1.webp", "renter-friendly-maximalist-living-room.jpg",
              ["NO PAINT, NO DRILL,", "ALL FUN"], 170, cx=420, max_w=680,
              fill=INK, stroke_fill="white")
    photo_pin("photo-2.webp", "maximalist-small-apartment-pattern-layering.jpg",
              ["SMALL SPACE,", "BIG PERSONALITY"], 200,
              fill=INK, stroke_fill="white")

    alts = {
        "renter-friendly-maximalist-living-room.jpg":
            "Maximalist rental living room with striped peel-and-stick "
            "wallpaper, a gallery wall of botanical prints and a colorful "
            "patterned sofa",
        "maximalist-small-apartment-pattern-layering.jpg":
            "Small apartment corner with a velvet loveseat, floral "
            "cushions, a polka-dot throw and a striped rug",
    }
    with open(os.path.join(OUT, "alt-texts.md"), "w") as f:
        f.write("# Alt texts\n\n")
        for k, v in alts.items():
            f.write(f"- `{k}`: {v}\n")
    print("saved alt-texts.md")
