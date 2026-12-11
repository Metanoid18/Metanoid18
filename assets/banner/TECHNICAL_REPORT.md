# METANOID — Seamless Night-Sky Banner

Procedurally rendered, seamlessly looping 1200 × 300 profile banner for
METANOID. Everything is generated locally from code (Python, NumPy, Pillow);
no stock footage and no external render service.

This revision makes the starfield more photographic and raises the typography
to the scale of the previous static header (the wordmark is now 96 px, up from
56 px). It is the header at the top of `README.md`, and it now ships with a
light-mode counterpart so the page is complete in both colour schemes.

This revision adds a third member to the family: a dark still of the same
instant the light banner uses, served to readers who ask for reduced motion.
It also re-quantises the animation onto a compacted palette, which takes the GIF
from **5,884,212 B to 2,302,233 B** — a 61.0 % cut — while every one of the
1,080,000 pixels of all 300 frames stays within **1/255** of the approved
release. What the eye sees is unchanged; what the browser downloads is not.

## Deliverables

| File | Purpose | Size |
|---|---|---|
| `metanoid-space-banner.gif` | Final animated banner, infinite loop | 2.30 MB (2,302,233 B) |
| `metanoid-space-banner-preview.png` | Static preview, frame 058 (2.32 s, meteor in flight) | 193 KB |
| `metanoid-space-banner-frames.png` | Contact sheet, 12 representative frames | 414 KB |
| `loop-boundary-check.png` | QA extra: frames 296–299 → 000–003 across the seam | 76 KB |
| `metanoid-space-banner-light.png` | Light-mode pair: the same sky printed on paper, frame 110 (4.40 s) | 258 KB |
| `metanoid-space-banner-still.png` | Dark still of frame 110, for `prefers-reduced-motion` | 205 KB |

Source: `scripts/render_banner.py` (scene + animation) and
`scripts/build_assets.py` (encode + verification). Reproduce with:

```bash
python -m venv .venv
.venv/bin/pip install numpy pillow
.venv/bin/python scripts/build_assets.py
```

## Light-mode pair

`README.md` swaps between the animated dark banner and a static light one with
`<picture><source media="(prefers-color-scheme: …)">`. The light variant is the
*same* scene — identical stars, identical dust, identical type — re-mapped
through a second, inverted ramp:

| Level | Dark ramp | Light ramp |
|---|---|---|
| 0.00 | `#030407` | `#FBFCFD` (paper) |
| 0.15 | `#0D1016` | `#E6E9EF` |
| 0.30 | `#1E2129` | `#D5DAE2` |
| 0.50 | `#3E434C` | `#A7AFBB` |
| 0.70 | `#6D737E` | `#6D7786` |
| 0.85 | `#AAB1BA` | `#38414E` |
| 1.00 | `#F2F4F7` | `#0A0D12` (ink) |

Raising the level now *darkens* the pixel, so stars become graphite specks on
paper, the Milky Way becomes a soft pencil wash, and the wordmark becomes near
black. It reads as a printed star chart rather than a night sky, which is what
makes the pairing feel designed instead of merely inverted.

Frame 110 (4.40 s) was chosen deliberately: it sits between meteor 1 (ends
2.90 s) and meteor 2 (starts 5.60 s), so it carries no motion artefact and stays
legible as a still. Two files are rendered from that one instant — the light
chart, and the same frame on the dark ramp. It is a PNG, not a GIF: a printed
chart does not need to move, and a still keeps the page weight at a quarter of a
megabyte instead of another animation.

`README.md` serves the dark still to anyone who has asked their system for
reduced motion, with the light chart kept for light-scheme readers:

```html
<source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: light)" srcset="…banner-light.png">
<source media="(prefers-reduced-motion: reduce)" srcset="…banner-still.png">
<source media="(prefers-color-scheme: dark)" srcset="…banner.gif">
<source media="(prefers-color-scheme: light)" srcset="…banner-light.png">
```

Sources are evaluated top to bottom, so the reduced-motion rules win when they
apply and the animated banner is the default for everyone else.

## Specification

| Property | Value |
|---|---|
| Dimensions | 1200 × 300 px (4:1 panoramic) |
| Frame count | 300 |
| Frame delay | 40 ms (GIF `delay = 4 cs`), identical on every frame |
| Playback rate | 25 fps |
| Loop duration | 12.000 s |
| Looping | Infinite (`loop = 0`) |
| Colour depth | 139-colour cool-grey ramp (compacted from 256), static noise dither |
| Supersampling | 2× (rendered at 2400 × 600, box-filtered down) |
| Stars | 2,688 procedurally placed |
| Meteors | 3, fully contained inside the 12 s cycle |
| Palette | `#030407` → `#090B10` → `#A8AFBA` → `#F2F4F7` |

