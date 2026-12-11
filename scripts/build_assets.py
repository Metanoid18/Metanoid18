#!/usr/bin/env python3
"""Build and verify the METANOID banner deliverables.

Outputs (assets/banner/):
  metanoid-space-banner.gif
  metanoid-space-banner-preview.png
  metanoid-space-banner-frames.png
  loop-boundary-check.png        (QA extra)
and prints machine-checkable metrics that feed TECHNICAL_REPORT.md.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_banner as rb  # noqa: E402

OUT = rb.OUT
CACHE = rb.CACHE
GIF = OUT / "metanoid-space-banner.gif"
PREVIEW = OUT / "metanoid-space-banner-preview.png"
LIGHT = OUT / "metanoid-space-banner-light.png"
STILL = OUT / "metanoid-space-banner-still.png"   # calm frame, dark ramp
LIGHT_FRAME = 110          # 4.40 s: calm sky, no meteor in flight
SHEET = OUT / "metanoid-space-banner-frames.png"
LOOPCHECK = OUT / "loop-boundary-check.png"

SHEET_FRAMES = [0, 28, 58, 92, 122, 154, 178, 206, 237, 262, 288, 299]
LOOP_FRAMES = [296, 297, 298, 299, 0, 1, 2, 3]


def tile_sheet(paths, labels, out, cols, tile_w, title, cap=20):
    tw = tile_w
    th = round(tile_w * rb.H / rb.W)
    pad, gap = 26, 14
    rows = (len(paths) + cols - 1) // cols
    cw = cols * tw + (cols - 1) * gap + 2 * pad
    ch = rows * (th + cap) + (rows - 1) * gap + 2 * pad + 24
    sheet = Image.new("RGB", (cw, ch), (3, 4, 7))
    d = ImageDraw.Draw(sheet)
    d.text((pad, pad - 6), title, font=rb.load_font(13, 500), fill=(168, 175, 186))
    lab_font = rb.load_font(9, 400)
    for i, (p, lab) in enumerate(zip(paths, labels)):
        r, c = divmod(i, cols)
        x = pad + c * (tw + gap)
        y = pad + 16 + r * (th + cap + gap)
        im = Image.open(p).convert("RGB").resize((tw, th), Image.LANCZOS)
        sheet.paste(im, (x, y))
        d.rectangle([x, y, x + tw - 1, y + th - 1], outline=(26, 29, 36))
        d.text((x + 1, y + th + 4), lab, font=lab_font, fill=(120, 127, 138))
    sheet.save(out)
    return sheet


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    frames_dir = CACHE / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    r = rb.Renderer()
    ramp = rb.colour_lut()
    # collapse ramp entries that sit within one 8-bit step of each other: every
    # pixel stays inside 1/255 of its original colour and the GIF roughly halves
    index_map, palette = rb.compact_palette(ramp, tol=1)
    level_error = int(np.abs(palette.astype(np.int16)[index_map]
                             - ramp.astype(np.int16)).max())
    print(f"stars={len(r.stars)} frames={rb.NFRAMES} "
          f"size={rb.W}x{rb.H} cycle={rb.CYCLE}s delay={rb.DELAY_CS*10}ms "
          f"palette={len(palette)}/{len(ramp)} max_level_error={level_error}")

    imgs = []
    for n in range(rb.NFRAMES):
        lvl = r.frame_level(n)
        idx = index_map[r.quantise(lvl)]
        im = Image.fromarray(idx, mode="P")
        im.putpalette(palette.flatten().tolist())
        imgs.append(im)
        im.save(frames_dir / f"f{n:04d}.png")
        if n % 50 == 0:
            print(f"  rendered {n}/{rb.NFRAMES - 1}", flush=True)

    # ---- seam proof: a frame rendered exactly one cycle later -----------
    seam = r.frame_level(rb.NFRAMES)  # wraps to phase 0 by construction
    first = r.frame_level(0)
    seam_delta = float(np.max(np.abs(seam - first)))

    # ---- encode GIF ------------------------------------------------------
    imgs[0].save(
        GIF, save_all=True, append_images=imgs[1:],
        duration=rb.DELAY_CS * 10, loop=0, optimize=True, disposal=1,
    )
    print("gif bytes:", GIF.stat().st_size)

    # ---- preview ---------------------------------------------------------
    preview_idx = 58
    Image.open(frames_dir / f"f{preview_idx:04d}.png").convert("RGB").save(PREVIEW)

    # ---- light-mode pair: same sky, printed on paper ---------------------
    light_lut = rb.colour_lut(rb.PALETTE_STOPS_LIGHT)
    light_idx = r.quantise(r.frame_level(LIGHT_FRAME))
    Image.fromarray(light_lut[light_idx]).save(LIGHT, optimize=True)
    print("light png bytes:", LIGHT.stat().st_size)

    # the same instant on the dark ramp: the still served to anyone who asks
    # for reduced motion, so both schemes show one calm, meteor-free frame
    Image.fromarray(palette[index_map[r.quantise(r.frame_level(LIGHT_FRAME))]]
                    ).save(STILL, optimize=True)
    print("still png bytes:", STILL.stat().st_size)

    # ---- contact sheet + loop strip -------------------------------------
    tile_sheet(
        [frames_dir / f"f{n:04d}.png" for n in SHEET_FRAMES],
        [f"frame {n:03d}   ·   {n / rb.NFRAMES * rb.CYCLE:5.2f} s" for n in SHEET_FRAMES],
        SHEET, cols=3, tile_w=400,
        title="METANOID · SEAMLESS STARFIELD — REPRESENTATIVE FRAMES",
    )
    tile_sheet(
        [frames_dir / f"f{n:04d}.png" for n in LOOP_FRAMES],
        [f"frame {n:03d}" for n in LOOP_FRAMES],
        LOOPCHECK, cols=4, tile_w=272,
        title="LOOP BOUNDARY · 299 → 0 → 1 (no cut, no brightness step)",
    )

    # ---- verification ----------------------------------------------------
    gif = Image.open(GIF)
    n_frames = getattr(gif, "n_frames", 1)
    durations = []
    decoded = []
    mismatch_pixels = 0
    max_decode_err = 0
    warm_pixels = 0
    max_spread = 0
    luma = []
    for i in range(n_frames):
        gif.seek(i)
        durations.append(gif.info.get("duration", None))
        rgb = np.asarray(gif.convert("RGB"), dtype=np.int16)
        src_rgb = palette[np.asarray(imgs[i])].astype(np.int16)
        diff = np.abs(rgb - src_rgb)
        max_decode_err = max(max_decode_err, int(diff.max()))
        mismatch_pixels += int((diff.max(axis=2) > 0).sum())
        warm_pixels += int((rgb[:, :, 0] > rgb[:, :, 2]).sum())
        max_spread = max(max_spread, int((rgb.max(axis=2) - rgb.min(axis=2)).max()))
        decoded.append(rgb.mean(axis=2))
        luma.append(float(rgb.mean()))
    loop_count = gif.info.get("loop", None)
    gif.close()

    src = np.stack([np.asarray(im) for im in imgs]).astype(np.int16)
    d = np.abs(np.diff(np.stack(decoded), axis=0))
    seam_dec = float(np.abs(decoded[0] - decoded[-1]).mean())
    per_frame = d.reshape(d.shape[0], -1).mean(axis=1)
    boundary_pct = float((per_frame < seam_dec).mean() * 100.0)

    # twinkle smoothness straight from the periodic curves used per star
    tw = r.twinkle
    tw_step = float(np.abs(np.diff(tw, axis=0)).max())
    tw_min = float(tw.min())
    depths = np.array([st.depth for st in r.stars])
    freqs = np.array([st.freq for st in r.stars])

    metrics = {
        "width": rb.W, "height": rb.H,
        "frames": n_frames,
        "frame_duration_ms": durations[0],
        "durations_unique": sorted(set(durations)),
        "total_duration_s": round(sum(durations) / 1000.0, 3),
        "light_png_bytes": LIGHT.stat().st_size,
        "still_png_bytes": STILL.stat().st_size,
        "light_frame": LIGHT_FRAME,
        "gif_bytes": GIF.stat().st_size,
        "gif_mb": round(GIF.stat().st_size / 1e6, 2),
        "loop_count": loop_count,
        "palette_drift_pixels": mismatch_pixels,
        "max_decode_error": max_decode_err,
        "warm_pixels": warm_pixels,
        "max_channel_spread": max_spread,
        "palette_entries": len(palette),
        "palette_ramp_entries": len(ramp),
        "palette_max_level_error": level_error,
        "seam_max_level_delta": seam_delta,
        "seam_mean_error_decoded": seam_dec,
        "boundary_percentile_of_deltas": round(boundary_pct, 1),
        "consecutive_mean_delta_range": [round(float(per_frame.min()), 4),
                                         round(float(per_frame.max()), 4)],
        "consecutive_mean_delta_mean": round(float(per_frame.mean()), 4),
        "max_frame_luma_step": round(float(np.abs(np.diff(luma)).max()), 4),
        "star_twinkle_max_step": round(tw_step, 5),
        "star_min_multiplier": round(tw_min, 3),
        "star_nearly_constant_pct": round(float((depths < 0.10).mean() * 100), 1),
        "star_freq_distribution": {int(k): int((freqs == k).sum()) for k in np.unique(freqs)},
        "star_count": len(r.stars),
        "meteors": [{"t0": m.t0, "dur": m.dur, "peak": m.peak} for m in rb.METEORS],
        "sample_mean_levels": [round(x, 3) for x in luma[::50]],
    }
    (CACHE / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
