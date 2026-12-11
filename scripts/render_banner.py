#!/usr/bin/env python3
"""Procedural, seamlessly looping METANOID night-sky banner.

Renders 1200x300 frames at 2x supersampling in a single scalar "level"
buffer (0..1), then quantises every frame through one fixed 256-colour
palette so the GIF has zero palette drift between frames.

All motion is periodic over CYCLE seconds and every star's twinkle
frequency is an integer number of cycles per loop, so frame N would be
identical to frame 0 and the loop is mathematically seamless.

Dependencies: numpy, Pillow.  Montserrat (OFL) is used for typography.
"""

from __future__ import annotations

import argparse
import math
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "banner"
CACHE = ROOT / ".cache" / "banner"
FONT_CACHE = ROOT / ".cache" / "fonts"

W, H = 1200, 300
SS = 2                      # supersampling factor
W2, H2 = W * SS, H * SS
CYCLE = 12.0                # seconds per loop
NFRAMES = 300               # 25 fps (GIF delays are quantised to 10 ms)
DELAY_CS = 4                # centiseconds per frame -> 40 ms
SEED = 20261210

# ---------------------------------------------------------------- palette --
# One monotone cool-grey ramp; every pixel is expressed as a level on it.
PALETTE_STOPS = [
    (0.00, (3, 4, 7)),        # #030407 near black
    (0.04, (5, 6, 10)),
    (0.10, (9, 11, 16)),      # #090B10 deep charcoal
    (0.22, (20, 23, 30)),
    (0.40, (43, 47, 56)),
    (0.60, (80, 86, 96)),
    (0.78, (133, 140, 151)),
    (0.90, (196, 202, 211)),
    (1.00, (242, 244, 247)),  # #F2F4F7 soft white
]
N_LEVELS = 256


# Light-mode counterpart: the same scene printed on paper. Ink darkens as the
# level rises, so stars read as graphite specks and the dust band reads as a
# soft pencil wash -- a star chart rather than a night sky.
PALETTE_STOPS_LIGHT = [
    (0.00, (251, 252, 253)),  # #FBFCFD paper
    (0.03, (245, 246, 249)),
    (0.08, (234, 236, 241)),
    (0.15, (230, 233, 239)),
    (0.30, (213, 218, 226)),
    (0.50, (168, 176, 188)),
    (0.70, (108, 118, 133)),
    (0.85, (56, 65, 78)),
    (1.00, (10, 13, 18)),     # #0A0D12 ink
]


def colour_lut(stops=None) -> np.ndarray:
    stops = stops or PALETTE_STOPS
    ts = np.array([s[0] for s in stops])
    lut = np.zeros((N_LEVELS, 3), float)
    for c in range(3):
        vs = np.array([s[1][c] for s in stops], float)
        lut[:, c] = np.interp(np.linspace(0.0, 1.0, N_LEVELS), ts, vs)
    return np.clip(np.round(lut), 0, 255).astype(np.uint8)


def compact_palette(lut: np.ndarray, tol: int = 1):
    """Merge neighbouring ramp entries that differ by <= tol per channel.

    The 256-step ramp is fine-grained by design, but many adjacent entries are
    within one 8-bit step of each other -- indistinguishable, and pure entropy
    for GIF's LZW. Collapsing them keeps every pixel inside `tol`/255 of its
    original colour and roughly halves the file.

    Returns `(index_map, palette)`: `index_map` is a 256-entry table that
    rewrites a ramp index into the compact palette, `palette` is the compact
    N x 3 colour table.
    """
    lut = lut.astype(np.int16)
    index_map = np.zeros(lut.shape[0], np.uint8)
    palette = [lut[0]]
    for i in range(1, lut.shape[0]):
        if np.abs(lut[i] - palette[-1]).max() <= tol:
            index_map[i] = len(palette) - 1
        else:
            palette.append(lut[i])
            index_map[i] = len(palette) - 1
    return index_map, np.array(palette, dtype=np.uint8)


