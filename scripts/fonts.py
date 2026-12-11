#!/usr/bin/env python3
"""Font library shared by the SVG and raster pipelines.

Two voices, one system:

* **Montserrat** (SIL OFL 1.1) -- the functional voice. Micro-labels, eyebrows,
  badges, chart text: anything that has to stay crisp at 8-10 px.
* **EB Garamond** (SIL OFL 1.1) -- the editorial voice. The wordmark, the italic
  tagline, the stat figures. A Garamond revival is drawn for text and display,
  not for 8 px hairlines, so it is never used for micro type.

Both are variable fonts (`wght` axis). `static()` bakes a weight into a cached
instance so Pillow (which cannot apply variations reliably once a file is
reopened by FreeType) and fontTools both get an ordinary static TTF.

`figures="lf"` rewrites the cmap so the lining figures replace the default
oldstyle ones. This matters: EB Garamond ships *oldstyle* figures in the cmap,
and oldstyle digits in a statistics grid bob above and below the baseline --
charming in running text, wrong in a data panel. The rewrite happens once, in
the cached instance, so the SVG (which resolves glyphs through the cmap) and
the PNG (which resolves glyphs through FreeType) agree exactly.
"""

from __future__ import annotations

import urllib.request
from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache" / "fonts"

TTF_MAGIC = (b"\x00\x01\x00\x00", b"true", b"OTTO")

# family -> (google/fonts path, cache filename, licence)
SOURCE = {
    "sans": ("ofl/montserrat/Montserrat%5Bwght%5D.ttf", "Montserrat.ttf"),
    "serif": ("ofl/ebgaramond/EBGaramond%5Bwght%5D.ttf", "EBGaramond.ttf"),
    "serif-italic": ("ofl/ebgaramond/EBGaramond-Italic%5Bwght%5D.ttf",
                     "EBGaramond-Italic.ttf"),
}
API = "https://api.github.com/repos/google/fonts/contents/"

DEJAVU = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")

_STATIC: dict[tuple, Path] = {}
_FONTS: dict[tuple, TTFont] = {}


def _is_font(p: Path) -> bool:
    try:
        with p.open("rb") as fh:
            head = fh.read(4)
        return p.stat().st_size > 50_000 and head in TTF_MAGIC
    except OSError:
        return False


def variable(family: str) -> Path:
    """Download-and-cache one variable source. Falls back to DejaVu Sans.

    The API serves raw bytes only when asked; without the Accept header it
    answers with JSON metadata, which was once cached as if it were a font and
    then broke every later build. Downloads are validated, and a poisoned cache
    is discarded rather than trusted.
    """
    remote, name = SOURCE[family]
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / name
    if p.exists() and not _is_font(p):
        print(f"  cached {name} was not a font - discarding", flush=True)
        p.unlink()
    if not p.exists():
        try:
            print(f"· downloading {name} (OFL) ...", flush=True)
            req = urllib.request.Request(
                API + remote, headers={"Accept": "application/vnd.github.raw"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            if not _is_font_bytes(data):
                raise ValueError(f"not a font ({len(data)} bytes)")
            p.write_bytes(data)
        except Exception as exc:  # graceful fallback
            print(f"  {name} download failed: {exc} -> DejaVu Sans", flush=True)
            return DEJAVU
    return p


def _is_font_bytes(data: bytes) -> bool:
    return len(data) > 50_000 and data[:4] in TTF_MAGIC


def _remap(f: TTFont, suffix: str, chars: str) -> None:
    """Point `chars` at their `suffix` variants inside the cmap."""
    order = set(f.getGlyphOrder())
    targets: dict[int, str] = {}
    for t in f["cmap"].tables:
        if not t.isUnicode():
            continue
        for ch in chars:
            g = t.cmap.get(ord(ch))
            if g and g + suffix in order:
                targets[ord(ch)] = g + suffix
    if not targets:
        return
    for t in f["cmap"].tables:
        if not t.isUnicode():
            continue
        for cp, g in targets.items():
            if cp in t.cmap:
                t.cmap[cp] = g


FIGURES = {"lf": ".lf", "osf": ".osf", "tnum": ".tosf"}


def static(family: str, weight: int, figures: str | None = None) -> Path:
    """Cached static instance at `weight`, optionally with remapped figures."""
    key = (family, weight, figures)
    if key in _STATIC:
        return _STATIC[key]
    src = variable(family)
    if src == DEJAVU:
        _STATIC[key] = src
        return src
    out = CACHE / f"{src.stem}-{weight}{'-' + figures if figures else ''}.ttf"
    if not out.exists():
        f = instantiateVariableFont(TTFont(src), {"wght": weight})
        if figures:
            _remap(f, FIGURES[figures], "0123456789")
        f.save(out)
    _STATIC[key] = out
    return out


def ttfont(family: str, weight: int, figures: str | None = None) -> TTFont:
    key = (family, weight, figures)
    if key not in _FONTS:
        _FONTS[key] = TTFont(static(family, weight, figures))
    return _FONTS[key]


def cap_height(family: str, weight: int) -> float:
    """Cap height as a fraction of the em -- used to match optical sizes."""
    f = ttfont(family, weight)
    return f["OS/2"].sCapHeight / f["head"].unitsPerEm


if __name__ == "__main__":
    for fam in SOURCE:
        for w in (400, 500, 600):
            p = static(fam, w, "lf" if fam != "sans" else None)
            print(f"{fam:13s} {w}  {p.name:34s} {p.stat().st_size:>8} B  "
                  f"cap {cap_height(fam, w):.3f}")
