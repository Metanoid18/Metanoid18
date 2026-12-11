# METANOID — profile design system

The profile page is one composition, not a stack of widgets. Every element —
banner, charts, badges, rules, closing mark — is generated from code in
`scripts/` and shares a single palette, a single measure and a single type
scale. Nothing is loaded from a third-party card service.

## Principles

1. **One colour.** A cold monochrome ramp, near-black paper to silver ink.
   Hue is the enemy of a starfield; there is no accent colour anywhere.
2. **One measure.** Every panel is 880 units wide and stacks flush, so the
   page reads as a printed spec sheet rather than a collage.
3. **Type as vector.** SVG in a GitHub README cannot load a webfont, so every
   glyph is converted to an outlined path with fontTools. Montserrat looks
   identical on every machine; labels can never reflow or clip.
4. **Paired schemes.** Each asset ships in a dark and a light variant, chosen
   with `<picture><source media="(prefers-color-scheme: …)">`. The light
   variant is not a tint — the banner becomes a star chart printed on paper.
5. **Honest numbers.** Charts are drawn from `assets/stats/data.json`, a
   snapshot of public GitHub data, not from a decorative random walk.

## Palette

| Token | Dark | Light | Use |
|---|---|---|---|
| `panel` | `#090C11` | `#FFFFFF` | card surface |
| `panel_soft` | `#0D1118` | `#FAFBFC` | badge fill |
| `line` | `#1C222C` | `#DDE2EA` | card border, hairlines |
| `line_soft` | `#151B24` | `#EDF0F4` | internal dividers |
| `ink` | `#EAEDF3` | `#101419` | headline text, figures |
| `dim` | `#98A1B0` | `#525B68` | body text, icons |
| `faint` | `#75808F` | `#69717F` | eyebrow labels |
| `ghost` | `#555F6D` | `#8F97A5` | hairline stars in the ornaments |

The banner uses its own photographic ramp (`#030407` … `#F2F4F7`) and its
light counterpart (`#FBFCFD` … `#0A0D12`); both are documented in
`assets/banner/TECHNICAL_REPORT.md`.

## Type scale

| Role | Weight | Size | Tracking |
|---|---|---|---|
| Eyebrow (panel label) | 600 | 9.0 | 0.26 em |
| Micro (axis, legend) | 600 | 7.2–7.6 | 0.24 em |
| Label (badge) | 600 | 9.5 | 0.14 em |
| Body (legend rows) | 500 | 10 | 0.04 em |
| Figure | 600 | 26 | 0.015 em |
| Wordmark (banner) | 500 | 96 | 0.052 em |

## Assets

| File | Size | Contents |
|---|---|---|
| `assets/banner/metanoid-space-banner.gif` | 2.30 MB | animated dark banner, 12 s seamless loop |
| `assets/banner/metanoid-space-banner-still.png` | 203 KB | the same frame as the light banner, dark ramp — served under `prefers-reduced-motion` |
| `assets/banner/metanoid-space-banner-light.png` | 253 KB | light-mode banner, same sky printed on paper |
| `assets/stats/panels-*.svg` | 56 KB | metrics + language share, one band |
| `assets/stats/toolkit-*.svg` | 81 KB | stack spec sheet with brand marks |
| `assets/ornament/divider-*.svg` | 0.5 KB | hairline rule with a four-point star |
| `assets/ornament/signature-*.svg` | 3 KB | closing mark |
| `assets/icons/stack.json` | 16 KB | vendored Simple Icons paths (CC0) + 3 hand-drawn marks |
| `assets/brand/avatar.png` | 438 KB | profile picture, 1024 px, palette-locked |
| `assets/brand/avatar-circle.png` | 374 KB | circular-crop proof of the avatar |
| `assets/brand/avatar-64.png` | 6 KB | 64 px proof of the avatar |
| `assets/brand/mark.png` | 1.3 MB | the supplied logo, kept as the avatar's source |
| `assets/brand/avatar-gen.png` | 740 KB | the mark, keyed out of the supplied art |
| `assets/preview/page-dark.png` | 260 KB | the whole page composed at GitHub's README measure |
| `assets/preview/page-light.png` | 271 KB | the same page in the light scheme |