# ------------------------------------------------------------------ utils --
def band_centre(x):
    """Centre line of the milky-way band, in 1x pixel coordinates."""
    return 214.0 - 0.135 * x + 8.0 * np.sin(x / 300.0)


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def spectral_noise(rng, shape, slope=1.5, aniso_x=0.32, aniso_y=1.0):
    """Fractal 1/f noise, stretched along the x axis, normalised to ~N(0,1)."""
    h, w = shape
    white = rng.standard_normal(shape)
    spec = np.fft.rfft2(white)
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    f = np.sqrt((fx * aniso_x) ** 2 + (fy * aniso_y) ** 2)
    f[0, 0] = 1.0
    amp = 1.0 / np.maximum(f, 1e-7) ** slope
    amp[0, 0] = 0.0
    field = np.fft.irfft2(spec * amp, s=shape)
    field -= field.mean()
    field /= field.std() + 1e-9
    return field.astype(np.float32)


def gaussian_patch(sigma, spike=None, spike_len=0.0, spike_amp=0.0):
    """Small normalised-ish gaussian kernel, optionally with 4-point spikes."""
    r = max(2, int(math.ceil(3.4 * sigma)))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
    k = np.exp(-(xx * xx + yy * yy) / (2.0 * sigma * sigma))
    if spike is not None:
        L = spike_len
        aniso = 0.5
        k = k + spike_amp * (
            aniso * np.exp(-np.abs(xx) / L) * np.exp(-(yy * yy) / (2 * 0.7 ** 2))
            + aniso * np.exp(-np.abs(yy) / L) * np.exp(-(xx * xx) / (2 * 0.7 ** 2))
        )
    return k.astype(np.float32)


# -------------------------------------------------------------------- text --
FONT_URL = ("https://api.github.com/repos/google/fonts/contents/ofl/"
            "montserrat/Montserrat%5Bwght%5D.ttf")


DEJAVU = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
TTF_MAGIC = (b"\x00\x01\x00\x00", b"true", b"OTTO")


def _is_font(p: Path) -> bool:
    try:
        with p.open("rb") as fh:
            head = fh.read(4)
        return p.stat().st_size > 50_000 and head in TTF_MAGIC
    except OSError:
        return False


