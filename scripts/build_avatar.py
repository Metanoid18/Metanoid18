#!/usr/bin/env python3
"""Build the METANOID profile picture (avatar).

The mark is the supplied logo, rendered in assets/brand/avatar-gen.png. This
script keeps that mark — flat, crisp, nothing redrawn — and rebuilds the sky
behind it procedurally.

The sky is built in layers, because depth is what separates a star field from a
noise texture:

1. a near-black plate with a slow diagonal lift;
2. a Milky Way band, cut by a dust rift so it reads as two strands rather than
   an airbrushed stripe, its brightness broken up by two noise octaves;
3. a broad, very dim halation around the band's core;
4. three star populations — a dense field of faint points, mid-weight stars, and
   five named lights carrying four-point flares;
5. a tight vignette so the circular crop never shows an edge.

Outputs (assets/brand/):
    avatar.png          1024 x 1024, the file to upload to GitHub
    avatar-circle.png   circular-crop proof (what a GitHub avatar actually shows)
    avatar-64.png       64 px proof, the size it appears in feeds
    avatar-twinkle.gif  512 x 512, seamless twinkle loop, for places that animate

GitHub flattens profile pictures to a single frame, so avatar.png is the file
that matters there; the GIF exists for anything that does animate, and its first
frame is avatar.png.
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))

from render_banner import (compact_palette, gaussian_patch,  # noqa: E402
                           spectral_noise)

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "assets" / "brand"
SOURCE = BRAND / "avatar-gen.png"

S = 1024
SS = 2
N = S * SS
SEED = 20261210

PAPER = np.array((2, 3, 6), dtype=np.float32)
HORIZON = np.array((11, 13, 19), dtype=np.float32)
SILVER = np.array((242, 244, 247), dtype=np.float32)

MARK_LO, MARK_HI = 0.55, 0.92      # luminance ramp of the mark's soft edge

# Dust in front of the mark. These are stars the field already contains -- the
# mark simply hides them -- redrawn above it so the dust appears to continue
# past the object rather than stopping at its silhouette.
#
# This is the arithmetic that decides whether the layer is worth anything. On a
# 218-247 fill a star has 8-37 levels of headroom before it clips, and at 460 it
# is a single faint pixel: present, invisible. On the 180-200 fill below the
# headroom is 55-75 and the same stars read as points of light in front of the
# object. Same code, different outcome -- it is the tone that earns the effect.
FRONT_ENABLED = True   # reads now that the fill is silver, see SHADE_BASE
FRONT_COUNT = 3        # how many
FRONT_GAIN = 0.45      # how bright, relative to their own copy behind the mark
FRONT_AMP = (0.40, 0.85)   # level amplitude band, i.e. 86-182 levels x tint
FRONT_MIN_SEP = 0.15   # of the frame, between any two
FRONT_EDGE_KEEP = 12   # px inside the silhouette; the arms are only ~48 px wide
SLIM_PX = 0        # erosion of the mark; the full weight is kept
RIM_PX = 4         # how far the rim probe reaches
# The fill is mid silver, not white. At 218-247/255 a star drawn on top has only
# 8-37 levels of headroom before it clips, so foreground dust can never read; at
# 180-200 it has 55-75. The mark becomes an object that light falls on instead of
# a white shape laid over the sky. It is deliberately no longer the wordmark's
# #F2F4F7 -- silver here, white there, because the jobs differ.
SHADE_BASE = 0.750     # tone of the fill
SHADE_FALLOFF = 0.100  # extra tone from the bottom of the frame to the top

HIGHLIGHT = 0.22   # luminance added on the lit rims
SHADE = 0.18       # luminance removed on the rims facing away
GRAIN = 0.03       # peak-to-peak grain inside the fill


# ----------------------------------------------------------------- the mark --
def keyed() -> np.ndarray:
    """The supplied mark as an alpha mask, unchanged: nothing is redrawn."""
    src = np.asarray(Image.open(SOURCE).convert("RGB"), dtype=np.float32) / 255.0
    if src.shape[:2] != (S, S):
        raise SystemExit(f"expected a {S} px square, got {src.shape[1]}x{src.shape[0]}")
    lum = src.mean(axis=2)
    a = np.clip((lum - MARK_LO) / (MARK_HI - MARK_LO), 0.0, 1.0)
    return a * a * (3.0 - 2.0 * a)                    # smoothstep edge


def _erode(a: np.ndarray, px: int) -> np.ndarray:
    """Morphological erosion by `px`, one 3x3 min filter at a time."""
    img = Image.fromarray((a * 255).astype(np.uint8), "L")
    for _ in range(px):
        img = img.filter(ImageFilter.MinFilter(3))
    return np.asarray(img, dtype=np.float32) / 255.0


def _soften(x: np.ndarray, sigma: float) -> np.ndarray:
    img = Image.fromarray((np.clip(x, 0, 1) * 255).astype(np.uint8), "L")
    return np.asarray(img.filter(ImageFilter.GaussianBlur(sigma)),
                      dtype=np.float32) / 255.0


def mark() -> tuple[np.ndarray, np.ndarray]:
    """Return (alpha, rgb) of the supplied mark, colour-locked to the palette.

    The geometry is untouched -- not one coordinate is redrawn. What changes is
    the material: the edges facing the sky's light carry a one-pixel highlight
    with a soft shade on the edges facing away, the fill takes a 10 % vertical
    falloff and a whisper of grain, and a few stars are redrawn in front of it
    (see `select_front`). The fill is mid silver rather than white, which is what
    lets the front dust read at all. The mark stops being a sticker on a
    photograph.
    """
    a = _soften(_erode(keyed(), SLIM_PX), 1.1)

    # directional rims: a pixel whose up-left neighbour is outside the shape is
    # on the lit edge, and vice versa
    d = RIM_PX
    up_left = np.roll(np.roll(a, d, axis=0), d, axis=1)
    low_right = np.roll(np.roll(a, -d, axis=0), -d, axis=1)
    lit = _soften(np.clip(a - up_left, 0.0, 1.0), 1.6) * HIGHLIGHT
    dark = _soften(np.clip(a - low_right, 0.0, 1.0), 1.6) * SHADE

    yy = np.mgrid[0:S, 0:S][0].astype(np.float32) / (S - 1)
    shade = SHADE_BASE + SHADE_FALLOFF * (1.0 - yy)
    grain = (np.random.default_rng(SEED + 1).random((S, S)).astype(np.float32)
             - 0.5) * GRAIN
    tone = (shade * (1.0 + lit - dark) * (1.0 + grain))[..., None]
    rgb = np.broadcast_to(SILVER[None, None, :], (S, S, 3)) * tone
    return a[..., None], rgb


def select_front(a: np.ndarray, stars: list[Star]) -> list[tuple]:
    """Pick the stars that get redrawn in front of the mark.

    Constraints, in order of importance: inside the silhouette by a wide margin
    (the outline has to stay absolute at 32 px), spread across the mark, and
    faint enough that three of them cannot start to read as texture.
    """
    core = _erode(a[..., 0] if a.ndim == 3 else a, FRONT_EDGE_KEEP)
    picks: list[tuple] = []
    for i, st in enumerate(stars):
        if not (FRONT_AMP[0] <= st.amp <= FRONT_AMP[1]):
            continue
        cx = int((st.x0 + st.kernel.shape[1] / 2) / SS)
        cy = int((st.y0 + st.kernel.shape[0] / 2) / SS)
        if not (0 <= cx < S and 0 <= cy < S) or core[cy, cx] < 0.99:
            continue
        if any(math.hypot(cx - px, cy - py) < FRONT_MIN_SEP * S
               for _, _, px, py in picks):
            continue
        picks.append((i, st, cx, cy))
        if len(picks) == FRONT_COUNT:
            break
    return picks


def front_patch(picks: list[tuple], factors=None) -> np.ndarray:
    """The front dust as a 1024 px level buffer (0..1, scaled by `tint`)."""
    buf = np.zeros((S, S), dtype=np.float32)
    for j, (idx, st, cx, cy) in enumerate(picks):
        k = st.kernel
        h, w = k.shape[0] - k.shape[0] % 2, k.shape[1] - k.shape[1] % 2
        small = k[:h, :w].reshape(h // 2, 2, w // 2, 2).mean(axis=(1, 3))
        sh, sw = small.shape
        y0, x0 = cy - sh // 2, cx - sw // 2
        y1, x1 = min(S, y0 + sh), min(S, x0 + sw)
        if y1 <= y0 or x1 <= x0:
            continue
        gain = FRONT_GAIN * (factors[j] if factors is not None else 1.0)
        buf[y0:y1, x0:x1] += gain * st.amp * small[:y1 - y0, :x1 - x0]
    return buf


# -------------------------------------------------------------------- sky ----
def render_sky(rng) -> np.ndarray:
    yy, xx = np.mgrid[0:N, 0:N].astype(np.float32)
    X, Y = (xx + 0.5) / N, (yy + 0.5) / N

    # plate: near-black, lifted toward the upper left, with a soft glow low in
    # the frame; the whole field sits under 20/255 so the mark always dominates
    lift = 0.62 * (1.0 - X) + 0.38 * (1.0 - Y)
    level = 0.004 + 0.052 * lift ** 1.6
    level += 0.009 * np.exp(-(((X - 0.5) ** 2 + (Y - 0.55) ** 2) / 0.30))

    # Milky Way: a wide band on the diagonal, widening and dimming as it
    # travels across the frame so it has a near end and a far one
    ang = 0.66
    d = (X - 0.5) * math.cos(ang) + (Y - 0.5) * math.sin(ang)
    along = -(X - 0.5) * math.sin(ang) + (Y - 0.5) * math.cos(ang)
    width = 0.19 + 0.10 * np.clip(along + 0.5, 0.0, 1.0)
    band = np.exp(-(d / width) ** 2)
    band *= 0.72 + 0.56 * np.clip(0.5 - along, 0.0, 1.0)     # brighter near end

    # two octaves of dust give the band filaments instead of a gradient
    slow = spectral_noise(rng, (N, N), slope=1.8, aniso_x=0.55, aniso_y=1.0)
    fine = spectral_noise(rng, (N, N), slope=0.9, aniso_x=1.0, aniso_y=1.0)
    dust = (1.0 / (1.0 + np.exp(-2.0 * slow))) ** 1.3 * (0.42 + 0.58 * fine)

    # a rift: a narrow dark lane along the band's spine, the thing that makes
    # the Milky Way read as a galaxy seen edge-on rather than a smear
    rift = np.exp(-((d + 0.018 + 0.02 * fine) / 0.035) ** 2)
    level += 0.190 * band * dust * (1.0 - 0.68 * rift)

    # broad halation in the band's core, very low amplitude
    level += 0.026 * np.exp(-(d / 0.34) ** 2) * (0.55 + 0.45 * fine)

    t = np.clip(level / 0.16, 0.0, 1.0)
    rgb = PAPER[None, None, :] + (HORIZON - PAPER)[None, None, :] * t[..., None]

    # vignette: corners fall away so the circular crop never shows an edge
    r = np.sqrt((X - 0.5) ** 2 + (Y - 0.5) ** 2) / 0.7071
    out = rgb * np.clip(1.0 - 0.60 * r ** 2.4, 0.0, 1.0)[..., None]
    return out, dust


# ------------------------------------------------------------------ stars ----
@dataclass
class Star:
    """One star as a pre-rendered kernel placed at a fixed pixel origin."""
    x0: int
    y0: int
    kernel: np.ndarray
    amp: float
    phase: float
    freq: int          # whole twinkles per loop -> seamless
    depth: float       # how strongly this star reacts to a twinkle


def _place(field_or_stars, x, y, amp, sigma, spike=None):
    """Add a gaussian (optionally spiked) at (x, y); returns a Star record."""
    k = gaussian_patch(sigma, *(spike or (None, 0.0, 0.0)))
    r = k.shape[0] // 2
    cx, cy = int(x), int(y)
    star = Star(max(0, cx - r), max(0, cy - r), k, amp, 0.0, 1, 0.0)
    if field_or_stars is not None:
        x0, y0 = star.x0, star.y0
        x1, y1 = min(N, cx + r + 1), min(N, cy + r + 1)
        if x1 > x0 and y1 > y0:
            ky0, ky1 = r - (cy - y0), r + (y1 - cy)
            kx0, kx1 = r - (cx - x0), r + (x1 - cx)
            field_or_stars[y0:y1, x0:x1] += amp * k[ky0:ky1, kx0:kx1]
    return star


def star_field(rng, dust: np.ndarray) -> tuple[np.ndarray, list[Star]]:
    """Build the static field once and keep every star so it can twinkle."""
    field = np.zeros((N, N), dtype=np.float32)
    stars: list[Star] = []

    # a slow density map: some parts of the sky are crowded, others almost bare
    density = spectral_noise(rng, (N, N), slope=2.4, aniso_x=0.8, aniso_y=0.8)
    density = 1.0 / (1.0 + np.exp(-1.6 * density))

    def sample():
        x, y = rng.random() * N, rng.random() * N
        return x, y, 0.55 + 0.90 * float(dust[int(y), int(x)])

    # faint population: the depth cue. Many, dim, barely there, and they
    # cluster along the band exactly as the dust does
    for _ in range(6200):
        x, y, bias = sample()
        if rng.random() > (0.16 + 0.94 * density[int(y), int(x)]) * bias:
            continue
        u = float(rng.random())
        mag = u ** 5.0
        s = _place(field, x, y, 0.035 + 0.30 * mag, (0.32 + 0.30 * mag) * SS)
        s.depth, s.phase = 0.45, float(rng.random())
        stars.append(s)

    # main field
    for _ in range(2600):
        x, y, bias = sample()
        if rng.random() > (0.30 + 0.85 * density[int(y), int(x)]) * bias:
            continue
        u = float(rng.random())
        mag = u ** 4.2
        s = _place(field, x, y, 0.14 + 1.15 * mag, (0.42 + 0.55 * mag) * SS)
        s.depth, s.phase = 0.75, float(rng.random())
        s.freq = int(rng.integers(1, 3))
        stars.append(s)

    # mid weights
    for _ in range(320):
        x, y, bias = sample()
        if rng.random() > (0.25 + 0.90 * density[int(y), int(x)]) * bias:
            continue
        mag = float(rng.uniform(0.30, 1.0)) ** 1.6
        s = _place(field, x, y, 0.42 + 0.95 * mag, (0.78 + 0.45 * mag) * SS)
        s.depth, s.phase = 0.85, float(rng.random())
        s.freq = int(rng.integers(1, 3))
        stars.append(s)

    # named lights, set in the open sky around the mark, each carrying the same
    # four-point flare the banner's stars use; the long ones anchor the frame,
    # the short ones keep the field from reading as a sticker of stars
    lights = ((0.135, 0.215, 0.95, 13.0), (0.868, 0.300, 0.80, 12.0),
              (0.105, 0.625, 0.72, 11.0), (0.895, 0.665, 0.88, 12.5),
              (0.163, 0.882, 0.62, 10.0), (0.300, 0.078, 0.55, 7.5),
              (0.720, 0.086, 0.62, 8.0), (0.884, 0.500, 0.48, 7.0),
              (0.112, 0.398, 0.44, 7.0), (0.836, 0.812, 0.52, 7.5),
              (0.168, 0.722, 0.46, 7.0), (0.062, 0.158, 0.50, 8.0),
              (0.918, 0.902, 0.42, 6.5), (0.436, 0.962, 0.38, 6.5),
              (0.616, 0.952, 0.44, 6.5))
    for hx, hy, hm, spike_len in lights:
        halo = _place(field, hx * N, hy * N, 0.85 * hm, 3.4 * SS)
        halo.depth, halo.phase, halo.freq = 0.30, float(rng.random()), 1
        stars.append(halo)
        core = _place(field, hx * N, hy * N, 1.35 * hm, 1.15 * SS,
                      spike=(True, spike_len * SS, 0.052))
        core.depth, core.phase = 0.95, float(rng.random())
        core.freq = int(rng.integers(1, 2))
        stars.append(core)

    return field, stars


def twinkle(stars: list[Star], t: float) -> np.ndarray:
    """Brightness multiplier per star at loop position t in [0, 1)."""
    w = 2.0 * math.pi * t
    return np.array([1.0 + 0.34 * s.depth * math.sin(s.freq * w
                                                     + 2.0 * math.pi * s.phase)
                     for s in stars], dtype=np.float32)


# ----------------------------------------------------------------- twinkle --
TW_FRAMES = 36          # 36 x 60 ms = 2.16 s, and 36 frames of star motion
TW_DELAY = 60
TW_SIZE = 512


def frame_rgb(sky, base, stars, factors, a, mark_rgb, tint,
              picks=None) -> Image.Image:
    """Composite one frame: sky + (twinkled) field + mark + front dust."""
    field = base
    if factors is not None:
        delta = np.zeros_like(base)
        for s, f in zip(stars, factors):
            w = (f - 1.0) * s.amp
            if abs(w) < 0.004:          # below half a level: not worth drawing
                continue
            k = s.kernel
            kh, kw = k.shape
            y0, x0 = s.y0, s.x0
            y1, x1 = min(N, y0 + kh), min(N, x0 + kw)
            if y1 <= y0 or x1 <= x0:
                continue
            ky, kx = kh - (y1 - y0), kw - (x1 - x0)
            delta[y0:y1, x0:x1] += w * k[ky:ky + (y1 - y0), kx:kx + (x1 - x0)]
        field = base + delta
    out = sky + field[..., None] * tint
    small = out.reshape(S, SS, S, SS, 3).mean(axis=(1, 3))
    img = small * (1.0 - a) + mark_rgb * a
    if picks:
        facs = [factors[i] for i, *_ in picks] if factors is not None else None
        img = img + front_patch(picks, facs)[..., None] * tint
    return Image.fromarray(np.clip(img + 0.5, 0, 255).astype(np.uint8))


def luminance_lut(frames) -> np.ndarray:
    """level -> colour table measured from the frames (256 x 3, uint8)."""
    px = np.concatenate([np.asarray(f).reshape(-1, 3) for f in frames])
    idx = np.clip(np.rint(px.mean(axis=1)), 0, 255).astype(int)
    lut = np.full((256, 3), np.nan)
    for c in range(256):
        m = idx == c
        if m.any():
            lut[c] = px[m].mean(axis=0)
    known = np.where(~np.isnan(lut[:, 0]))[0]
    for ch in range(3):
        lut[:, ch] = np.interp(np.arange(256), known, lut[known, ch])
    return np.clip(np.rint(lut), 0, 255).astype(np.uint8)


def write_twinkle(sky, base, stars, a, mark_rgb, tint, picks) -> int:
    """Seamless twinkle loop.

    Every star's brightness is 1 + depth * 0.42 * sin(2*pi*(freq*t + phase))
    with an integer `freq`, so frame N collapses onto frame 0 exactly -- the
    same construction the banner uses, and the reason the loop does not pulse.
    One palette is fixed from frame 0 and reused, so nothing shifts colour.
    """
    frames = []
    for i in range(TW_FRAMES):
        f = twinkle(stars, i / TW_FRAMES)
        img = frame_rgb(sky, base, stars, f, a, mark_rgb, tint, picks)
        frames.append(img.resize((TW_SIZE, TW_SIZE), Image.LANCZOS))
    # One palette for the whole loop, built from the image itself rather than
    # handed to a median cut: for every one of the 256 luminance steps, take the
    # mean colour actually observed at that step across four frames spread
    # around the cycle. Median cut spends its entries on the near-black field,
    # which is 95 % of the pixels, and then snaps faint stars down by 40-80
    # levels; a luminance ramp gives every level a true colour instead.
    arrs = [np.asarray(fr) for fr in frames]
    lut = luminance_lut(arrs)
    index_map, palette = compact_palette(lut, tol=1)   # same trick as the banner
    table = palette.flatten().tolist()
    quant = []
    for arr in arrs:
        idx = np.clip(np.rint(arr.mean(axis=2)), 0, 255).astype(int)
        q = Image.fromarray(index_map[idx].astype(np.uint8), mode="P")
        q.putpalette(table)
        quant.append(q)
    print(f"  twinkle palette: {len(palette)} entries")
    path = BRAND / "avatar-twinkle.gif"
    quant[0].save(path, save_all=True, append_images=quant[1:],
                  duration=TW_DELAY, loop=0, optimize=True, disposal=1)
    return path.stat().st_size


# ------------------------------------------------------------------- build ---
def main() -> None:
    rng = np.random.default_rng(SEED)
    sky, dust = render_sky(rng)
    base, stars = star_field(rng, dust)
    tint = np.array((214, 219, 228), dtype=np.float32)[None, None, :]
    plate = sky + base[..., None] * tint

    def compose(with_front: bool = FRONT_ENABLED) -> tuple[Image.Image, np.ndarray, np.ndarray]:
        a, rgb = mark()
        small = plate.reshape(S, SS, S, SS, 3).mean(axis=(1, 3))
        out = small * (1.0 - a) + rgb * a
        if with_front:
            out = out + front_patch(picks)[..., None] * tint
        img = Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8))
        return img, a, rgb

    def circular(img: Image.Image) -> Image.Image:
        mask = Image.new("L", (S, S), 0)
        ImageDraw.Draw(mask).ellipse([0, 0, S - 1, S - 1], fill=255)
        c = Image.new("RGB", (S, S), (13, 17, 23))
        c.paste(img, (0, 0), mask)
        return c

    a_base, _ = mark()
    picks = []
    if FRONT_ENABLED:
        picks = select_front(a_base, stars)
        if len(picks) < FRONT_COUNT:
            raise SystemExit(f"only {len(picks)} stars qualify for the front layer")

    img, a_lit, rgb_lit = compose()

    img.save(BRAND / "avatar.png", optimize=True)
    circular(img).save(BRAND / "avatar-circle.png", optimize=True)
    img.resize((64, 64), Image.LANCZOS).save(BRAND / "avatar-64.png",
                                             optimize=True)

    gif_bytes = 0
    if "--no-twinkle" not in sys.argv:
        gif_bytes = write_twinkle(sky, base, stars, a_lit, rgb_lit, tint, picks)

    print(f"avatar.png {(BRAND / 'avatar.png').stat().st_size} bytes "
          f"| {len(stars)} stars, {len(picks)} in front "
          + (f"| avatar-twinkle.gif {gif_bytes} bytes" if gif_bytes else ""))


if __name__ == "__main__":
    main()
