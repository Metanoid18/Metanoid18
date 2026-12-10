#!/usr/bin/env python3
"""Minimal, dependency-free SVG rasteriser used for artwork QA.

Rasterises the *actual* SVG files that ship in the repo, so what I inspect is
what the profile page will show -- not a parallel drawing that merely looks
similar.

Supported subset (everything `design.py` emits, plus Simple Icons paths):
<svg width height>, <title>, <g fill stroke opacity transform>, <path d>,
<rect x y width height rx>, <circle cx cy r>.

Fills use the even-odd rule (correct for glyph outlines and icon counters),
rendered at 3x supersampling with a box filter for anti-aliasing. Geometry is
kept in user units and transformed once per element, so nested `transform`
groups (the badge icons) compose exactly like a browser would.
"""

from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from PIL import Image

NUM = re.compile(r"[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?")
TRANSFORM = re.compile(r"(translate|scale|matrix)\s*\(([^)]*)\)")


# --------------------------------------------------------------- path parse --
class _Scanner:
    """Character scanner for SVG path data (numbers may touch: '0-.5.5')."""

    def __init__(self, d: str):
        self.d, self.i, self.n = d, 0, len(d)

    def skip(self):
        while self.i < self.n and self.d[self.i] in " ,\t\r\n":
            self.i += 1

    def eof(self) -> bool:
        self.skip()
        return self.i >= self.n

    def peek(self) -> str:
        self.skip()
        return self.d[self.i] if self.i < self.n else ""

    def cmd(self) -> str:
        self.skip()
        c = self.d[self.i]
        self.i += 1
        return c

    def num(self) -> float:
        self.skip()
        m = NUM.match(self.d, self.i)
        if not m:
            raise ValueError(f"bad number at {self.i}: {self.d[self.i:self.i + 8]!r}")
        self.i = m.end()
        return float(m.group())

    def flag(self) -> int:
        self.skip()
        c = self.d[self.i]
        self.i += 1
        return 1 if c == "1" else 0


