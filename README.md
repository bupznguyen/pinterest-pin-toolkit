# Pinterest Pin Toolkit

The production toolkit behind two Pinterest decor channels run on a
steady cadence of 2 pins/day/channel: weekly themed batches built with
Python + PIL, keyword-named files, alt text on every pin, and scheduling
through Pinterest's native scheduler / official API only.

## Tools

| File | What it does |
| --- | --- |
| `pin_overlay.py` | Tracked display-type headline overlays on photos → 1000×1500 pins; writes `alt-texts.md` |
| `affiliate_overlay.py` | Simpler centered headline overlay for product pins, optional scrim |
| `seo_filenames.py` | Keyword-slug filenames + one-sentence alt-text builder |
| `pinterest_api.py` | Pinterest API v5 OAuth helper — tokens from env/file, never hardcoded |

## Operating rules (learned the hard way)

- **Pinterest reads 6 signals per pin**: title, description, destination
  URL, landing-page meta description, OCR of text on the image, and
  visual object recognition. Name image files with keywords *before*
  uploading and write alt text on every pin.
- **Fresh creative beats repins.** 1–3 fresh pins/day for new accounts;
  pins live 6–24 months, so timing matters far less than freshness.
- **Publish seasonal content 45–60 days early.**
- Avoid pinning bursts, identical links/descriptions across many pins in
  a short window, URL shorteners, and unofficial automation (only the
  native scheduler, Tailwind, or the official API v5). Keep one stable
  connection — no VPN country-hopping.
- **PIL quirk:** a lone `,` or `-` drawn with `stroke_width` floats like
  an apostrophe. `pin_overlay.py` draws those characters glued to the
  preceding character; `affiliate_overlay.py` headlines avoid commas.

## Quick start

```bash
pip install -r requirements.txt
PIN_DIR=./pins PIN_FONT=./fonts/display.ttf python3 pin_overlay.py
python3 seo_filenames.py "Striped Ceiling Small Bedroom Ideas"
```

For `pinterest_api.py`, set `PINTEREST_CLIENT_SECRET` and keep tokens in
the token JSON file (see the module docstring) — never commit tokens.

## Author

Nguyen Phuoc Toan — [GitHub](https://github.com/bupznguyen)

MIT licensed.