## Typography

| Element | Type | Size / spacing | Level |
|---|---|---|---|
| Wordmark | **EB Garamond SemiBold** | **104 px** (cap-height match to the old 96 px sans), 0.075 em tracking | soft white (1.0) |
| Epigraph | **EB Garamond Italic Medium** | 28 px, sentence case, 0.35 px tracking | silver (0.80) |

Two lines, and nothing else: *METANOID* over *Drawn to the unexplored.* The
eyebrow (`METANOID18 / PERSONAL PROFILE`), the full-width hairline that carried
it and the short accent rule under the wordmark are all gone. With a single
italic line beneath the name they were three ways of framing the same thing,
and each one flattened the sky behind it.

The block is centred on its ink, not on a baseline: cap top 84, epigraph
descender 216, against a 300 px plate — 84 px of air above and below.

The wordmark is cap-matched — 104 × 0.650 = 67.6 px against 96 × 0.700 = 67.2 px
— so the new face does not change the scale the old static SVG header set; it
changes the voice. Eight wide capitals in a Garamond need air, hence the wider
tracking: the lockup measures 635 px.

The epigraph is sentence case italic rather than tracked capitals. At README
width the banner is scaled to 0.73, and a tracked 15 px cap band at that size
reads as grey texture; a 28 px italic keeps its shape, and the full stop makes
it read as a dedication rather than a category label.

Only the epigraph is set in the serif's lighter cut; the eyebrow that used to be
set in Montserrat is gone, but the split survives elsewhere in the page — panel
eyebrows, badges and the signature are all still sans, because at 8-12 px a
Garamond hairline is thinner than one device pixel. All type is rendered at 2×
and composited above the sky with a feathered darkening pocket behind it, so
stars never compete with the letterforms. The banner is monochrome; no warm
accent colour is used.

## Realism work

* **Star field.** 2,688 stars with a steep magnitude distribution (many faint,
  few bright), band-clustered along the Milky Way, pin-sharp sub-pixel cores,
  restrained wide wings instead of uniform bokeh, and 12 “hero” stars with
  delicate four-point diffraction spikes.
* **Milky Way.** Layered 1/f noise shaped into an anisotropic river, with a
  fine-grain octave, a bright inner ridge, a broad core glow, and a meandering
  dark dust rift subtracted through the band. Brightness stays in the
  RGB 30–90 range so it reads as atmosphere, not a science-fiction nebula.
* **Depth.** Feathered airglow along the lower edge, a soft vignette, and a
  slightly lifted horizon keep the near-black sky from looking like a flat
  fill.
* **Motion.** Star positions are fixed; only brightness changes. Dust drifts
  through two slow travelling waves. The meteors are analytic tapered capsules
  with a saturated pinpoint head, tight flare and wide bloom.

## Animation architecture

Every animated quantity is a periodic function of loop phase
`p = t / 12 s`, with integer cycle counts, so the animation is periodic by
construction rather than by crossfading.

**Twinkling.** Each star's brightness is

```
b(t) = base · [(1 − d + d·(0.5 + 0.5·cos(2πf·p + φ)))
              · (1 − d₂ + d₂·(0.5 + 0.5·cos(4πf·p + φ₂)))]
```

