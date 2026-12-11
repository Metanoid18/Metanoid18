# METANOID — profile design system

The profile page is one composition, not a stack of widgets. Every element —
banner, charts, badges, rules, closing mark — is generated from code in
`scripts/` and shares a single palette, a single measure and a single type
system — two faces, one rule for which is used where (see *Two voices*).
`scripts/fonts.py` owns them: it downloads, validates and instances the fonts,
and rewrites the cmap where a feature such as lining figures has to be applied
by hand. Nothing is loaded from a third-party card service.

## Principles

1. **One colour.** A cold monochrome ramp, near-black paper to silver ink.
   Hue is the enemy of a starfield; there is no accent colour anywhere.
2. **One measure.** Every panel is 880 units wide and stacks flush, so the
   page reads as a printed spec sheet rather than a collage.
3. **Type as vector.** SVG in a GitHub README cannot load a webfont, so every
   glyph is converted to an outlined path with fontTools. The type looks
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

## Two voices

One face cannot do both jobs here, so the page uses two, and the rule for which
is which is a size rule:

* **EB Garamond** (SIL OFL 1.1) — the editorial voice. The wordmark, the italic
  epigraph and the stat figures. It is a Garamond revival: high contrast, fine
  hairlines, drawn for display and text. It is never set below 26 px, because
  below that its hairlines are thinner than a device pixel at README width.
* **Montserrat** (SIL OFL 1.1) — the functional voice. Eyebrows, badges, chart
  labels, the signature: everything that has to survive at 7–12 px.

Two details make the Garamond usage accurate rather than decorative:

1. **Cap-height matching.** The wordmark is 104 px Garamond where it used to be
   96 px Montserrat: 104 × 0.650 = 67.6 px of cap against 96 × 0.700 = 67.2 px,
   so the lockup keeps exactly the scale the old static SVG header set.
2. **Lining figures.** EB Garamond ships oldstyle figures by default — charming
   in running text, uneven in a data grid, because 3, 4, 5, 7 and 9 drop below
   the baseline. `scripts/fonts.py` rewrites the cmap of the cached instance so
   the stat figures are the lining ones. The same rewrite feeds the SVG (which
   looks glyphs up in the cmap) and the PNG (which looks them up through
   FreeType), so both agree exactly.

The banner carries two lines and nothing else: *METANOID* and the epigraph
*Drawn to the unexplored.* in sentence-case italic — not tracked capitals, which
turn into grey texture at the banner's 0.73 scale. The eyebrow, its hairline and
the wordmark's accent rule were removed with it; with one line underneath the
name they were three ways of framing the same thing.

## Type scale

| Role | Family | Weight | Size | Tracking |
|---|---|---|---|---|
| Eyebrow (panel label) | Montserrat | 600 | 9.0 | 0.26 em |
| Micro (axis, legend) | Montserrat | 600 | 7.2–7.6 | 0.24 em |
| Label (badge) | Montserrat | 600 | 9.5 | 0.14 em |
| Body (legend rows) | Montserrat | 500 | 10 | 0.04 em |
| Signature | Montserrat | 600 | 9.0 | 0.36 em |
| Figure (stat) | EB Garamond | 600 | 31, lining | 0.35 px |
| Epigraph (banner) | EB Garamond Italic | 500 | 28 | 0.35 px |
| Wordmark (banner) | EB Garamond | 600 | 104, cap-matched | 0.075 em |

## Assets

| File | Size | Contents |
|---|---|---|
| `assets/banner/metanoid-space-banner.gif` | 2.30 MB | animated dark banner, 12 s seamless loop |
| `assets/banner/metanoid-space-banner-still.png` | 205 KB | the same frame as the light banner, dark ramp — served under `prefers-reduced-motion` |
| `assets/banner/metanoid-space-banner-light.png` | 254 KB | light-mode banner, same sky printed on paper |
| `assets/stats/panels-*.svg` | 61 KB | metrics + language share, one band |
| `assets/stats/toolkit-*.svg` | 81 KB | stack spec sheet with brand marks |
| `assets/ornament/divider-*.svg` | 0.5 KB | hairline rule with a four-point star |
| `assets/ornament/signature-*.svg` | 3 KB | closing mark |
| `assets/icons/stack.json` | 16 KB | vendored Simple Icons paths (CC0) + 3 hand-drawn marks |
| `assets/brand/avatar.png` | 783 KB | profile picture, 1024 px, palette-locked — the file to upload |
| `assets/brand/avatar-circle.png` | 687 KB | circular-crop proof of the avatar |
| `assets/brand/avatar-64.png` | 6 KB | 64 px proof of the avatar |
| `assets/brand/avatar-twinkle.gif` | 310 KB | 512 px, 36-frame twinkle loop for places that animate |
| `assets/brand/mark.png` | 1.3 MB | the supplied logo, kept as the avatar's source |
| `assets/brand/avatar-gen.png` | 740 KB | the mark, keyed out of the supplied art |
| `assets/preview/page-dark.png` | 260 KB | the whole page composed at GitHub's README measure |
| `assets/preview/page-light.png` | 270 KB | the same page in the light scheme |