def _quad(p0, p1, p2, steps=8):
    t = np.linspace(0, 1, steps + 1)[1:, None]
    p0, p1, p2 = map(np.asarray, (p0, p1, p2))
    return [tuple(v) for v in
            ((1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t ** 2 * p2)]


def _cubic(p0, p1, p2, p3, steps=10):
    t = np.linspace(0, 1, steps + 1)[1:, None]
    p0, p1, p2, p3 = map(np.asarray, (p0, p1, p2, p3))
    return [tuple(v) for v in ((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1
                               + 3 * (1 - t) * t ** 2 * p2 + t ** 3 * p3)]


def _arc(p0, rx, ry, phi, laf, saf, p1, steps=16):
    (x0, y0), (x1, y1) = p0, p1
    if rx == 0 or ry == 0 or (x0 == x1 and y0 == y1):
        return [p1]
    rx, ry = abs(rx), abs(ry)
    cp, sp = np.cos(np.radians(phi)), np.sin(np.radians(phi))
    dx, dy = (x0 - x1) / 2, (y0 - y1) / 2
    x1p, y1p = cp * dx + sp * dy, -sp * dx + cp * dy
    lam = x1p ** 2 / rx ** 2 + y1p ** 2 / ry ** 2
    if lam > 1:
        rx, ry = rx * np.sqrt(lam), ry * np.sqrt(lam)
    num = rx ** 2 * ry ** 2 - rx ** 2 * y1p ** 2 - ry ** 2 * x1p ** 2
    den = rx ** 2 * y1p ** 2 + ry ** 2 * x1p ** 2
    coef = np.sqrt(max(0.0, num / den)) if den else 0.0
    if laf == saf:
        coef = -coef
    cxp, cyp = coef * rx * y1p / ry, -coef * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (x0 + x1) / 2
    cy = sp * cxp + cp * cyp + (y0 + y1) / 2

    def ang(ux, uy, vx, vy):
        return np.arctan2(ux * vy - uy * vx, ux * vx + uy * vy)

    ux, uy = (x1p - cxp) / rx, (y1p - cyp) / ry
    t1 = ang(1, 0, ux, uy)
    dt = ang(ux, uy, (-x1p - cxp) / rx, (-y1p - cyp) / ry)
    if saf == 0 and dt > 0:
        dt -= 2 * np.pi
    elif saf == 1 and dt < 0:
        dt += 2 * np.pi
    out = []
    for k in range(1, steps + 1):
        t = t1 + dt * k / steps
        out.append((cx + rx * np.cos(t) * cp - ry * np.sin(t) * sp,
                    cy + rx * np.cos(t) * sp + ry * np.sin(t) * cp))
    return out


def flatten_path(d: str) -> list[np.ndarray]:
    """Return a list of polylines (one per subpath), in user units."""
    sc = _Scanner(d)
    subs: list[np.ndarray] = []
    cur: list[tuple[float, float]] = []
    x = y = 0.0
    start = (0.0, 0.0)
    cmd = None
    last_ctrl = None
    while not sc.eof():
        t = sc.peek()
        if t.isalpha():
            cmd = sc.cmd()
            if cmd in "Zz":
                if cur:
                    cur.append(start)
                    subs.append(np.array(cur, float))
                    cur = []
                x, y = start
                continue
        c, rel = cmd.upper(), cmd.islower()
        if c == "M":
            px, py = sc.num(), sc.num()
            if rel:
                px, py = px + x, py + y
            if cur:
                subs.append(np.array(cur, float))
            x, y = px, py
            start = (x, y)
            cur = [(x, y)]
            cmd = "l" if rel else "L"
        elif c == "L":
            px, py = sc.num(), sc.num()
            x, y = (px + x, py + y) if rel else (px, py)
            cur.append((x, y))
        elif c == "H":
            px = sc.num()
            x = px + x if rel else px
            cur.append((x, y))
        elif c == "V":
            py = sc.num()
            y = py + y if rel else py
            cur.append((x, y))
        elif c == "C":
            p = [(sc.num(), sc.num()) for _ in range(3)]
            if rel:
                p = [(px + x, py + y) for px, py in p]
            last_ctrl = p[1]
            cur.extend(_cubic((x, y), *p))
            x, y = p[2]
        elif c == "S":
            p = [(sc.num(), sc.num()), (sc.num(), sc.num())]
            if rel:
                p = [(px + x, py + y) for px, py in p]
            ctrl = ((2 * x - last_ctrl[0], 2 * y - last_ctrl[1])
                    if last_ctrl else (x, y))
            last_ctrl = p[0]
            cur.extend(_cubic((x, y), ctrl, p[0], p[1]))
            x, y = p[1]
        elif c == "Q":
            p = [(sc.num(), sc.num()), (sc.num(), sc.num())]
            if rel:
                p = [(px + x, py + y) for px, py in p]
            cur.extend(_quad((x, y), p[0], p[1]))
            x, y = p[1]
        elif c == "T":
            end = (sc.num(), sc.num())
            end = (end[0] + x, end[1] + y) if rel else end
            cur.append(end)
            x, y = end
        elif c == "A":
            rx, ry, rot = sc.num(), sc.num(), sc.num()
            laf, saf = sc.flag(), sc.flag()
            end = (sc.num(), sc.num())
            end = (end[0] + x, end[1] + y) if rel else end
            cur.extend(_arc((x, y), rx, ry, rot, laf, saf, end))
            x, y = end
        else:
            raise ValueError(f"unsupported path command {cmd!r}")
    if cur:
        subs.append(np.array(cur, float))
    return subs


# -------------------------------------------------------------------- geom --
def _rounded_rect(x, y, w, h, r):
    if r <= 0:
        return [np.array([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], float)]
    r = min(r, w / 2, h / 2)
    pts = []
    for cx, cy, a0 in ((x + w - r, y + r, -np.pi / 2), (x + w - r, y + h - r, 0),
                       (x + r, y + h - r, np.pi / 2), (x + r, y + r, np.pi)):
        ang = np.linspace(a0, a0 + np.pi / 2, 10)
        pts.extend(zip(cx + r * np.cos(ang), cy + r * np.sin(ang)))
    return [np.array(pts, float)]


def _circle(cx, cy, r, n=48):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return [np.stack([cx + r * np.cos(a), cy + r * np.sin(a)], axis=1)]


def _stroke_poly(poly: np.ndarray, w: float) -> list[np.ndarray]:
    """Open polyline -> filled ribbon quads (no joins, fine at this scale)."""
    if len(poly) < 2:
        return []
    a, b = poly[:-1], poly[1:]
    d = b - a
    L = np.hypot(d[:, 0], d[:, 1])
    L[L == 0] = 1e-6
    nrm = np.stack([-d[:, 1] / L, d[:, 0] / L], axis=1) * (w / 2)
    return [np.array([a[i] + nrm[i], b[i] + nrm[i],
                      b[i] - nrm[i], a[i] - nrm[i]]) for i in range(len(a))]


def _fill(canvas: np.ndarray, polys: list[np.ndarray], colour: np.ndarray,
          alpha: float, origin=(0, 0)) -> None:
    """Even-odd scanline fill of `polys` (device units) into canvas."""
    H, W = canvas.shape[:2]
    polys = [p for p in polys if len(p) > 2]
    if not polys or alpha <= 0:
        return
    xs, ys = [], []
    for p in polys:
        a, b = p, np.roll(p, -1, axis=0)
        xs.append(np.stack([a[:, 0], b[:, 0]], 1))
        ys.append(np.stack([a[:, 1], b[:, 1]], 1))
    seg = np.concatenate(xs, 0)
    segy = np.concatenate(ys, 0)
    x0 = max(0, int(np.floor(seg.min())))
    x1 = min(W, int(np.ceil(seg.max())) + 1)
    y0 = max(0, int(np.floor(segy.min())))
    y1 = min(H, int(np.ceil(segy.max())) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    bw, bh = x1 - x0, y1 - y0

    rows = np.arange(y0, y1)[:, None] + 0.5
    xa, xb = seg[:, 0], seg[:, 1]
    ya, yb = segy[:, 0], segy[:, 1]
    ymin, ymax = np.minimum(ya, yb), np.maximum(ya, yb)
    hit = (rows >= ymin) & (rows < ymax)
    ri, si = np.nonzero(hit)
    if ri.size == 0:
        return
    t = (rows[ri, 0] - ya[si]) / (yb[si] - ya[si])
    xint = xa[si] + t * (xb[si] - xa[si])
    order = np.lexsort((xint, ri))
    ri, xint = ri[order], (xint[order] - x0)
    bounds = np.flatnonzero(np.diff(ri)) + 1
    starts = np.concatenate(([0], bounds))
    ends = np.concatenate((bounds, [ri.size]))
    ev_row, ev_x, ev_d = [], [], []
    for s, e in zip(starts, ends):
        row = xint[s:e]
        if row.size < 2:
            continue
        pairs = row[:(row.size // 2) * 2]
        a = np.clip(np.ceil(pairs[0::2]).astype(int), 0, bw)
        b = np.clip(np.ceil(pairs[1::2]).astype(int), 0, bw)
        ev_row.append(np.full(a.size * 2, ri[s]))
        ev_x.append(np.concatenate([a, b]))
        ev_d.append(np.concatenate([np.ones(a.size), -np.ones(b.size)]))
    if not ev_row:
        return
    flat = np.zeros(bh * (bw + 1))
    np.add.at(flat, np.concatenate(ev_row) * (bw + 1) + np.concatenate(ev_x),
              np.concatenate(ev_d))
    mask = np.cumsum(flat.reshape(bh, bw + 1), axis=1)[:, :bw]
    a = (np.abs(mask) > 0.5).astype(float) * alpha
    region = canvas[origin[1] + y0:origin[1] + y1, origin[0] + x0:origin[0] + x1]
    region[:] = region * (1 - a[..., None]) + colour * a[..., None]


def parse_transform(s: str) -> np.ndarray:
    m = np.eye(3)
    for kind, args in TRANSFORM.findall(s or ""):
        v = [float(x) for x in re.split(r"[,\s]+", args.strip()) if x]
        if kind == "translate":
            t = np.array([[1, 0, v[0]], [0, 1, v[1] if len(v) > 1 else 0], [0, 0, 1]])
        elif kind == "scale":
            sx = v[0]
            sy = v[1] if len(v) > 1 else sx
            t = np.array([[sx, 0, 0], [0, sy, 0], [0, 0, 1]])
        else:
            t = np.array([[v[0], v[2], v[4]], [v[1], v[3], v[5]], [0, 0, 1]])
        m = m @ t
    return m


def _apply(polys, m):
    out = []
    for p in polys:
        q = np.c_[p, np.ones(len(p))] @ m.T
        out.append(q[:, :2])
    return out


def _color(c: str) -> np.ndarray:
    c = (c or "#000").strip()
    if c.startswith("#"):
        c = c[1:]
        if len(c) == 3:
            c = "".join(ch * 2 for ch in c)
        return np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)], float)
    m = re.match(r"rgba?\(([^)]+)\)", c)
    if m:
        return np.array([float(v) for v in re.split(r"[,\s]+", m.group(1).strip())][:3])
    return np.zeros(3)


# ------------------------------------------------------------------ render --
def render(svg_path: Path, out_png: Path, scale: int = 3,
           bg: str = "#0D1117") -> Image.Image:
    root = ET.fromstring(svg_path.read_text(encoding="utf-8"))
    W = int(round(float(root.get("width", 800)))) * scale
    H = int(round(float(root.get("height", 200)))) * scale
    img = np.zeros((H, W, 3)) + _color(bg)
    S = np.diag([scale, scale, 1.0])

    def walk(node, style, mat):
        mat = mat @ parse_transform(node.get("transform", ""))
        st = dict(style)
        for k in ("fill", "stroke", "opacity", "stroke-opacity",
                  "stroke-width", "fill-opacity"):
            if node.get(k) is not None:
                st[k] = node.get(k)
        op = float(st.get("opacity", 1))
        fill = st.get("fill", "none")
        stroke = st.get("stroke", "none")
        sw = float(st.get("stroke-width", 1))
        tag = node.tag.split("}")[-1]
        M = S @ mat

        fill_polys: list[np.ndarray] = []
        stroke_polys: list[np.ndarray] = []
        if tag == "rect":
            x, y = float(node.get("x", 0)), float(node.get("y", 0))
            w, h = float(node.get("width")), float(node.get("height"))
            r = float(node.get("rx", node.get("ry", 0)) or 0)
            fill_polys = _rounded_rect(x, y, w, h, r)
            stroke_polys = [_apply(_rounded_rect(x, y, w, h, r), M)[0]]
            stroke_polys = _stroke_poly(stroke_polys[0], sw * scale)
        elif tag == "circle":
            cx, cy = float(node.get("cx", 0)), float(node.get("cy", 0))
            r = float(node.get("r", 0))
            fill_polys = _circle(cx, cy, r)
            ring = _circle(cx, cy, r, 64)[0]
            stroke_polys = _stroke_poly(_apply([ring], M)[0], sw * scale)
        elif tag == "path":
            subs = flatten_path(node.get("d", ""))
            if fill not in (None, "none"):
                fill_polys = subs
            if stroke not in (None, "none"):
                for p in subs:
                    stroke_polys.extend(
                        _stroke_poly(_apply([p], M)[0], sw * scale))
        if fill_polys and fill not in (None, "none"):
            _fill(img, _apply(fill_polys, M), _color(fill),
                  op * float(st.get("fill-opacity", 1)))
        if stroke_polys and stroke not in (None, "none"):
            for p in stroke_polys:
                _fill(img, [p], _color(stroke),
                      op * float(st.get("stroke-opacity", 1)))
        for child in node:
            walk(child, st, mat)

    for child in root:
        walk(child, {}, np.eye(3))
    out = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    out = out.resize((W // scale, H // scale), Image.LANCZOS)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_png)
    return out


if __name__ == "__main__":
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".png")
    theme = sys.argv[3] if len(sys.argv) > 3 else (
        "dark" if "dark" in src.name else "light")
    render(src, dst, bg="#0D1117" if theme == "dark" else "#FFFFFF")
    print("wrote", dst)