def font_path() -> Path:
    """Montserrat (SIL OFL 1.1), cached in .cache/fonts.

    The API endpoint serves raw bytes only when asked; without the Accept
    header it answers with JSON metadata, which used to be cached as if it
    were a font and then broke every later build. The download is now
    validated, and a bad cache is discarded rather than trusted.
    """
    FONT_CACHE.mkdir(parents=True, exist_ok=True)
    p = FONT_CACHE / "Montserrat.ttf"
    if p.exists() and not _is_font(p):
        print("  cached font was not a font - discarding", flush=True)
        p.unlink()
    if not p.exists():
        try:
            print("· downloading Montserrat (OFL) ...", flush=True)
            req = urllib.request.Request(
                FONT_URL, headers={"Accept": "application/vnd.github.raw"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            if len(data) < 50_000 or data[:4] not in TTF_MAGIC:
                raise ValueError(f"not a font ({len(data)} bytes)")
            p.write_bytes(data)
        except Exception as exc:  # graceful fallback
            print("  font download failed:", exc, "-> DejaVu Sans", flush=True)
            return DEJAVU
    return p


def load_font(size: int, weight: int) -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(font_path()), size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def tracked_width(font, text, tracking):
    return sum(font.getlength(ch) for ch in text) + tracking * (len(text) - 1)


def draw_tracked(draw, x, baseline, text, font, tracking, fill=255):
    for ch in text:
        draw.text((x, baseline), ch, font=font, fill=fill, anchor="ls")
        x += font.getlength(ch) + tracking


def text_layer() -> np.ndarray:
    """Antialiased typographic layer rendered at SS resolution (0..1)."""
    wm_canvas = Image.new("L", (W2, H2), 0)
    deco = Image.new("L", (W2, H2), 0)
    dw = ImageDraw.Draw(wm_canvas)
    dd = ImageDraw.Draw(deco)

    # eyebrow -------------------------------------------------------------
    eb_size = int(round(12.5 * SS))
    eb_font = load_font(eb_size, 600)
    eb_track = 0.32 * eb_size
    eb = "METANOID18   /   PERSONAL PROFILE"
    eb_w = tracked_width(eb_font, eb, eb_track)
    draw_tracked(dd, (W2 - eb_w) / 2, 50 * SS, eb, eb_font, eb_track, fill=170)

    # full-width hairline --------------------------------------------------
    hy = round(72 * SS)
    dd.rectangle([76 * SS, hy, 1124 * SS, hy + SS - 1], fill=70)

    # wordmark -------------------------------------------------------------
    wm_size = 96 * SS
    wm_track = 0.052 * wm_size
    wm_font = load_font(wm_size, 500)
    wm = "METANOID"
    wm_w = tracked_width(wm_font, wm, wm_track)
    wm_x = (W2 - wm_w) / 2
    draw_tracked(dw, wm_x, 186 * SS, wm, wm_font, wm_track)

    # small accent rule under the wordmark ---------------------------------
    ay = round(210 * SS)
    line_w = round(23 * SS)
    dd.rectangle([W2 // 2 - line_w, ay, W2 // 2 + line_w, ay + SS - 1], fill=148)

    # tagline --------------------------------------------------------------
    tag_size = 15 * SS
    tag_track = 0.20 * tag_size
    tag_font = load_font(int(round(tag_size)), 500)
    tag = "SOFTWARE   ·   INTERFACES   ·   SYSTEMS"
    tag_w = tracked_width(tag_font, tag, tag_track)
    draw_tracked(dd, (W2 - tag_w) / 2, 236 * SS, tag, tag_font, tag_track, fill=190)

    wm_mask = np.asarray(wm_canvas, dtype=np.float32) / 255.0
    deco_mask = np.asarray(deco, dtype=np.float32) / 255.0

    glow = wm_canvas.filter(ImageFilter.GaussianBlur(7.0 * SS))
    glow = np.asarray(glow, dtype=np.float32) / 255.0
    layer = np.maximum(wm_mask, deco_mask) + glow * 0.055
    return np.clip(layer, 0.0, 1.0).astype(np.float32)


# ------------------------------------------------------------------ stars --
@dataclass
class Star:
    x: float
    y: float
    base: float
    sigma: float
    freq: int
    phase: float
    depth: float
    phase2: float
    depth2: float
    kernel: np.ndarray
    x0: int
    y0: int


def make_stars(rng) -> list[Star]:
    stars: list[Star] = []

    def add(x, y, base, sigma, hero=False):
        if x < -4 or x > W + 4 or y < -4 or y > H + 4:
            return
        pos2x = (x + 0.5) * SS - 0.5
        pos2y = (y + 0.5) * SS - 0.5
        sig = sigma * SS
        if hero:
            core = gaussian_patch(sig, spike=True,
                                  spike_len=10.0 * SS, spike_amp=0.045)
            wings = gaussian_patch(sig * 5.5)
            pad = (wings.shape[0] - core.shape[0]) // 2
            k = wings * 0.040
            k[pad:pad + core.shape[0], pad:pad + core.shape[1]] += core
        elif base > 0.50:
            core = gaussian_patch(sig)
            wings = gaussian_patch(sig * 4.2)
            pad = (wings.shape[0] - core.shape[0]) // 2
            k = wings * 0.030
            k[pad:pad + core.shape[0], pad:pad + core.shape[1]] += core
        else:
            k = gaussian_patch(sig)
        r = k.shape[0] // 2
        x0 = int(round(pos2x)) - r
        y0 = int(round(pos2y)) - r
        x0 = min(max(x0, 0), W2 - k.shape[1])
        y0 = min(max(y0, 0), H2 - k.shape[0])
        # fade twinkle strongly for the brightest stars (they look saturated)
        depth = (0.035 + 0.40 * rng.random() ** 2.0) * (1.0 - 0.45 * base)
        if depth < 0.045:
            depth = 0.0          # a fifth of the field stays rock-steady
        stars.append(Star(
            x=x, y=y, base=base, sigma=sigma,
            freq=int(rng.choice([1, 2, 3, 4], p=[0.42, 0.30, 0.18, 0.10])),
            phase=float(rng.random() * 2 * np.pi),
            depth=float(depth),
            phase2=float(rng.random() * 2 * np.pi),
            depth2=float(depth * 0.30 * rng.random()) if depth else 0.0,
            kernel=k, x0=x0, y0=y0,
        ))

    def band_pos():
        x = rng.uniform(-40, W + 40)
        spread = 78.0 if rng.random() < 0.65 else 190.0
        y = float(band_centre(x) + rng.normal(0, spread))
        return x, y

    # very distant, faint dust-stars (band-clustered)
    for _ in range(2450):
        x, y = band_pos() if rng.random() < 0.80 else (rng.uniform(0, W), rng.uniform(0, H))
        add(x, y, float(rng.uniform(0.045, 0.23)), float(rng.uniform(0.26, 0.52)))

    # mid-field stars
    for _ in range(760):
        x, y = band_pos() if rng.random() < 0.66 else (rng.uniform(0, W), rng.uniform(0, H))
        add(x, y, float(rng.uniform(0.18, 0.50)), float(rng.uniform(0.45, 0.76)))

    # brighter stars
    for _ in range(165):
        x, y = band_pos() if rng.random() < 0.48 else (rng.uniform(0, W), rng.uniform(0, H))
        add(x, y, float(rng.uniform(0.44, 0.82)), float(rng.uniform(0.62, 0.98)))

    # a few heroes with delicate diffraction spikes
    for _ in range(12):
        x, y = band_pos() if rng.random() < 0.55 else (rng.uniform(80, W - 80), rng.uniform(35, H - 55))
        add(x, y, float(rng.uniform(0.82, 1.0)), float(rng.uniform(0.85, 1.22)), hero=True)

    return stars


def twinkle_curves(stars: list[Star], nframes: int = NFRAMES) -> np.ndarray:
    """(nframes, nstars) periodic brightness multipliers."""
    n = np.arange(nframes, dtype=np.float64)[:, None]
    out = np.empty((nframes, len(stars)), dtype=np.float32)
    for i, s in enumerate(stars):
        w = 2 * np.pi * s.freq * n[:, 0] / nframes
        primary = 0.5 + 0.5 * np.cos(w + s.phase)
        secondary = 0.5 + 0.5 * np.cos(2 * w + s.phase2)
        out[:, i] = (1 - s.depth + s.depth * primary) * (1 - s.depth2 + s.depth2 * secondary)
    return out


# ---------------------------------------------------------------- meteors --
@dataclass
class Meteor:
    t0: float
    dur: float
    p0: tuple[float, float]
    p1: tuple[float, float]
    peak: float
    trail_len: float
    decay: float
    sigma: float
    glow: float


METEORS = [
    Meteor(t0=1.60, dur=1.30, p0=(42.0, 64.0), p1=(292.0, 206.0),
           peak=0.96, trail_len=210.0, decay=44.0, sigma=1.05, glow=0.095),
    Meteor(t0=5.60, dur=1.15, p0=(1142.0, 44.0), p1=(866.0, 128.0),
           peak=0.62, trail_len=185.0, decay=42.0, sigma=0.94, glow=0.050),
    Meteor(t0=8.70, dur=1.55, p0=(332.0, 18.0), p1=(902.0, 54.0),
           peak=0.90, trail_len=300.0, decay=52.0, sigma=0.98, glow=0.082),
]


def draw_meteor(level: np.ndarray, m: Meteor, t: float):
    u = (t - m.t0) / m.dur
    if u <= 0.0 or u >= 1.0:
        return
    s = 0.5 - 0.5 * math.cos(math.pi * u)          # ease in / ease out
    env = math.sin(math.pi * u) ** 1.45            # zero at both ends
    p0 = np.array(m.p0, float)
    p1 = np.array(m.p1, float)
    delta = p1 - p0
    length = float(np.hypot(*delta))
    dirv = delta / length
    head = p0 + delta * s
    travelled = s * length

    # --- analytic trail: a tapered capsule with an exponential falloff ----
    if travelled > 2.0:
        vis = min(m.trail_len, travelled)
        ndir = np.array([-dirv[1], dirv[0]])
        margin = 26.0
        x0 = int(max(0, math.floor((min(p0[0], head[0]) - margin) * SS)))
        x1 = int(min(W2, math.ceil((max(p0[0], head[0]) + margin) * SS)))
        y0 = int(max(0, math.floor((min(p0[1], head[1]) - margin) * SS)))
        y1 = int(min(H2, math.ceil((max(p0[1], head[1]) + margin) * SS)))
        if x1 > x0 and y1 > y0:
            gx = (np.arange(x0, x1, dtype=np.float32) + 0.5) / SS
            gy = (np.arange(y0, y1, dtype=np.float32) + 0.5) / SS
            rx = gx[None, :] - head[0]
            ry = gy[:, None] - head[1]
            behind = -(rx * dirv[0] + ry * dirv[1])     # px behind the head
            perp = rx * ndir[0] + ry * ndir[1]
            vis_mask = (behind >= 0.0) & (behind <= vis)
            frac = np.clip(behind / m.trail_len, 0.0, 1.0)
            sigma = m.sigma * (0.80 - 0.46 * frac ** 0.75)
            profile = np.exp(-behind / m.decay) * (1.0 - frac) ** 0.9
            # feather the far end of a still-growing trail so it never
            # ends on a hard edge
            edge = smoothstep((vis - behind) / 26.0)
            amp = m.peak * env * 0.82 * profile * edge * vis_mask
            core = amp * np.exp(-(perp ** 2) / (2.0 * sigma ** 2))
            halo_sig = sigma * 5.5 + 0.8
            halo = amp * 0.16 * np.exp(-(perp ** 2) / (2.0 * halo_sig ** 2))
            level[y0:y1, x0:x1] += (core + halo).astype(np.float32)

    # --- head: saturated pinpoint, tight flare, wide cinematic bloom -----
    hx, hy = float(head[0]), float(head[1])
    e = m.peak * env
    splat(level, hx, hy, e * 1.25, m.sigma * 0.30)
    splat(level, hx, hy, e * 0.55, m.sigma * 0.95)
    splat(level, hx, hy, e * m.glow * 1.1, m.sigma * 5.5)
    splat(level, hx, hy, e * m.glow * 0.45, m.sigma * 15.0)


_SPRITES: dict[tuple[float, float], tuple[np.ndarray, int, int, int, int]] = {}


def splat(level: np.ndarray, x: float, y: float, amp: float, sigma: float):
    """Add an isotropic gaussian sprite at 1x coordinates."""
    key = (round(sigma * SS, 2), 3.0)
    spr = _SPRITES.get(key)
    if spr is None:
        k = gaussian_patch(sigma * SS)
        r = k.shape[0] // 2
        _SPRITES[key] = (k, r, k.shape[1], k.shape[0], 0)
        spr = _SPRITES[key]
    k, r, kw, kh, _ = spr
    cx = int(round((x + 0.5) * SS - 0.5)) - r
    cy = int(round((y + 0.5) * SS - 0.5)) - r
    x0, y0 = cx, cy
    x1, y1 = cx + kw, cy + kh
    kx0 = max(0, -x0)
    ky0 = max(0, -y0)
    x0c, y0c = max(0, x0), max(0, y0)
    x1c, y1c = min(W2, x1), min(H2, y1)
    if x1c <= x0c or y1c <= y0c:
        return
    level[y0c:y1c, x0c:x1c] += amp * k[ky0:ky0 + (y1c - y0c), kx0:kx0 + (x1c - x0c)]


# --------------------------------------------------------------- background --
def build_background(rng):
    """Static sky + dust fields (all at SS resolution)."""
    yy, xx = np.mgrid[0:H2, 0:W2]
    X = (xx.astype(np.float32) + 0.5) / SS
    Y = (yy.astype(np.float32) + 0.5) / SS

    # base sky: gentle vertical lift, near-black at the top
    base = (0.0195
            + 0.0200 * (Y / H) ** 1.25
            + 0.0045 * np.exp(-((X - 600.0) / 520.0) ** 2)
            - 0.0060 * np.exp(-((X - 30.0) / 300.0) ** 2)
            - 0.0050 * np.exp(-((X - 1170.0) / 300.0) ** 2))
    base = np.clip(base, 0.0090, None).astype(np.float32)

    # milky way: layered 1/f noise shaped into a wide anisotropic river
    n1 = spectral_noise(rng, (H2, W2), slope=1.55, aniso_x=0.30, aniso_y=1.0)
    n2 = spectral_noise(rng, (H2, W2), slope=1.05, aniso_x=0.48, aniso_y=1.0)
    lane = spectral_noise(rng, (H2, W2), slope=1.90, aniso_x=0.22, aniso_y=1.0)
    grain = spectral_noise(rng, (H2, W2), slope=0.75, aniso_x=0.80, aniso_y=1.0)
    cloud = 1.0 / (1.0 + np.exp(-1.05 * n1))
    fine = 1.0 / (1.0 + np.exp(-0.90 * n2))
    grain_t = 1.0 / (1.0 + np.exp(-1.1 * grain))
    dark = smoothstep((lane - 0.30) / 1.5)

    yc = band_centre(X)
    v = Y - yc
    band = 0.62 * np.exp(-(v / 68.0) ** 2) + 0.38 * np.exp(-(v / 182.0) ** 2)

    # slow brightness changes along the river
    knot_x = np.linspace(-40.0, W + 40.0, 11)
    knot_y = rng.random(knot_x.size)
    along_1d = np.interp(np.arange(W2, dtype=np.float32) / SS, knot_x, knot_y)
    along = (0.82 + 0.36 * along_1d)[None, :]

    # meandering dark rift through the band (dust lane)
    rift_off = 13.0 * np.sin(X / 200.0 + 1.1) + 6.0 * np.sin(X / 83.0)
    rift = np.exp(-((v - rift_off) / 16.0) ** 2) * (0.40 + 0.60 * dark)

    # broad bright core region in the upper right
    core_glow = np.exp(-((X - 950.0) / 340.0) ** 2) * np.exp(-((Y - 90.0) / 145.0) ** 2)

    dust = band * along
    knots = cloud ** 2.2 * (0.58 + 0.42 * fine)
    ridge = np.exp(-(v / 30.0) ** 2) * (0.25 + 0.75 * fine)
    dust_level = dust * (0.070 + 0.310 * knots + 0.110 * ridge
                         + 0.085 * (fine - 0.5) + 0.070 * (grain_t - 0.5))
    dust_level += 0.090 * core_glow
    dust_level -= 0.300 * rift * dust
    dust_level = np.clip(dust_level, 0.0, 0.720).astype(np.float32)

    # extremely restrained atmospheric horizon: a faint feathered lift
    # along the lower edge, like airglow above a distant limb.
    horizon = 0.55 + 0.45 * np.clip((X - 260.0) / 940.0, 0.0, 1.0)
    horizon *= np.exp(-np.clip(H - Y, 0.0, None) / 62.0) ** 1.4
    horizon *= 0.048

    planet_mask = np.zeros((H2, W2), dtype=np.float32)
    sky = np.clip(base + horizon, 0.0, 1.0).astype(np.float32)
    dust_level *= (1.0 - planet_mask)

    # animation terms for the dust (exactly periodic over CYCLE)
    t1 = 0.5 + 0.5 * np.cos(2 * np.pi * X / 470.0 - 2 * np.pi * Y / 320.0 + 0.9)
    t2 = 0.5 + 0.5 * np.cos(2 * np.pi * X / 880.0 + 2 * np.pi * Y / 210.0 - 2.1)
    dust_terms = np.stack([dust_level, (dust_level * (t1 - 0.5)).astype(np.float32),
                           (dust_level * (t2 - 0.5)).astype(np.float32)], axis=0)

    # calm, feathered zone behind the typography
    scrim = 1.0 - 0.52 * np.exp(-((X - 600.0) / 330.0) ** 4
                                - ((Y - 152.0) / 84.0) ** 4)
    scrim = np.clip(scrim, 0.34, 1.0).astype(np.float32)

    # static dither noise (never changes -> no temporal palette crawl)
    dither = rng.random((H, W)).astype(np.float32) - 0.5

    return dict(base=sky.astype(np.float32), dust=dust_terms,
                planet_mask=planet_mask, scrim=scrim, dither=dither)


# ----------------------------------------------------------------- renderer --
class Renderer:
    def __init__(self, seed: int = SEED):
        self.rng = np.random.default_rng(seed)
        self.static = build_background(self.rng)
        self.stars = make_stars(self.rng)
        # drop stars hidden by the planet
        pm = self.static["planet_mask"]
        keep = []
        for s in self.stars:
            px = int(np.clip((s.x + 0.5) * SS, 0, W2 - 1))
            py = int(np.clip((s.y + 0.5) * SS, 0, H2 - 1))
            if pm[py, px] > 0.55:
                continue
            keep.append(s)
        self.stars = keep
        self.twinkle = twinkle_curves(self.stars)
        self.text = text_layer()

    def frame_level(self, n: int) -> np.ndarray:
        t = (n % NFRAMES) / NFRAMES * CYCLE
        st = self.static
        w = 2 * np.pi * t / CYCLE
        dust = (st["dust"][0]
                + 0.065 * math.cos(w + 0.4) * st["dust"][1] * 2.0
                + 0.045 * math.cos(2 * w + 1.9) * st["dust"][2] * 2.0)
        level = st["base"] + dust

        pmask = st["planet_mask"]
        tw = self.twinkle[n % NFRAMES]
        for i, s in enumerate(self.stars):
            amp = s.base * float(tw[i])
            k = s.kernel
            x0, y0 = s.x0, s.y0
            x1, y1 = x0 + k.shape[1], y0 + k.shape[0]
            kx0 = max(0, -x0)
            ky0 = max(0, -y0)
            x0c, y0c = max(0, x0), max(0, y0)
            x1c, y1c = min(W2, x1), min(H2, y1)
            if x1c <= x0c or y1c <= y0c:
                continue
            sub = k[ky0:ky0 + (y1c - y0c), kx0:kx0 + (x1c - x0c)]
            pm = pmask[y0c:y1c, x0c:x1c]
            level[y0c:y1c, x0c:x1c] += amp * sub * (1.0 - pm)

        for m in METEORS:
            draw_meteor(level, m, t)

        level *= st["scrim"]
        np.maximum(level, self.text, out=level)
        # downsample 2x2 box
        if SS == 2:
            level = level.reshape(H, 2, W, 2).mean(axis=(1, 3))
        else:
            level = np.asarray(Image.fromarray((level * 255).astype(np.uint8))
                               .resize((W, H), Image.BOX), dtype=np.float32) / 255.0
        return level

    def quantise(self, level: np.ndarray) -> np.ndarray:
        idx = np.rint(level * 255.0 + self.static["dither"])
        return np.clip(idx, 0, 255).astype(np.uint8)


# -------------------------------------------------------------------- output --
def save_gif(frames: list[Image.Image], palette: np.ndarray, path: Path,
             optimize: bool = True):
    flat = palette.flatten().tolist() + [0] * (768 - len(palette.flatten().tolist()))
    frames[0].save(
        path,
        save_all=True,
        append_images=frames[1:],
        duration=DELAY_CS * 10,
        loop=0,
        optimize=optimize,
        disposal=1,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", type=int, default=NFRAMES)
    ap.add_argument("--gif", action="store_true")
    ap.add_argument("--sheet", action="store_true")
    ap.add_argument("--no-optimize", action="store_true")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    frames_dir = CACHE / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    r = Renderer()
    palette = colour_lut()
    print(f"stars: {len(r.stars)}  palette entries: {N_LEVELS}")

    rendered = []
    for n in range(args.frames):
        lvl = r.frame_level(n)
        idx = r.quantise(lvl)
        img = Image.fromarray(idx, mode="P")
        img.putpalette(palette.flatten().tolist())
        rendered.append(img)
        img.convert("RGB").save(frames_dir / f"f{n:04d}.png")
        if n % 25 == 0:
            print(f"  frame {n}/{args.frames-1}", flush=True)

    if args.gif and args.frames == NFRAMES:
        gif_path = OUT / "metanoid-space-banner.gif"
        save_gif(rendered, palette, gif_path, optimize=not args.no_optimize)
        print("gif:", gif_path, gif_path.stat().st_size, "bytes")

    return rendered


if __name__ == "__main__":
    main()
