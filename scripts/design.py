#!/usr/bin/env python3
"""Shared design system for the METANOID profile artwork.

Everything the profile page shows -- panels, charts, badges, rules, ornaments --
is drawn through `Canvas`, so the whole page shares one palette, one type scale
and one set of rules.

`Canvas` records primitives and can emit either:

* **SVG** for the page, where every glyph is converted to an outlined vector
  path with fontTools.  SVG inside a GitHub README cannot load a webfont, so
  outlining is the only way to guarantee the typography survives: no fallback
  to Arial, no reflowed labels, no clipped badges.
* **PNG** for design QA, rasterised with Pillow from the same recorded scene
  (real TTF text at 3x, downsampled).  No cairo/rsvg dependency needed.

Two faces share the system (see fonts.py): Montserrat (SIL OFL 1.1) for
micro-labels and anything that must stay crisp at 8-10 px, EB Garamond
(SIL OFL 1.1) for the display voice -- the wordmark, the italic tagline and the
stat figures. Both are fetched once into .cache/fonts.
"""

from __future__ import annotations

import json
import math
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FONT_CACHE = ROOT / ".cache" / "fonts"

# ------------------------------------------------------------------ palette --
# One cold monochrome ramp: near-black paper, silver ink, zero hue drift.
PALETTE = {
    "dark": {
        "panel": "#090C11",
        "panel_soft": "#0D1118",
        "well": "#06080C",
        "line": "#1C222C",
        "line_soft": "#151B24",
        "ink": "#EAEDF3",
        "dim": "#98A1B0",
        "faint": "#75808F",
        "ghost": "#555F6D",
        "accent": "#F2F4F7",
    },
    "light": {
        "panel": "#FFFFFF",
        "panel_soft": "#FAFBFC",
        "well": "#F3F5F8",
        "line": "#DDE2EA",
        "line_soft": "#EDF0F4",
        "ink": "#101419",
        "dim": "#525B68",
        "faint": "#69717F",
        "ghost": "#8F97A5",
        "accent": "#0B0E12",
    },
}

# Type scale (px).
TYPE = {
    "eyebrow": 9.0,
    "micro": 8.0,
    "label": 10.0,
    "body": 11.0,
    "lead": 13.0,
    "number": 30.0,
    "figure": 31.0,     # EB Garamond lining figures, optical match to 26 px sans
}

from fonts import cap_height, static, ttfont  # noqa: E402  (scripts/ on path)

FAMILIES = ("sans", "serif", "serif-italic")


def font(weight: int, family: str = "sans",
         figures: str | None = None) -> TTFont:
    return ttfont(family, weight, figures)


def font_file(family: str, weight: int, figures: str | None = None) -> Path:
    return static(family, weight, figures)


def pil_font(size: int, weight: int, family: str = "sans",
             figures: str | None = None) -> ImageFont.FreeTypeFont:
    key = (size, weight, family, figures)
    if key not in _PIL_FONTS:
        _PIL_FONTS[key] = ImageFont.truetype(str(font_file(family, weight,
                                                           figures)), size)
    return _PIL_FONTS[key]


def text_width(s: str, size: float, weight: int = 500,
               tracking: float = 0.0, family: str = "sans",
               figures: str | None = None) -> float:
    f = font(weight, family, figures)
    upm = f["head"].unitsPerEm
    scale = size / upm
    cmap = f.getBestCmap()
    hmtx = f["hmtx"]
    total = sum(hmtx[cmap[ord(c)]][0] * scale for c in s if ord(c) in cmap)
    return total + tracking * max(0, len(s) - 1)


def _num(v: float) -> str:
    # 0.1 px precision: far below one device pixel at README scale, ~25% smaller
    s = f"{v:.1f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore


