#!/usr/bin/env python3
"""Build every piece of artwork the profile README shows.

    .venv/bin/python scripts/build_profile_art.py [--preview]

Outputs, for both colour schemes:

    assets/stats/panels-{dark,light}.svg      numbers + language share band
    assets/stats/toolkit-{dark,light}.svg     the stack, as one spec sheet
    assets/ornament/divider-{dark,light}.svg  hairline + star rule
    assets/ornament/signature-{dark,light}.svg closing mark

Every glyph is outlined (see design.py), every colour comes from one monochrome
ramp, and all panels share the same 880 px measure and 206 px rhythm so the page
stacks like a printed spec sheet.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from design import PALETTE, TYPE, Canvas, github_data, text_width, write  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STATS = ROOT / "assets" / "stats"
ORN = ROOT / "assets" / "ornament"
ICONS = json.loads((ROOT / "assets" / "icons" / "stack.json").read_text())

W = 880
PANEL_H = 206
PAD = 28
RIGHT = W - PAD


# ------------------------------------------------------------------ helpers --
def eyebrow(c: Canvas, t: dict, left: str, right: str | None = None,
            y: float = 32) -> None:
    c.text(left, PAD, y, TYPE["eyebrow"], 600, 2.6, t["faint"])
    if right:
        c.text(right, RIGHT, y, TYPE["eyebrow"], 600, 2.6, t["faint"], anchor="end")


def badge(c: Canvas, t: dict, icon: str | None, label: str, x: float, y: float,
          h: float = 27) -> float:
    """One stack chip. Returns its width."""
    size = 9.5
    track = 1.35
    tw = text_width(label, size, 600, track)
    icon_w = 13.5 if icon else 0
    gap = 7.5 if icon else 0
    w = 11 + icon_w + gap + tw + 13
    c.rect(x, y, w, h, t["panel_soft"], r=7, stroke=t["line"], sw=1)
    if icon:
        c.icon(ICONS[icon]["path"], x + 11, y + (h - icon_w) / 2, icon_w,
               t["dim"], stroke=ICONS[icon].get("stroke", False))
    c.text(label, x + 11 + icon_w + gap, y + h / 2 + 3.4, size, 600, track,
           t["ink"])
    return w


# --------------------------------------------------------------- metrics ----
def metrics(t: dict, d: dict) -> Canvas:
    c = Canvas(430, PANEL_H, "Metanoid — profile numbers")
    c.panel(0, 0, 430, PANEL_H, t["panel"], t["line"], r=18)
    c.text("BY THE NUMBERS", PAD, 32, TYPE["eyebrow"], 600, 2.6, t["faint"])
    c.text(f"SINCE {d['user']['created']}", 430 - PAD, 32, TYPE["eyebrow"], 600,
           2.6, t["faint"], anchor="end")

    c.vrule(219, 58, 178, t["line_soft"])
    c.rule(PAD, 122, 430 - PAD, t["line_soft"])

    cells = [
        (PAD, 96, str(d["totals"]["contributions"]), "CONTRIBUTIONS"),
        (241, 96, str(d["user"]["public_repos"]), "PUBLIC REPOSITORIES"),
        (PAD, 172, str(d["totals"]["active_days"]), "ACTIVE DAYS"),
        (241, 172, str(d["totals"]["longest_streak"]), "LONGEST STREAK"),
    ]
    for x, base, value, label in cells:
        c.text(value, x, base, TYPE["figure"], 600, 0.35, t["ink"],
               family="serif", figures="lf")
        c.text(label, x, base + 17, 7.6, 600, 2.0, t["faint"])
    return c


# ------------------------------------------------------------- languages ----
def languages(t: dict, d: dict) -> Canvas:
    c = Canvas(430, PANEL_H, "Metanoid — most used languages")
    c.panel(0, 0, 430, PANEL_H, t["panel"], t["line"], r=18)
    c.text("LANGUAGES", PAD, 32, TYPE["eyebrow"], 600, 2.6, t["faint"])
    c.text("BY VOLUME", 430 - PAD, 32, TYPE["eyebrow"], 600, 2.6, t["faint"],
           anchor="end")

    langs = d["languages"][:5]
    bar_x, bar_w, bar_y, bar_h = PAD, 430 - 2 * PAD, 60, 9
    shadow = [0.95, 0.74, 0.55, 0.38, 0.24]
    total = sum(l["share"] for l in langs)
    gap = 3
    avail = bar_w - gap * (len(langs) - 1)
    x = bar_x
    for l, a in zip(langs, shadow):
        w = avail * l["share"] / total - 0.0
        c.rect(x, bar_y, w, bar_h, t["ink"], r=4.2, opacity=a)
        x += w + gap

    y = 106
    for l, a in zip(langs, shadow):
        c.rect(PAD, y - 8, 7, 7, t["ink"], r=2, opacity=a)
        c.text(l["name"], PAD + 17, y, 10, 500, 0.4, t["dim"])
        c.text(f"{l['share']:.1f}%", 430 - PAD, y, 10, 600, 0.6, t["ink"],
               anchor="end")
        y += 21
    return c


# --------------------------------------------------------------- toolkit ----
def toolkit(t: dict) -> Canvas:
    groups = [
        ("LANGUAGES", ["html5", "css", "javascript", "typescript", "python",
                       "cplusplus"], ["HTML", "CSS", "JavaScript", "TypeScript",
                                      "Python", "C++"]),
        ("FRAMEWORKS", ["react", "nextdotjs", "tailwindcss", "vite", "flutter"],
         ["React", "Next.js", "Tailwind CSS", "Vite", "Flutter"]),
        ("SYSTEMS", ["windows", "android"], ["Windows 11", "Android"]),
        ("TOOLING", ["vscode", "androidstudio", "figma", "blender", "windhawk",
                     "git"],
         ["VS Code", "Android Studio", "Figma", "Blender", "Windhawk", "Git"]),
    ]
    row_h = 44
    top = 54
    h = top + row_h * len(groups) + 12
    c = Canvas(W, h, "Metanoid — languages, frameworks, systems and tools")
    c.panel(0, 0, W, h, t["panel"], t["line"], r=18)
    eyebrow(c, t, "TOOLKIT", "WHAT I BUILD WITH")

    for i, (label, icons, names) in enumerate(groups):
        y = top + i * row_h
        c.text(label, PAD, y + 19, 8.2, 600, 2.4, t["faint"])
        x = 148
        for icon, name in zip(icons, names):
            x += badge(c, t, icon, name, x, y + 4) + 7
        if i < len(groups) - 1:
            c.rule(PAD, y + row_h - 1, RIGHT, t["line_soft"])
    return c


def panels(t: dict, d: dict) -> Canvas:
    """Metrics + languages as one 880 px band: one gutter, no table quirks."""
    c = Canvas(W, PANEL_H, "Metanoid — profile numbers and language share")
    c.merge(metrics(t, d), 0, 0)
    c.merge(languages(t, d), 450, 0)
    return c


# -------------------------------------------------------------- ornaments ---
def divider(t: dict) -> Canvas:
    c = Canvas(W, 20, "section divider")
    c.rule(40, 10, 404, t["line"], opacity=0.9)
    c.rule(476, 10, 840, t["line"], opacity=0.9)
    for dx in (-24, 24):
        c.dot(440 + dx, 10, 1.3, t["ghost"])
    c.star(440, 10, 4.6, t["dim"])
    return c


def signature(t: dict) -> Canvas:
    c = Canvas(W, 44, "METANOID — profile, 2026")
    c.rule(60, 22, 362, t["line"], opacity=0.9)
    c.rule(518, 22, 820, t["line"], opacity=0.9)
    c.text("METANOID   ·   MMXXVI", 440, 25.5, 9, 600, 3.2, t["faint"])
    return c


# -------------------------------------------------------------------- main --
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", action="store_true")
    args = ap.parse_args()

    d = github_data()
    jobs = {
        "panels": lambda t: panels(t, d),
        "toolkit": lambda t: toolkit(t),
    }
    total = 0
    for theme in ("dark", "light"):
        t = PALETTE[theme]
        for name, fn in jobs.items():
            path = STATS / f"{name}-{theme}.svg"
            total += write(path, fn(t).svg())
        for name in ("divider", "signature"):
            path = ORN / f"{name}-{theme}.svg"
            total += write(path, globals()[name](t).svg())
    print(f"artwork written: {total / 1024:.1f} KB")

    if args.preview:
        from svg_raster import render
        for theme in ("dark", "light"):
            bg = "#0D1117" if theme == "dark" else "#FFFFFF"
            for name in list(jobs) + ["divider", "signature"]:
                src = (STATS / f"{name}-{theme}.svg" if name in jobs
                       else ORN / f"{name}-{theme}.svg")
                render(src, ROOT / ".cache" / "art" / f"{name}-{theme}.png",
                       bg=bg)
        print("previews in .cache/art/")


if __name__ == "__main__":
    main()
