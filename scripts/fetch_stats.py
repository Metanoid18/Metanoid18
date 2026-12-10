#!/usr/bin/env python3
"""Snapshot the numbers the profile artwork displays.

Writes assets/stats/data.json, which build_profile_art.py reads.  Keeping a
committed snapshot means the artwork can be rebuilt offline and byte-for-byte
reproducibly; re-run this script (needs an authenticated `gh`) to refresh.

Only public data is stored: profile counts, public repositories, the public
contribution calendar and per-repository language bytes.  No emails, no tokens.
"""

from __future__ import annotations

import datetime as dt
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "stats" / "data.json"
LOGIN = "Metanoid18"


def gh(*args: str) -> dict | list:
    res = subprocess.run(["gh", *args], capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"gh {' '.join(args)} failed:\n{res.stderr}")
    return json.loads(res.stdout or "null")


def streak(days: list[int]) -> tuple[int, int]:
    """(longest, current) runs of consecutive days with >=1 contribution."""
    longest = cur = 0
    for v in days:
        cur = cur + 1 if v > 0 else 0
        longest = max(longest, cur)
    current = 0
    for v in reversed(days):
        if v > 0:
            current += 1
        else:
            break
    return longest, current


def heat_level(v: int, thresholds: list[int]) -> int:
    if v <= 0:
        return 0
    level = 1
    for i, t in enumerate(thresholds, start=1):
        if v >= t:
            level = i
    return min(level, 4)


def main() -> None:
    user = gh("api", "user")
    repos = gh("api", f"users/{LOGIN}/repos?per_page=100&sort=pushed")

    owned = [r for r in repos if not r["fork"]]
    stars = sum(r["stargazers_count"] for r in repos)
    language_bytes: dict[str, int] = {}
    for r in owned:
        for lang, n in (gh("api", f"repos/{LOGIN}/{r['name']}/languages") or {}).items():
            language_bytes[lang] = language_bytes.get(lang, 0) + n
    total_bytes = sum(language_bytes.values()) or 1
    languages = [
        {"name": k, "bytes": v, "share": round(v / total_bytes * 100, 1)}
        for k, v in sorted(language_bytes.items(), key=lambda kv: -kv[1])
    ]

    query = (
        'query { user(login: "%s") { contributionsCollection {'
        ' contributionCalendar { totalContributions'
        ' weeks { contributionDays { date contributionCount } } } } } }' % LOGIN)
    cal = gh("api", "graphql", "-f", "query=" + query)
    calendar = cal["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    weeks = [[d["contributionCount"] for d in w["contributionDays"]]
             for w in calendar["weeks"]]
    flat = [v for w in weeks for v in w]

    # month label -> week index, taken from the first day of each month
    months, seen = [], set()
    for wi, w in enumerate(calendar["weeks"]):
        for d in w["contributionDays"]:
            date = dt.date.fromisoformat(d["date"])
            key = (date.year, date.month)
            if key not in seen and date.day <= 7:
                seen.add(key)
                months.append([wi, date.strftime("%b").upper()])

    values = sorted(v for v in flat if v > 0)
    q = [values[int(len(values) * p)] for p in (0.45, 0.65, 0.85)] if values else [1, 2, 3]
    thresholds = sorted({max(1, int(round(x))) for x in q})

    longest, current = streak(flat[-371:])
    data = {
        "generated": dt.date.today().isoformat(),
        "user": {
            "login": LOGIN,
            "name": user["name"],
            "followers": user["followers"],
            "public_repos": user["public_repos"],
            "created": user["created_at"][:4],
            "site": user["blog"],
        },
        "totals": {
            "stars": stars,
            "repos": len(owned),
            "contributions": calendar["totalContributions"],
            "active_days": sum(1 for v in flat if v > 0),
            "longest_streak": longest,
            "current_streak": current,
            "peak_day": max(flat) if flat else 0,
        },
        "languages": languages,
        "calendar": {
            "start": calendar["weeks"][0]["contributionDays"][0]["date"],
            "end": calendar["weeks"][-1]["contributionDays"][-1]["date"],
            "weeks": weeks,
            "months": months,
            "thresholds": thresholds,
            "levels": [[heat_level(v, thresholds) for v in w] for w in weeks],
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    print("wrote", OUT, OUT.stat().st_size, "bytes")
    print(json.dumps({k: data["totals"][k] for k in data["totals"]}, indent=1))
    print("thresholds", thresholds, "| languages",
          [(l["name"], l["share"]) for l in languages])


if __name__ == "__main__":
    main()
