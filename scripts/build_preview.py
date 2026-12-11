#!/usr/bin/env python3
"""Compose page previews of the rendered profile, for design QA.

GitHub renders README images at their intrinsic width inside a ~1012 px
column; each asset here is 880 px wide, so the page is drawn at that measure
with GitHub's own field colours behind it. The banner is the shipped GIF's
frame 58 (dark) or the shipped light PNG, and every panel is the shipped SVG,
rasterised by `scripts/svg_raster.py` — the preview cannot drift from the
assets because it is built from them.

Outputs (assets/preview/):
    page-dark.png
    page-light.png
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import svg_raster  # noqa: E402
from render_banner import load_font, font_path  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
OUT = ASSETS / "preview"

PAGE_W = 1012          # GitHub's README column at a 1280 px viewport
MEASURE = 880          # intrinsic width of every panel
GAP = 16          # GitHub collapses adjacent paragraph margins to 16 px

THEMES = {
    "dark": dict(
        page=(13, 17, 23), ink=(230, 237, 243), dim=(145, 152, 161),
        banner=ASSETS / "banner" / "metanoid-space-banner.gif",
        panel=(ASSETS / "stats" / "panels-dark.svg"),
        toolkit=ASSETS / "stats" / "toolkit-dark.svg",
        divider=ASSETS / "ornament" / "divider-dark.svg",
        signature=ASSETS / "ornament" / "signature-dark.svg",
    ),
    "light": dict(
        page=(255, 255, 255), ink=(31, 35, 40), dim=(89, 99, 110),
        banner=ASSETS / "banner" / "metanoid-space-banner-light.png",
        panel=ASSETS / "stats" / "panels-light.svg",
        toolkit=ASSETS / "stats" / "toolkit-light.svg",
        divider=ASSETS / "ornament" / "divider-light.svg",
        signature=ASSETS / "ornament" / "signature-light.svg",
    ),
}

IDENTITY = [
    "Software engineering student  ·  frontend & UI design  ·  Python automation",
    "Windows customisation  ·  Blender  ·  metanoid.com.ng",
]
FOOT = "Banner, charts, badges and type are generated from scripts/ — no card services, no stock badges."


def raster(path: Path, theme: str) -> Image.Image:
    tmp = ROOT / ".cache" / "qa" / f"preview-{path.stem}.png"
    bg = "#0D1117" if theme == "dark" else "#FFFFFF"
    return svg_raster.render(path, tmp, scale=2, bg=bg).convert("RGB")


def banner(theme: str) -> Image.Image:
    p = THEMES[theme]["banner"]
    if p.suffix == ".gif":
        g = Image.open(p)
        g.seek(58)                       # 2.32 s, a meteor in flight
        im = g.convert("RGB")
    else:
        im = Image.open(p).convert("RGB")
    return im.resize((MEASURE, round(MEASURE * im.height / im.width)), Image.LANCZOS)


def build(theme: str) -> Image.Image:
    t = THEMES[theme]
    parts = [banner(theme)]
    body = [raster(t["divider"], theme), raster(t["panel"], theme),
            raster(t["divider"], theme), raster(t["toolkit"], theme),
            raster(t["signature"], theme)]

    pad_top = 30
    id_h = 62
    foot_h = 46
    h = (pad_top + parts[0].height + id_h + sum(p.height + GAP for p in body)
         + foot_h + pad_top)
    page = Image.new("RGB", (PAGE_W, h), t["page"])
    d = ImageDraw.Draw(page)
    x = (PAGE_W - MEASURE) // 2

    y = pad_top
    page.paste(parts[0], (x, y))
    y += parts[0].height + GAP

    ink = load_font(15, 500)
    small = load_font(11, 500)
    for i, line in enumerate(IDENTITY):
        w = d.textlength(line, font=ink)
        d.text(((PAGE_W - w) / 2, y + 6 + i * 25), line, font=ink,
               fill=t["ink"] if i == 0 else t["dim"])
    y += id_h

    for p in body:
        page.paste(p, (x, y))
        y += p.height + GAP

    w = d.textlength(FOOT, font=small)
    d.text(((PAGE_W - w) / 2, y + 4), FOOT, font=small, fill=t["dim"])
    return page


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        im = build(theme)
        im.save(OUT / f"page-{theme}.png", optimize=True)
        print(f"page-{theme}.png  {im.width}x{im.height}  "
              f"{(OUT / f'page-{theme}.png').stat().st_size} bytes")


if __name__ == "__main__":
    main()