## Rebuild

```bash
python -m venv .venv
.venv/bin/pip install numpy pillow fonttools
.venv/bin/python scripts/fonts.py               # fetch + instance the two faces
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
point and the chevron — and **not one coordinate of it is redrawn**. What the
build changes is its material, so it stops reading as a sticker on a photograph:

* the geometry is kept at full weight, and the fill is **mid silver**
  (`#C1C2C5`, 186–205/255) rather than white, so light can be seen to fall on
  it — a highlight along the edges facing the sky's light, a soft shade on the
  edges facing away, and a 10 % vertical falloff from the top;
* 3 % grain inside the fill, so the mark is made of the same material as the
  plate rather than of flat ink;
* three stars redrawn **in front of** it, so the dust appears to continue past
  the silhouette instead of stopping at it (see below);
* a soft edge throughout, no bloom, no ring, no frame.

It sits on a sky built the way the banner's is, but with more depth in it:

* a near-black plate lifted toward the upper left, deeper at the corners;
* one broad Milky Way band on the diagonal that widens and dims as it travels,
  so it has a near end and a far one, and is cut by a narrow **dust rift** along
  its spine — the thing that makes it read as a galaxy seen edge-on rather than
  an airbrushed stripe;
* two octaves of noise through the band's body, plus a broad, very low halation
  around its core;
* three star populations — a dense field of ~6 200 faint points that cluster
  with the dust, a main field with a steep magnitude distribution, and 15 named
  lights around the mark carrying the banner's four-point flares;
* a rim vignette so the circular crop never shows an edge.

`scripts/build_avatar.py` composes that sky, keys the mark out of the supplied
art, locks it to the palette and writes the proofs. Every colour comes from the
palette: `#020306` to `#0B0D13` for the plate, `#D6DBE4` for star light,
`#F2F4F7` held at 75–85 % tone for the mark. The mark is deliberately not the
wordmark's full white: silver here so the sky can be seen to be in front of it,
white there because type needs the last of the contrast.

```bash
.venv/bin/python scripts/build_avatar.py            # + avatar-twinkle.gif
.venv/bin/python scripts/build_avatar.py --no-twinkle
```

Upload `assets/brand/avatar.png` under **Settings → Profile picture**; GitHub
crops it to a circle, so `avatar-circle.png` is the proof to judge it by, and
`avatar-64.png` is the size it appears at in feeds and comments.

**Dust in front of the mark.** Three stars the field already contains — the mark
simply hides them — are redrawn above it, so the dust appears to continue past
the silhouette rather than stopping at it. A solid that occludes everything
reads as a layer on top of the sky; one with dust in front of it reads as a thing
in the sky.

It only works because of the tone, and the arithmetic says why. On the old
218–247 fill a star had 8–37 levels of headroom before it clipped, and at 460 it
was a single faint pixel: present, invisible. On the 186–205 silver it has
50–69, and the same stars register. They are chosen inside the mark by a wide
margin (12 px, more than a quarter of the narrowest arm) so the outline stays
absolute, spaced across it, and none is wider than 2 px at 1024 — at 64 and
32 px they add under 2/255 to any pixel, so the mark never speckles. Honest
accounting: at display size this is a detail you find rather than see; the tone
does the real work of seating the mark in the scene.

**About the twinkle.** `avatar-twinkle.gif` is a 36-frame, 2.16 s loop in which
every star's brightness is `1 + depth · 0.34 · sin(2π(freq·t + phase))` with
whole-number `freq`, so frame 36 collapses onto frame 0 exactly. It uses one
fixed luminance ramp (147 entries) for all frames, so nothing shifts colour
between frames. **GitHub flattens profile pictures to a single frame** — the
upload is still correct, it simply shows frame 0, which is `avatar.png`. The GIF
is there for anywhere that does animate.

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