# ------------------------------------------------------------------- canvas --
@dataclass
class Canvas:
    w: float
    h: float
    label: str = "METANOID"
    ops: list[dict] = field(default_factory=list)

    # -- primitives ---------------------------------------------------------
    def rect(self, x, y, w, h, fill, r=0.0, opacity=1.0, stroke=None, sw=1.0):
        self.ops.append(dict(k="rect", x=x, y=y, w=w, h=h, fill=fill, r=r,
                             opacity=opacity, stroke=stroke, sw=sw))

    def panel(self, x, y, w, h, fill, stroke, r=16.0, sw=1.0):
        self.rect(x, y, w, h, fill, r=r, stroke=stroke, sw=sw)

    def rule(self, x1, y, x2, stroke, opacity=1.0, width=1.0):
        self.ops.append(dict(k="rule", x1=x1, y=y, x2=x2, stroke=stroke,
                             opacity=opacity, width=width))

    def vrule(self, x, y1, y2, stroke, opacity=1.0, width=1.0):
        self.ops.append(dict(k="vrule", x=x, y1=y1, y2=y2, stroke=stroke,
                             opacity=opacity, width=width))

    def star(self, cx, cy, r, fill, opacity=1.0):
        self.ops.append(dict(k="star", cx=cx, cy=cy, r=r, fill=fill,
                             opacity=opacity))

    def dot(self, cx, cy, r, fill, opacity=1.0):
        self.ops.append(dict(k="dot", cx=cx, cy=cy, r=r, fill=fill,
                             opacity=opacity))

    def text(self, s, x, baseline, size, weight=500, tracking=0.0,
             fill="#FFFFFF", anchor="start", opacity=1.0,
             family="sans", figures=None):
        self.ops.append(dict(k="text", s=s, x=x, baseline=baseline, size=size,
                             weight=weight, tracking=tracking, fill=fill,
                             anchor=anchor, opacity=opacity, family=family,
                             figures=figures))
        return text_width(s, size, weight, tracking, family, figures)

    def icon(self, d, x, y, size, fill, stroke=False, opacity=1.0,
             stroke_width=1.7):
        self.ops.append(dict(k="icon", d=d, x=x, y=y, size=size, fill=fill,
                             stroke=stroke, opacity=opacity,
                             stroke_width=stroke_width))

    def paths(self, d, fill, opacity=1.0):
        self.ops.append(dict(k="paths", d=d, fill=fill, opacity=opacity))

    def merge(self, other: "Canvas", dx: float = 0.0, dy: float = 0.0) -> None:
        """Append `other`'s primitives, translated -- used to compose panels."""
        for op in other.ops:
            o = dict(op)
            for key in ("x", "x1", "x2", "cx", "baseline"):
                if key in o:
                    o[key] += dx if key != "baseline" else dy
            for key in ("y", "y1", "y2", "cy"):
                if key in o:
                    o[key] += dy
            self.ops.append(o)

    # -- text as outlines ---------------------------------------------------
    def _text_markup(self, op) -> tuple[str, str]:
        f = font(op["weight"], op.get("family", "sans"), op.get("figures"))
        upm = f["head"].unitsPerEm
        scale = op["size"] / upm
        cmap = f.getBestCmap()
        glyphs = f.getGlyphSet()
        hmtx = f["hmtx"]
        tracking = op["tracking"]
        placed, cursor = [], 0.0
        for ch in op["s"]:
            g = cmap.get(ord(ch))
            if g is None:
                cursor += op["size"] * 0.28 + tracking
                continue
            placed.append((g, cursor))
            cursor += hmtx[g][0] * scale + tracking
        total = cursor - tracking if placed else 0.0
        x = op["x"]
        if op["anchor"] == "middle":
            x -= total / 2.0
        elif op["anchor"] == "end":
            x -= total
        parts = []
        for g, dx in placed:
            pen = SVGPathPen(glyphs, ntos=_num)
            glyphs[g].draw(TransformPen(pen, (
                scale, 0, 0, -scale, x + dx, op["baseline"])))
            d = pen.getCommands()
            if d:
                parts.append(f'<path d="{d}"/>')
        op_attr = f' opacity="{op["opacity"]:g}"' if op["opacity"] != 1 else ""
        return (f'<g fill="{op["fill"]}"{op_attr}>' + "".join(parts) + "</g>",
                str(round(total, 2)))

    def svg(self) -> str:
        body: list[str] = []
        for op in self.ops:
            k = op["k"]
            o = f' opacity="{op["opacity"]:g}"' if op.get("opacity", 1) != 1 else ""
            if k == "rect":
                rr = f' rx="{_num(op["r"])}"' if op["r"] else ""
                st = (f' stroke="{op["stroke"]}" stroke-width="{_num(op["sw"])}"'
                      if op["stroke"] else "")
                body.append(
                    f'<rect x="{_num(op["x"])}" y="{_num(op["y"])}" '
                    f'width="{_num(op["w"])}" height="{_num(op["h"])}"{rr} '
                    f'fill="{op["fill"]}"{st}{o}/>')
            elif k == "rule":
                so = (f' stroke-opacity="{op["opacity"]:g}"'
                      if op["opacity"] != 1 else "")
                body.append(
                    f'<path d="M{_num(op["x1"])} {_num(op["y"])}H{_num(op["x2"])}" '
                    f'stroke="{op["stroke"]}" stroke-width="{_num(op["width"])}"{so}/>')
            elif k == "vrule":
                so = (f' stroke-opacity="{op["opacity"]:g}"'
                      if op["opacity"] != 1 else "")
                body.append(
                    f'<path d="M{_num(op["x"])} {_num(op["y1"])}V{_num(op["y2"])}" '
                    f'stroke="{op["stroke"]}" stroke-width="{_num(op["width"])}"{so}/>')
            elif k == "star":
                c, cy, r = op["cx"], op["cy"], op["r"]
                kk = r * 0.22
                d = (f"M{_num(c)} {_num(cy - r)}"
                     f"Q{_num(c + kk)} {_num(cy - kk)} {_num(c + r)} {_num(cy)}"
                     f"Q{_num(c + kk)} {_num(cy + kk)} {_num(c)} {_num(cy + r)}"
                     f"Q{_num(c - kk)} {_num(cy + kk)} {_num(c - r)} {_num(cy)}"
                     f"Q{_num(c - kk)} {_num(cy - kk)} {_num(c)} {_num(cy - r)}Z")
                body.append(f'<path d="{d}" fill="{op["fill"]}"{o}/>')
            elif k == "dot":
                body.append(f'<circle cx="{_num(op["cx"])}" cy="{_num(op["cy"])}" '
                            f'r="{_num(op["r"])}" fill="{op["fill"]}"{o}/>')
            elif k == "paths":
                body.append(f'<path d="{op["d"]}" fill="{op["fill"]}"{o}/>')
            elif k == "icon":
                sc = op["size"] / 24.0
                tf = f'translate({_num(op["x"])} {_num(op["y"])}) scale({_num(sc)})'
                if op["stroke"]:
                    paint = (f'fill="none" stroke="{op["fill"]}" '
                             f'stroke-width="{_num(op["stroke_width"])}" '
                             f'stroke-linecap="round" stroke-linejoin="round"')
                else:
                    paint = f'fill="{op["fill"]}"'
                body.append(f'<g transform="{tf}"{o}><path d="{op["d"]}" '
                            f'{paint}/></g>')
            elif k == "text":
                body.append(self._text_markup(op)[0])
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{_num(self.w)}" '
                f'height="{_num(self.h)}" viewBox="0 0 {_num(self.w)} {_num(self.h)}" '
                f'role="img" aria-label="{self.label}"><title>{self.label}</title>'
                + "".join(body) + "</svg>")

    # -- raster preview -----------------------------------------------------
    def png(self, path: Path, scale: int = 3, bg: str | None = None) -> None:
        S = scale
        base = bg or "#0B0E14"
        img = Image.new("RGB", (int(self.w * S), int(self.h * S)), _hex(base))
        d = ImageDraw.Draw(img, "RGBA")
        for op in self.ops:
            k = op["k"]
            a = int(255 * op.get("opacity", 1))
            if k == "rect":
                box = [op["x"] * S, op["y"] * S, (op["x"] + op["w"]) * S - 1,
                       (op["y"] + op["h"]) * S - 1]
                fill = _hex(op["fill"]) + (a,)
                if op["stroke"]:
                    d.rounded_rectangle(box, radius=op["r"] * S, fill=fill,
                                        outline=_hex(op["stroke"]) + (a,),
                                        width=max(1, int(op["sw"] * S)))
                else:
                    d.rounded_rectangle(box, radius=op["r"] * S, fill=fill)
            elif k in ("rule", "vrule"):
                if k == "rule":
                    p0 = (op["x1"] * S, op["y"] * S)
                    p1 = (op["x2"] * S, op["y"] * S)
                else:
                    p0 = (op["x"] * S, op["y1"] * S)
                    p1 = (op["x"] * S, op["y2"] * S)
                d.line([p0, p1], fill=_hex(op["stroke"]) + (a,),
                       width=max(1, int(op["width"] * S)))
            elif k == "star":
                r = op["r"]
                for i in range(4):
                    ang = math.pi / 2 * i
                    pass
                # approximate the four-point star with a polygon
                pts = []
                steps = 24
                for i in range(steps + 1):
                    t = i / steps
                    # top -> right arm along quadratic-ish curve
                    ang = -math.pi / 2 + t * 2 * math.pi
                    rr = r * (0.18 + 0.82 * abs(math.cos(2 * ang * 0.5)) ** 0)
                    pts.append((0, 0))
                # simpler: diamond-ish star via two overlapping triangles
                kk = r * 0.22
                poly = [
                    (op["cx"], op["cy"] - r), (op["cx"] + kk, op["cy"] - kk),
                    (op["cx"] + r, op["cy"]), (op["cx"] + kk, op["cy"] + kk),
                    (op["cx"], op["cy"] + r), (op["cx"] - kk, op["cy"] + kk),
                    (op["cx"] - r, op["cy"]), (op["cx"] - kk, op["cy"] - kk),
                ]
                d.polygon([(x * S, y * S) for x, y in poly],
                          fill=_hex(op["fill"]) + (a,))
            elif k == "dot":
                d.ellipse([(op["cx"] - op["r"]) * S, (op["cy"] - op["r"]) * S,
                           (op["cx"] + op["r"]) * S, (op["cy"] + op["r"]) * S],
                          fill=_hex(op["fill"]) + (a,))
            elif k == "text":
                family = op.get("family", "sans")
                figures = op.get("figures")
                f = pil_font(int(round(op["size"] * S)), op["weight"], family,
                             figures)
                total = text_width(op["s"], op["size"], op["weight"],
                                   op["tracking"], family, figures)
                x = op["x"]
                if op["anchor"] == "middle":
                    x -= total / 2
                elif op["anchor"] == "end":
                    x -= total
                for ch in op["s"]:
                    d.text((x * S, op["baseline"] * S), ch, font=f,
                           fill=_hex(op["fill"]) + (a,), anchor="ls")
                    x += text_width(ch, op["size"], op["weight"], 0.0, family,
                                    figures) + op["tracking"]
        img = img.resize((int(self.w), int(self.h)), Image.LANCZOS)
        path.parent.mkdir(parents=True, exist_ok=True)
        img.save(path)


def write(path: Path, doc: str) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(doc + "\n", encoding="utf-8")
    return path.stat().st_size


def github_data() -> dict:
    """Committed snapshot -> reproducible builds without network."""
    return json.loads((ROOT / "assets" / "stats" / "data.json")
                      .read_text(encoding="utf-8"))


if __name__ == "__main__":
    c = Canvas(320, 90, "test")
    c.panel(0, 0, 320, 90, PALETTE["dark"]["panel"], PALETTE["dark"]["line"])
    c.text("METANOID", 20, 60, 40, 600, 2, PALETTE["dark"]["ink"])
    c.png(ROOT / ".cache" / "type-test.png")
    print("ok", len(c.svg()), "bytes")
