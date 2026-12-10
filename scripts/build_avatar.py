#!/usr/bin/env python3
"""Build the METANOID profile picture (avatar).

The artwork in assets/brand/avatar-gen.png is generated from the supplied logo
(assets/brand/mark.png) on a near-black star field. This script locks that art
to the profile palette -- the mark becomes exactly #F2F4F7, the plate is held
inside #030407..#090B10, stars stay neutral -- and writes the upload file plus
two proofs.

Outputs (assets/brand/):
    avatar.png          1024 x 1024, the file to upload to GitHub
    avatar-circle.png   circular-crop proof (what a GitHub avatar actually shows)
    avatar-64.png       64 px proof, the size it appears in feeds
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "assets" / "brand"
SOURCE = BRAND / "avatar-gen.png"

S = 1024
PAPER = (3, 4, 7)          # #030407
HORIZON = (9, 11, 16)      # #090B10
SILVER = (242, 244, 247)   # #F2F4F7

MARK_LO, MARK_HI = 0.55, 0.92   # luminance ramp of the mark's anti-aliased edge


def main() -> None:
    src = np.asarray(Image.open(SOURCE).convert("RGB"), dtype=np.float32) / 255.0
    if src.shape[:2] != (S, S):
        raise SystemExit(f"expected a {S} px square, got {src.shape[1]}x{src.shape[0]}")

    lum = src.mean(axis=2)
    w = np.clip((lum - MARK_LO) / (MARK_HI - MARK_LO), 0.0, 1.0)[..., None]
    w = w * w * (3.0 - 2.0 * w)                      # smoothstep, soft edge

    silver = np.array(SILVER, dtype=np.float32) / 255.0
    out = src * (1.0 - w) + silver * w

    # hold the plate inside the palette: paper at the darkest, horizon at the
    # brightest, nothing above it (stars keep their own level)
    plate = lum < 0.30
    lo = np.array(PAPER, dtype=np.float32) / 255.0
    hi = np.array(HORIZON, dtype=np.float32) / 255.0
    band = hi - lo
    t = (out[plate] - lo) / band
    t = t / max(float(np.percentile(t, 99.5)), 1e-6)
    out[plate] = lo + band * (0.30 + 0.70 * np.clip(t, 0.0, 1.0))

    img = Image.fromarray(np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8))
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
