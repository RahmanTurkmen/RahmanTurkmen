"""Generates the GitHub activity dashboard from GitHub's GraphQL API.

    GITHUB_TOKEN=... python scripts/generate_stats.py [username]

Writes assets/stats/{overview,languages,activity}.svg. Everything shown comes
straight from the API: no third-party stats service, nothing estimated.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone

from svgkit import (HEAT, SEG, GRID, BLUE, CYAN, DIM, DISPLAY, LILAC, LINE, LINE_2, MONO, MONO_B, MUTED,
                    SANS_B, SURFACE_2, TEXT, VIOLET, Doc, gradient, panel)

USER = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("PROFILE_USER", "RahmanTurkmen")
EASE = "cubic-bezier(.16,1,.3,1)"

QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalPullRequestReviewContributions
      totalIssueContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount weekday } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      totalCount
      nodes {
        name
        stargazerCount
        languages(first: 12, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
  }
}
"""


def fetch() -> dict:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token:
        sys.exit("Set GITHUB_TOKEN (any token with public read access).")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": USER}}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "profile-stats-generator"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        payload = json.load(r)
    if payload.get("errors"):
        sys.exit(f"GraphQL error: {payload['errors']}")
    return payload["data"]["user"]


def fmt(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def streaks(days: list[dict]) -> tuple[int, int]:
    counts = [d["contributionCount"] for d in days]
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    # current streak: today may still be empty, so start from yesterday in that case
    i = len(counts) - 1
    if i >= 0 and counts[i] == 0:
        i -= 1
    cur = 0
    while i >= 0 and counts[i]:
        cur += 1
        i -= 1
    return cur, longest




def common_css(doc: Doc) -> None:
    doc.css.append(f"@keyframes up{{from{{opacity:0;transform:translateY(14px)}}to{{opacity:1;transform:none}}}}"
                   f".up{{animation:up .9s {EASE} backwards}}")


def label(doc: Doc, text: str, x: float, y: float, anchor: str = "start", color=MUTED) -> None:
    t, _ = doc.text(MONO, text, x, y, 13, fill=color, anchor=anchor, tracking=2.2)
    doc.add(t)


# ------------------------------------------------------------- overview --
def overview(u: dict, cur: int, longest: int) -> None:
    cc = u["contributionsCollection"]
    doc = Doc(1200, 300, "GitHub overview for the last 12 months",
              "Contributions, commits, pull requests, public repositories and streaks.")
    panel(doc, uid="o", radius=22)
    common_css(doc)
    label(doc, "OVERVIEW  ·  LAST 12 MONTHS", 56, 64)
    metrics = [
        (cc["contributionCalendar"]["totalContributions"], "CONTRIBUTIONS"),
        (cc["totalCommitContributions"], "COMMITS"),
        (cc["totalPullRequestContributions"], "PULL REQUESTS"),
        (u["repositories"]["totalCount"], "PUBLIC REPOS"),
    ]
    tile_w = 172
    for i, (val, name) in enumerate(metrics):
        x = 56 + i * (tile_w + 14)
        doc.add(f'<g class="up" style="animation-delay:{.1 + i*.1:.1f}s">'
                f'<rect x="{x}" y="96" width="{tile_w}" height="150" rx="4" fill="{SURFACE_2}" '
                f'stroke="{LINE}"/>'
                f'<rect x="{x+20}" y="116" width="22" height="3" rx="1.5" fill="{SEG[i % 4]}"/>')
        t, _ = doc.text(DISPLAY, fmt(val), x + 20, 190, 48, fill=TEXT, tracking=-1)
        doc.add(t)
        t, _ = doc.text(MONO, name, x + 20, 224, 12, fill=MUTED, tracking=1.8)
        doc.add(t, "</g>")

    # streak ring
    cx, cy, r = 1002, 166, 78
    circ = 2 * 3.14159 * r
    frac = cur / longest if longest else 0
    gradient(doc, "ring", [(0, BLUE), (1, VIOLET)], x2=1, y2=1)
    doc.css.append(f"@keyframes draw{{from{{stroke-dashoffset:{circ:.1f}}}}}"
                   f".ring{{animation:draw 1.8s {EASE} .4s backwards}}")
    doc.add(f'<line x1="842" y1="96" x2="842" y2="246" stroke="{LINE}"/>')
    doc.add(f'<g class="up" style="animation-delay:.3s">'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{LINE_2}" stroke-width="8"/>'
            f'<circle class="ring" cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="url(#ring)" '
            f'stroke-width="8" stroke-linecap="round" stroke-dasharray="{circ:.1f}" '
            f'stroke-dashoffset="{circ*(1-max(frac, .02)):.1f}" transform="rotate(-90 {cx} {cy})"/>')
    t, _ = doc.text(DISPLAY, str(cur), cx, cy + 14, 48, fill=TEXT, anchor="middle", tracking=-1)
    doc.add(t)
    t, _ = doc.text(MONO, "DAY STREAK", cx, cy + 40, 11, fill=MUTED, anchor="middle", tracking=1.8)
    doc.add(t, "</g>")
    label(doc, "CURRENT STREAK", cx, 64, anchor="middle")
    t, _ = doc.text(MONO, f"LONGEST  {longest} DAYS", cx, 274, 12, fill=DIM, anchor="middle", tracking=1.8)
    doc.add(t)
    doc.save("assets/stats/overview.svg")


# ------------------------------------------------------------ languages --
def languages(u: dict) -> None:
    totals: dict[str, int] = {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            totals[e["node"]["name"]] = totals.get(e["node"]["name"], 0) + e["size"]
    ranked = sorted(totals.items(), key=lambda kv: -kv[1])
    top, rest = ranked[:6], ranked[6:]
    if rest:
        top.append(("Other", sum(v for _, v in rest)))
    total = sum(v for _, v in top) or 1
    rows = (len(top) + 2) // 3
    doc = Doc(1200, 170 + rows * 40, "Languages across public repositories",
              "Share of code by language, measured in bytes by GitHub Linguist.")
    panel(doc, uid="l", radius=22)
    common_css(doc)
    label(doc, "LANGUAGES  ·  SHARE OF CODE IN PUBLIC REPOS", 56, 64)
    x0, w, y = 56, 1088, 92
    doc.defs.append(f'<clipPath id="lb"><rect x="{x0}" y="{y}" width="{w}" height="14" rx="7"/></clipPath>')
    doc.css.append(f"@keyframes grow{{from{{transform:scaleX(0)}}}}"
                   f".seg{{transform-box:fill-box;transform-origin:left;animation:grow 1.2s {EASE} backwards}}")
    doc.add(f'<rect x="{x0}" y="{y}" width="{w}" height="14" rx="7" fill="{LINE}"/><g clip-path="url(#lb)">')
    x = x0
    for i, (name, v) in enumerate(top):
        sw = w * v / total
        doc.add(f'<rect class="seg" style="animation-delay:{.2 + i*.12:.2f}s" x="{x:.2f}" y="{y}" '
                f'width="{max(sw - 2, 1):.2f}" height="14" fill="{SEG[i % len(SEG)]}"/>')
        x += sw
    doc.add("</g>")
    col_w = w / 3
    for i, (name, v) in enumerate(top):
        cx = x0 + (i % 3) * col_w
        cy = 150 + (i // 3) * 40
        doc.add(f'<g class="up" style="animation-delay:{.5 + i*.08:.2f}s">'
                f'<rect x="{cx:.0f}" y="{cy-11}" width="12" height="12" rx="3" fill="{SEG[i % len(SEG)]}"/>')
        t, _ = doc.text(SANS_B, name, cx + 24, cy, 17, fill=TEXT)
        doc.add(t)
        t, _ = doc.text(MONO, f"{100*v/total:.1f}%", cx + col_w - 40, cy, 15, fill=MUTED, anchor="end")
        doc.add(t, "</g>")
    doc.save("assets/stats/languages.svg")


# ------------------------------------------------------------- activity --
def activity(u: dict) -> None:
    cal = u["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"]
    cell, gap = 16, 4
    step = cell + gap
    grid_w = len(weeks) * step - gap
    x0 = (1200 - grid_w) / 2
    y0 = 104
    doc = Doc(1200, y0 + 7 * step + 74, "Contribution calendar for the last 12 months",
              f"{cal['totalContributions']} contributions in the last year.")
    panel(doc, uid="a", radius=22)
    common_css(doc)
    label(doc, "CONTRIBUTIONS  ·  LAST 12 MONTHS", x0, 64)
    t, _ = doc.text(MONO_B, f"{fmt(cal['totalContributions'])} TOTAL", x0 + grid_w, 64, 13,
                    fill=TEXT, anchor="end", tracking=2.2)
    doc.add(t)
    counts = sorted(d["contributionCount"] for w in weeks for d in w["contributionDays"]
                    if d["contributionCount"])
    def q(p):
        return counts[min(int(len(counts) * p), len(counts) - 1)] if counts else 1
    th = [q(.25), q(.5), q(.75)]
    levels = HEAT

    def level(c):
        if not c:
            return 0
        return 1 + sum(c > t for t in th)

    doc.css.append(f"@keyframes cell{{from{{opacity:0;transform:scale(.4)}}to{{opacity:1;transform:none}}}}"
                   f".c{{transform-box:fill-box;transform-origin:center;animation:cell .6s {EASE} backwards}}")
    months_seen = set()
    for wi, w in enumerate(weeks):
        x = x0 + wi * step
        for d in w["contributionDays"]:
            y = y0 + d["weekday"] * step
            lv = level(d["contributionCount"])
            doc.add(f'<rect class="c" style="animation-delay:{wi*0.022 + d["weekday"]*0.01:.3f}s" '
                    f'x="{x:.1f}" y="{y}" width="{cell}" height="{cell}" rx="4" fill="{levels[lv]}"/>')
        first = date.fromisoformat(w["contributionDays"][0]["date"])
        key = (first.year, first.month)
        if first.day <= 7 and key not in months_seen and wi < len(weeks) - 2:
            months_seen.add(key)
            t, _ = doc.text(MONO, first.strftime("%b").upper(), x, y0 - 12, 11, fill=DIM, tracking=1.2)
            doc.add(t)
    # sweeping highlight
    doc.defs.append(f'<linearGradient id="sw" x1="0" x2="1"><stop offset="0" stop-color="{GRID}" stop-opacity="0"/>'
                    f'<stop offset=".5" stop-color="{GRID}" stop-opacity=".07"/>'
                    f'<stop offset="1" stop-color="{GRID}" stop-opacity="0"/></linearGradient>')
    doc.add(f'<rect x="{x0-60:.0f}" y="{y0-4}" width="60" height="{7*step+4}" fill="url(#sw)">'
            f'<animate attributeName="x" values="{x0-60:.0f};{x0+grid_w:.0f}" dur="5s" begin="1.6s" '
            f'repeatCount="indefinite"/></rect>')
    # legend + footer
    ly = y0 + 7 * step + 36
    updated = datetime.now(timezone.utc).strftime("%d %b %Y").upper()
    t, _ = doc.text(MONO, f"UPDATED {updated}", x0, ly + 1, 12, fill=DIM, tracking=1.8)
    doc.add(t)
    lx = x0 + grid_w - 5 * step - 50
    t, _ = doc.text(MONO, "LESS", lx - 10, ly + 1, 11, fill=DIM, anchor="end", tracking=1.5)
    doc.add(t)
    for i, c in enumerate(levels):
        doc.add(f'<rect x="{lx + i*step:.1f}" y="{ly-11}" width="{cell-2}" height="{cell-2}" rx="3.5" fill="{c}"/>')
    t, _ = doc.text(MONO, "MORE", lx + 5 * step + 6, ly + 1, 11, fill=DIM, tracking=1.5)
    doc.add(t)
    doc.save("assets/stats/activity.svg")


def main() -> None:
    u = fetch()
    days = [d for w in u["contributionsCollection"]["contributionCalendar"]["weeks"]
            for d in w["contributionDays"]]
    cur, longest = streaks(days)
    overview(u, cur, longest)
    languages(u)
    activity(u)
    cc = u["contributionsCollection"]
    print(f"{USER}: {cc['contributionCalendar']['totalContributions']} contributions, "
          f"streak {cur}/{longest}, {u['repositories']['totalCount']} public repos")


if __name__ == "__main__":
    main()