## Rebuild

```bash
python -m venv .venv
.venv/bin/pip install numpy pillow fonttools
.venv/bin/python scripts/build_assets.py        # banner GIF + light pair
.venv/bin/python scripts/build_profile_art.py   # panels, dividers, signature
.venv/bin/python scripts/build_icons.py         # refresh vendored icons
.venv/bin/python scripts/build_avatar.py        # profile picture + proofs
.venv/bin/python scripts/build_preview.py       # page previews, from the shipped assets
```

Refresh the numbers behind the charts (needs an authenticated `gh`), then
rebuild the artwork:

```bash
.venv/bin/python scripts/fetch_stats.py
.venv/bin/python scripts/build_profile_art.py
```

`fetch_stats.py` stores only public data: profile counts, public repositories,
the public contribution calendar and per-repository language bytes.

## Profile picture

The avatar is the supplied logo — the diamond with its opening, the tapering
point and the chevron — kept flat and crisp, with no bloom, no ring and no
frame, set on a sky built the same way the banner's is: a near-black plate
lifted toward the upper left, one broad Milky Way band on the diagonal whose
body is modulated by slow noise and fine grain, and a star field of roughly
3 700 lights. Density follows a second noise map, so the sky is crowded in some
places and almost bare in others; five named stars in the open sky left and
right of the mark carry the banner's four-point flare. A rim vignette pulls the
corners down so the circular crop never shows an edge.

`scripts/build_avatar.py` composes that sky, keys the mark out of the supplied
art, locks it to exactly `#F2F4F7` and writes the proofs. Every coloured value
comes from the palette: `#030407` to `#090B10` for the plate, `#A8AFBA` for star
light, `#F2F4F7` for the mark.

```bash
.venv/bin/python scripts/build_avatar.py
```

Upload `assets/brand/avatar.png` under **Settings → Profile picture**; GitHub
crops it to a circle, so `avatar-circle.png` is the proof to judge it by, and
`avatar-64.png` is the size it appears at in feeds and comments.

## QA

`scripts/svg_raster.py` rasterises the **shipped SVG files** (even-odd scanline
fill, 3× supersampling, transform groups composed like a browser) so the
artwork can be inspected pixel-for-pixel without cairo, rsvg or a browser:

```bash
.venv/bin/python scripts/svg_raster.py assets/stats/toolkit-dark.svg out.png
```

Every panel is checked this way — in both schemes, at README width — before it
is committed. `scripts/build_preview.py` goes one step further and composes the
whole page at GitHub's README measure (1012 px column, 880 px artwork) from the
shipped files themselves, so `assets/preview/page-*.png` cannot drift from what
the repository actually contains. The banner has its own numeric verification;
see `assets/banner/TECHNICAL_REPORT.md`.

## Accessibility

* Every `<svg>` carries `role="img"` and a descriptive `<title>`; every `<img>`
  in the README carries descriptive `alt` text, including the figures drawn in
  the charts.
* Decorative rules use empty `alt`.
* Measured contrast (WCAG 2.1), dark: `#EAEDF3` on `#090C11` **16.7:1**,
  `#98A1B0` **7.5:1**, `#75808F` **4.9:1**, `#555F6D` **3.0:1**; light:
  `#101419` on white **18.5:1**, `#525B68` **6.9:1**, `#69717F` **4.9:1**,
  `#8F97A5` **2.9:1**. Everything at 3.0:1 or below is ornament, never type —
  the two lowest values appear only as the hairline star dots in the rules.
* Nothing depends on colour to be understood: the language bar is labelled with
  names and percentages.
* The banner honours `prefers-reduced-motion`: that media query is evaluated
  before the colour-scheme ones, so a reader who asks for less motion gets one
  calm still frame instead of the 12 s animation, in whichever scheme they use.
