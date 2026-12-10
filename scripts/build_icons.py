#!/usr/bin/env python3
"""Vendor the stack icons used by the toolkit panel.

Simple Icons (CC0 1.0) is pulled from the npm registry, and only the handful of
brand paths the profile actually uses are kept, in assets/icons/stack.json, so
the artwork builds without any network access.

Three marks are hand-drawn because the brands are not in Simple Icons:
  windows  -- four panes (Microsoft logos were withdrawn from the set)
  vscode   -- angle brackets
  windhawk -- wind lines
"""

from __future__ import annotations

import io
import json
import re
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "icons" / "stack.json"
REG = "https://registry.npmjs.org/simple-icons/-/simple-icons-{v}.tgz"
META = "https://registry.npmjs.org/simple-icons/latest"

SLUGS = ["html5", "css", "javascript", "typescript", "python", "cplusplus",
         "react", "nextdotjs", "tailwindcss", "vite", "flutter", "android",
         "androidstudio", "figma", "blender", "git"]

CUSTOM = {
    "windows": {
        "stroke": False,
        "path": ("M3 5.6l8-1.1v7.3H3zm9-1.25l9-1.25v8.6h-9zm-9 8.05h8v7.3l-8-1.1z"
                 "m9 0h9v8.6l-9-1.25z"),
    },
    "vscode": {
        "stroke": True,
        "path": "M8.4 7.2L4.1 12l4.3 4.8m7.2-9.6L19.9 12l-4.3 4.8m-2-12.2l-3.2 14.8",
    },
    "windhawk": {
        "stroke": True,
        "path": ("M4 8.6h9.4q3.1 0 3.1-2.7 0-2.2-2.2-2.2-1.5 0-2 1.4"
                 "M4 12.6h12.6"
                 "M4 16.6h7.4q2.6 0 2.6 2.3 0 2-2.1 2-1.4 0-1.9-1.3"),
    },
}


def main() -> None:
    ver = json.load(urllib.request.urlopen(META, timeout=60))["version"]
    blob = urllib.request.urlopen(REG.format(v=ver), timeout=120).read()
    icons: dict[str, dict] = {}
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tf:
        for slug in SLUGS:
            member = tf.extractfile(f"package/icons/{slug}.svg")
            if member is None:
                raise SystemExit(f"missing icon: {slug}")
            svg = member.read().decode()
            paths = re.findall(r'<path d="([^"]+)"', svg)
            if not paths:
                raise SystemExit(f"no path in {slug}")
            icons[slug] = {"stroke": False, "path": "".join(paths)}
    icons.update(CUSTOM)

    payload = {
        "_source": f"simple-icons {ver} (CC0 1.0); windows/vscode/windhawk hand-drawn",
        **icons,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=0) + "\n", encoding="utf-8")
    print("wrote", OUT, OUT.stat().st_size, "bytes,", len(icons), "icons")


if __name__ == "__main__":
    main()