with `f ∈ {1, 2, 3, 4}` complete cycles per loop (4–12 s periods), random
phase, and a low-skewed depth distribution: 42.5 % of stars vary by less than
10 %, the deepest by about 46 %. A fifth of the field is perfectly static.
The largest single-frame change in any star's brightness multiplier is 0.023
(≈ 2 % of that star's level), so nothing blinks or pops.

**Meteors.** Three events at 1.60 s, 5.60 s and 8.70 s, lasting 1.30 s,
1.15 s and 1.55 s, on 288 px, 289 px and 571 px paths. Each head follows a
straight path with cosine ease-in/ease-out; the intensity envelope is
`sin(πu)^1.45`, exactly zero at both ends. Trails are drawn analytically as a
tapered capsule with exponential falloff, a feathered far end, plus a tight
glow envelope. The last event ends at 10.25 s, well before the loop boundary,
so no meteor is ever cut by the seam.

**Cosmic dust.** Two periodic travelling waves (1 and 2 cycles per loop,
±13 % combined) modulate the band's brightness; the fine dust texture is
static. Star positions, band geometry and typography never move.

## Loop verification

| Check | Result |
|---|---|
| Frame at `t = 12.000 s` vs frame 0 (level domain) | max difference **0.0** |
| Decoded frame 299 → frame 0 mean luma difference | **0.0102 / 255** |
| Boundary delta percentile among all 299 transitions | **52.8th** (ordinary) |
| Consecutive-frame mean difference | 0.016 / 255 (range 0.004–0.066) |
| Frame-to-frame global luma change | ≤ 0.0079 / 255 |
| ffmpeg scene-cut scan over a 24 s double loop | no cuts at 0.015 or 0.003 threshold |
| Star positions across loop | fixed (no drift) |
| Meteors active near 0 s / 12 s | none |
| Single-frame star brightness jumps | none (max 2.3 %) |

The seam is not a crossfade: frame 300 is the same procedural evaluation as
frame 0, and every constituent animation closes its cycle exactly.

## GIF / palette verification

| Check | Result |
|---|---|
| Dimensions | 1200 × 300 in all 300 frames |
| Timing | all frames 40 ms, total 12.000 s, `loop = 0` (infinite) |
| Decoded frames vs rendered source | **0 mismatched pixels**, max RGB error 0 |
| Palette drift across frames | **0 pixels** |
| Palette entries | 139 (compacted from 256) |
| Max per-pixel deviation from the approved release | **1 / 255** |
| Warm pixels (R > B) | **0** |
| Maximum channel spread | 18 / 255 (cool blue-grey, no colour contamination) |
| Dither | static per-pixel noise, identical every frame → no temporal crawl |

Colour is handled as a single scalar level mapped through one monotone
grey-blue ramp, so every frame is quantised against the same palette in the
same way. Star twinkles cannot trigger palette re-quantisation flicker, and
the fixed dither adds film-like grain once rather than noise per frame.

## Optimisation performed

Measured, in this order. Only the last item was kept: it is the one that costs
nothing visible.

| Approach | Result | Verdict |
|---|---|---|
| Inter-frame delta frames | Pillow crops each frame to the bbox of its changes, but the banner changes in about 2 % of pixels *scattered across the whole frame*, so the bbox is the full frame every time | no gain |
| Transparency for unchanged pixels | Pillow 13's encoder never emits a GCE with a transparent index for these frames; verified by decoding the output and by byte-comparing encodes with and without a forced index | not available |
| APNG (would allow real delta frames) | 56.5 MB — Pillow's APNG writer stores full frames | rejected |
| Ordered 4×4 / 8×8 dither instead of random dither | 5.885 / 5.888 MB vs 5.884 MB: the grain is not what LZW is paying for | no gain |
| No dither at all | 5.880 MB — 0.07 % smaller, and it reintroduces banding | rejected |
| Uniform 128-level ramp | 3.22 MB, but the dark end loses half its steps | rejected |
| **Compacted ramp (139 entries, ≤ 1/255 merge)** | **2.30 MB, max error 1/255** | **shipped** |

The ramp was built as 256 steps because that is what a smooth photographic
gradient wants, but 71 % of its neighbouring entries sit within one 8-bit step
of each other — colours no display can distinguish and no eye can separate.
Merging those pairs changes 66 % of pixels by exactly 1/255 and nothing by more,
while giving LZW long runs to work with. `render_banner.compact_palette()` builds
the merge table; `build_assets.py` reports the resulting entry count and the
measured error bound, and both are written into `.cache/banner/metrics.json` on
every build.

Everything else stands:

* One fixed palette for every frame (no adaptive re-quantisation).
* Static noise dither at ±0.5 LSB instead of error diffusion, so there is no
  temporal dither crawl.
* Faint stars held perfectly static and dust modulation kept low.
* 2× supersampling with box downsampling for clean sub-pixel stars and type.
* Pillow's optimised GIF path (transparent unchanged pixels, disposal = 1).

## Known limitations

* **25 fps rather than 24 fps.** GIF delays are quantised to 10 ms; 24 fps
  needs alternating 40/50 ms delays and visible cadence judder. Uniform
  40 ms was chosen to protect smoothness.
* **256 colours.** The scene is monochrome, so the ramp is not limiting; very
  faint dust gradients can show extremely subtle banding on poorly calibrated
  displays despite the static dither.
* **2.30 MB.** Down from 5.88 MB, and served from GitHub's own origin rather
  than through camo, so it is fetched once and cached; it is still the heaviest
  thing on the page by a factor of ten.
* GIF has no motion blur; meteor trails are part of the artwork.
* Neither face is redistributed. `scripts/fonts.py` downloads the SIL-OFL
  variable fonts (Montserrat, EB Garamond roman and italic) from the Google
  Fonts repository on first run — validating the bytes, since the API answers
  with JSON unless asked for raw — and falls back to DejaVu Sans offline.
