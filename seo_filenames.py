#!/usr/bin/env python3
"""SEO filename + alt-text helpers for Pinterest pins.

Pinterest reads six signals per pin — title, description, destination
URL, landing-page meta description, OCR of the text on the image, and
visual object recognition — and the uploaded file's name is part of the
page context it indexes. So pins are never uploaded as IMG_1234.jpg:
the filename is a lowercase keyword slug describing the image.

Usage:
    python3 seo_filenames.py "Striped Ceiling Small Bedroom Ideas"
    -> striped-ceiling-small-bedroom-ideas.jpg
"""
import re
import sys
import unicodedata


def slugify(text: str, ext: str = ".jpg") -> str:
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii").lower()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    text = re.sub(r"-{2,}", "-", text)
    return text[:80].rstrip("-") + ext


def alt_text(subject: str, details: str, setting: str) -> str:
    """One-sentence alt text: subject + visible details + setting.

    Alt text is both an accessibility feature and an SEO signal —
    describe what is actually in the image, keyword-first, no stuffing.
    """
    return f"{subject} with {details} in {setting}"


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(slugify(" ".join(sys.argv[1:])))
    else:
        demo = "Renter Friendly Maximalist Living Room"
        print(slugify(demo))
        print(alt_text(
            "Maximalist rental living room",
            "red-and-cream striped peel-and-stick wallpaper, a gallery "
            "wall of botanical prints and a colorful patterned sofa",
            "a small city apartment"))
