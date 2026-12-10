#!/usr/bin/env python3
"""Build the METANOID profile picture (avatar).

The mark is the supplied logo, rendered in assets/brand/avatar-gen.png. This
script keeps that mark — flat, crisp, nothing redrawn — and rebuilds the sky
behind it procedurally: a near-black plate with a slow diagonal lift, a faint
Milky Way, and a real star field (hundreds of stars, a few carrying four-point
flares). Everything is locked to the profile palette.

Outputs (assets/brand/):
    avatar.png          1024 x 1024, the file to upload to GitHub
    avatar-circle.png   circular-crop proof (what a GitHub avatar actually shows)
    avatar-64.png       64 px proof, the size it appears in feeds
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))

from render_banner import gaussian_patch, spectral_noise  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "assets" / "brand"
SOURCE = BRAND / "avatar-gen.png"

S = 1024
SS = 2
N = S * SS
SEED = 20261210

PAPER = np.array((3, 4, 7), dtype=np.float32)
HORIZON = np.array((9, 11, 16), dtype=np.float32)
SILVER = np.array((242, 244, 247), dtype=np.float32)
DIM = np.array((168, 175, 186), dtype=np.float32)

MARK_LO, MARK_HI = 0.55, 0.92      # luminance ramp of the mark's soft edge


# ----------------------------------------------------------------- the mark --
def mark() -> tuple[np.ndarray, np.ndarray]:
    """Return (alpha, rgb) of the supplied mark, colour-locked to the palette."""
    src = np.asarray(Image.open(SOURCE).convert("RGB"), dtype=np.float32) / 255.0
    if src.shape[:2] != (S, S):
        raise SystemExit(f"expected a {S} px square, got {src.shape[1]}x{src.shape[0]}")
    lum = src.mean(axis=2)
    a = np.clip((lum - MARK_LO) / (MARK_HI - MARK_LO), 0.0, 1.0)
    a = a * a * (3.0 - 2.0 * a)                       # smoothstep edge
    rgb = np.broadcast_to(SILVER, (S, S, 3)).astype(np.float32)
    return a[..., None], rgb


# -------------------------------------------------------------------- sky ----
def add_star(canvas: np.ndarray, x: float, y: float, mag: float,
             sigma: float, spike: tuple | None = None) -> None:
    k = gaussian_patch(sigma, *(spike or (None, 0.0, 0.0)))
    r = k.shape[0] // 2
    cx, cy = int(x), int(y)
    x0, x1 = max(0, cx - r), min(N, cx + r + 1)
    y0, y1 = max(0, cy - r), min(N, cy + r + 1)
    if x1 <= x0 or y1 <= y0:
        return
    ky0, ky1 = r - (cy - y0), r + (y1 - cy)
    kx0, kx1 = r - (cx - x0), r + (x1 - cx)
    canvas[y0:y1, x0:x1] += mag * k[ky0:ky1, kx0:kx1]




def render_sky(rng) -> np.ndarray:
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    X, Y = (xx + 0.5) / N, (yy + 0.5) / N

    # plate: near-black, lifted toward the upper left, with a soft glow low in
    # the frame; the whole field sits under 20/255 so the mark always dominates
    lift = 0.62 * (1.0 - X) + 0.38 * (1.0 - Y)
    level = 0.006 + 0.058 * lift ** 1.5
    level += 0.010 * np.exp(-(((X - 0.5) ** 2 + (Y - 0.55) ** 2) / 0.30))

    # Milky Way: a wide band on the diagonal, its body made of slow noise plus a
    # fine grain, so it reads as dust and never as a gradient
    ang = 0.66
    d = (X - 0.5) * math.cos(ang) + (Y - 0.5) * math.sin(ang)
    band = np.exp(-(d / 0.22) ** 2)
    slow = spectral_noise(rng, (N, N), slope=1.8, aniso_x=0.55, aniso_y=1.0)
    fine = spectral_noise(rng, (N, N), slope=0.9, aniso_x=1.0, aniso_y=1.0)
    dust = (1.0 / (1.0 + np.exp(-1.2 * slow))) * (0.62 + 0.38 * fine)
    level += 0.105 * band * dust

    t = np.clip(level / 0.13, 0.0, 1.0)
    rgb = PAPER[None, None, :] + (HORIZON - PAPER)[None, None, :] * t[..., None]

    # stars: a deep field of small ones, a scattering of heavier ones, and a
    # few that carry four-point flares. Magnitudes are steeply weighted so the
    # sky keeps depth instead of reading as dust.
    field = np.zeros((N, N), dtype=np.float32)

    def region_ok(x, y, r_min):
        return math.hypot(x / N - 0.5, y / N - 0.5) >= r_min

    # a slow density map: some parts of the sky are crowded, others almost bare
    density = spectral_noise(rng, (N, N), slope=2.4, aniso_x=0.8, aniso_y=0.8)
    density = 1.0 / (1.0 + np.exp(-1.6 * density))

    for _ in range(3400):                                    # the field
        x, y = rng.random() * N, rng.random() * N
        if rng.random() > 0.30 + 0.85 * density[int(y), int(x)]:
            continue
        u = float(rng.random())
        mag = u ** 4.5
        sigma = (0.38 + 0.55 * mag) * SS
        add_star(field, x, y, 0.10 + 1.25 * mag, sigma)

    for _ in range(300):                                     # mid weights
        x, y = rng.random() * N, rng.random() * N
        if rng.random() > 0.25 + 0.90 * density[int(y), int(x)]:
            continue
        mag = float(rng.uniform(0.30, 1.0)) ** 1.6
        add_star(field, x, y, 0.40 + 0.85 * mag, (0.95 + 0.7 * mag) * SS)

    # five named lights, set in the open sky left and right of the mark, each
    # carrying the same four-point flare the banner's stars use
    for hx, hy, hm in ((0.135, 0.215, 0.95), (0.868, 0.300, 0.80),
                       (0.105, 0.625, 0.72), (0.895, 0.665, 0.88),
                       (0.163, 0.882, 0.62)):
        add_star(field, hx * N, hy * N, 1.35 * hm, 1.15 * SS,
                 spike=(True, 13.0 * SS, 0.055))
        add_star(field, hx * N, hy * N, 0.55 * hm, 3.2 * SS)

    star_rgb = field[..., None] * np.array((214, 219, 228), dtype=np.float32)[None, None, :]
    out = rgb + star_rgb

    # vignette: corners fall away so the circular crop never shows an edge
    r = np.sqrt((X - 0.5) ** 2 + (Y - 0.5) ** 2) / 0.7071
    out *= np.clip(1.0 - 0.52 * r ** 2.6, 0.0, 1.0)[..., None]
    return out


def main() -> None:
    rng = np.random.default_rng(SEED)
    sky = render_sky(rng)
    sky = sky.reshape(S, SS, S, SS, 3).mean(axis=(1, 3))          # downsample

    a, mark_rgb = mark()
    out = sky * (1.0 - a) + mark_rgb * a

    img = Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))
    img.save(BRAND / "avatar.png", optimize=True)

    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, S - 1, S - 1], fill=255)
    circle = Image.new("RGB", (S, S), (13, 17, 23))
    circle.paste(img, (0, 0), mask)
    circle.save(BRAND / "avatar-circle.png", optimize=True)
    img.resize((64, 64), Image.LANCZOS).save(BRAND / "avatar-64.png", optimize=True)

    print("avatar.png", (BRAND / "avatar.png").stat().st_size, "bytes")


if __name__ == "__main__":
    main()
