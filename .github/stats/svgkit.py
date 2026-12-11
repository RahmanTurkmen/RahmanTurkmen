"""Shared toolkit for the profile's SVG assets.

Every piece of text is converted to vector outlines (glyph paths reused via
<use>), so the artwork renders identically on GitHub, which loads README SVGs
as sandboxed images that cannot fetch web fonts.
"""
from __future__ import annotations

import html
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

# repo root = first parent folder that holds README.md
ROOT = next(p for p in Path(__file__).resolve().parents if (p / "README.md").exists())
FONT_DIR = Path(__file__).resolve().parent / "fonts"

# ---------------------------------------------------------------- palette --
# Colours come from rahmanturkmen.com (paper #F4F2ED, ink #0F0F12, electric
# blue #2B35FF). The portfolio is light-only; the dark theme is derived from it.
# Run with THEME=light or THEME=dark; output goes to assets/<theme>/.
import os as _os

THEME = _os.environ.get("THEME", "dark")
_PALETTES = {
    "light": dict(BG="#F4F2ED", SURFACE="#EAE7E0", SURFACE_2="#EFECE6", LINE="#DEDAD0",
                  LINE_2="#D3CEC2", TEXT="#0F0F12", MUTED="#55555C", DIM="#8C8A84",
                  BLUE="#2B35FF", VIOLET="#1E26D6", CYAN="#22C55E", LILAC="#8A90FF",
                  GRID="#0F0F12", GLOW=".10", ON_ACCENT="#FFFFFF",
                  HEAT=["#E4E0D7", "#C3C6FF", "#8A90FF", "#2B35FF", "#1E26D6"],
                  SEG=["#2B35FF", "#0F0F12", "#8A90FF", "#8C8A84", "#1E26D6", "#D3CEC2", "#55555C"]),
    "dark": dict(BG="#0F0F12", SURFACE="#16161A", SURFACE_2="#1B1B20", LINE="#26262C",
                 LINE_2="#34343B", TEXT="#F4F2ED", MUTED="#A9A6A0", DIM="#6E6C68",
                 BLUE="#6B72FF", VIOLET="#2B35FF", CYAN="#22C55E", LILAC="#B5B9FF",
                 GRID="#F4F2ED", GLOW=".16", ON_ACCENT="#FFFFFF",
                 HEAT=["#1D1D22", "#23287A", "#3A43E0", "#6B72FF", "#B5B9FF"],
                 SEG=["#6B72FF", "#F4F2ED", "#B5B9FF", "#8C8A84", "#2B35FF", "#55555C", "#D3CEC2"]),
}
globals().update(_PALETTES[THEME])
MID_TEXT = MUTED
MID_ACCENT = BLUE
HEAD_A = HEAD_B = TEXT
PANEL_RADIUS = 6
AVATAR = ROOT / "scripts" / "avatar.jpg"  # only needed by scripts/build_assets.py (local)


class Font:
    """Outlines text with a static TTF; glyphs are shared through <defs>."""

    def __init__(self, filename: str, key: str):
        self.tt = TTFont(FONT_DIR / filename)
        self.key = key
        self.upem = self.tt["head"].unitsPerEm
        self.cmap = self.tt.getBestCmap()
        self.hmtx = self.tt["hmtx"]
        self.glyphs = self.tt.getGlyphSet()
        self._paths: dict[str, str] = {}

    def glyph_name(self, ch: str) -> str:
        return self.cmap.get(ord(ch), ".notdef")

    def advance(self, ch: str) -> int:
        return self.hmtx[self.glyph_name(ch)][0]

    def path(self, gname: str) -> str:
        if gname not in self._paths:
            pen = SVGPathPen(self.glyphs)
            # flip y so glyphs are drawn in SVG coordinates (1 unit = 1/upem em)
            self.glyphs[gname].draw(TransformPen(pen, (1, 0, 0, -1, 0, 0)))
            self._paths[gname] = pen.getCommands()
        return self._paths[gname]

    def width(self, s: str, size: float, tracking: float = 0) -> float:
        scale = size / self.upem
        return sum(self.advance(c) * scale for c in s) + tracking * max(len(s) - 1, 0)


class Doc:
    """Collects glyph definitions, gradients and CSS for one SVG file."""

    def __init__(self, width: int, height: int, title: str, desc: str = ""):
        self.w, self.h = width, height
        self.title, self.desc = title, desc
        self.defs: list[str] = []
        self.css: list[str] = []
        self.body: list[str] = []
        self._glyph_ids: dict[tuple[str, str], str] = {}

    # ------------------------------------------------------------- text --
    def gid(self, font: Font, gname: str) -> str | None:
        k = (font.key, gname)
        if k not in self._glyph_ids:
            d = font.path(gname)
            if not d:
                self._glyph_ids[k] = ""
            else:
                gid = f"{font.key}{len(self._glyph_ids)}"
                self._glyph_ids[k] = gid
                self.defs.append(f'<path id="{gid}" d="{d}"/>')
        return self._glyph_ids[k] or None

    def text(self, font: Font, s: str, x: float, y: float, size: float, *,
             fill: str = TEXT, anchor: str = "start", tracking: float = 0,
             cls: str = "", per_glyph=None, attrs: str = "") -> tuple[str, float]:
        """Return (svg, width). per_glyph(i, ch, x) -> extra attrs on each glyph group."""
        w = font.width(s, size, tracking)
        if anchor == "middle":
            x -= w / 2
        elif anchor == "end":
            x -= w
        scale = size / font.upem
        parts = []
        cx = x
        for i, ch in enumerate(s):
            gid = self.gid(font, font.glyph_name(ch))
            if gid:
                use = (f'<use href="#{gid}" transform="translate({cx:.2f} {y:.2f}) '
                       f'scale({scale:.5f})"/>')
                if per_glyph:
                    extra = per_glyph(i, ch, cx)
                    parts.append(f"<g {extra}>{use}</g>" if extra else use)
                else:
                    parts.append(use)
            cx += font.advance(ch) * scale + tracking
        c = f' class="{cls}"' if cls else ""
        a = f" {attrs}" if attrs else ""
        return f'<g fill="{fill}"{c}{a}>{"".join(parts)}</g>', w

    def add(self, *chunks: str) -> None:
        self.body.extend(chunks)

    def render(self) -> str:
        style = "\n".join(self.css)
        reduced = ("@media (prefers-reduced-motion: reduce){*{animation:none!important;"
                   "transition:none!important}}")
        desc = f"<desc>{html.escape(self.desc)}</desc>" if self.desc else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
            f'viewBox="0 0 {self.w} {self.h}" role="img" aria-labelledby="t">'
            f'<title id="t">{html.escape(self.title)}</title>{desc}'
            f"<style>{style}{reduced}</style>"
            f'<defs>{"".join(self.defs)}</defs>'
            f'{"".join(self.body)}</svg>\n'
        )

    def save(self, rel: str) -> Path:
        out = ROOT / rel.replace("assets/", f"assets/{THEME}/", 1)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(self.render(), encoding="utf-8")
        return out


# --------------------------------------------------------------- fonts ----
DISPLAY = Font("Syne-ExtraBold.ttf", "d")
DISPLAY_M = Font("Syne-SemiBold.ttf", "m")
MONO = Font("JetBrainsMono-Regular.ttf", "c")
MONO_B = Font("JetBrainsMono-SemiBold.ttf", "k")
SANS = Font("Inter-Regular.ttf", "s")
SANS_B = Font("Inter-SemiBold.ttf", "b")


# ------------------------------------------------------------- helpers ----
def panel(doc: Doc, *, radius: int = 22, glow: bool = True, grid: bool = True,
          uid: str = "p") -> None:
    """Dark rounded card with hairline border, soft glows and a faded grid."""
    w, h = doc.w, doc.h
    radius = min(radius, PANEL_RADIUS)
    doc.defs.append(
        f'<clipPath id="{uid}clip"><rect width="{w}" height="{h}" rx="{radius}"/></clipPath>'
        f'<linearGradient id="{uid}stroke" x1="0" y1="0" x2="1" y2="1">'
        f'<stop offset="0" stop-color="{BLUE}" stop-opacity=".45"/>'
        f'<stop offset=".4" stop-color="{LINE_2}"/>'
        f'<stop offset="1" stop-color="{LINE_2}"/></linearGradient>'
        f'<radialGradient id="{uid}g1"><stop offset="0" stop-color="{BLUE}" stop-opacity="{GLOW}"/>'
        f'<stop offset="1" stop-color="{BLUE}" stop-opacity="0"/></radialGradient>'
        f'<radialGradient id="{uid}g2"><stop offset="0" stop-color="{LILAC}" stop-opacity="{GLOW}"/>'
        f'<stop offset="1" stop-color="{LILAC}" stop-opacity="0"/></radialGradient>'
        f'<pattern id="{uid}grid" width="32" height="32" patternUnits="userSpaceOnUse">'
        f'<path d="M32 0H0V32" fill="none" stroke="{GRID}" stroke-opacity=".05"/></pattern>'
        f'<radialGradient id="{uid}fade" cx=".5" cy=".4" r=".75">'
        f'<stop offset="0" stop-color="#fff"/><stop offset="1" stop-color="#fff" stop-opacity="0"/>'
        f'</radialGradient><mask id="{uid}mask"><rect width="{w}" height="{h}" fill="url(#{uid}fade)"/></mask>'
    )
    doc.css.append(
        f"@keyframes {uid}drift{{0%,100%{{transform:translate(0,0)}}50%{{transform:translate(40px,18px)}}}}"
        f".{uid}drift{{animation:{uid}drift 14s ease-in-out infinite}}"
        f".{uid}drift2{{animation:{uid}drift 18s ease-in-out infinite reverse}}"
    )
    doc.add(f'<g clip-path="url(#{uid}clip)"><rect width="{w}" height="{h}" fill="{BG}"/>')
    if glow:
        doc.add(
            f'<ellipse class="{uid}drift" cx="{w*.12:.0f}" cy="{h*.05:.0f}" rx="{w*.42:.0f}" '
            f'ry="{h*.9:.0f}" fill="url(#{uid}g1)"/>'
            f'<ellipse class="{uid}drift2" cx="{w*.9:.0f}" cy="{h*1.0:.0f}" rx="{w*.42:.0f}" '
            f'ry="{h*.9:.0f}" fill="url(#{uid}g2)"/>'
        )
    if grid:
        doc.add(f'<rect width="{w}" height="{h}" fill="url(#{uid}grid)" mask="url(#{uid}mask)"/>')
    doc.add("</g>")
    doc.add(f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="{radius}" fill="none" '
            f'stroke="url(#{uid}stroke)"/>')


def gradient(doc: Doc, gid: str, stops=None, animate: bool = False, x2: float = 1,
             y2: float = 0, span: float = 1200) -> str:
    stops = stops or [(0, BLUE), (.5, VIOLET), (1, LILAC)]
    s = "".join(f'<stop offset="{o}" stop-color="{c}"/>' for o, c in stops)
    if animate:
        # userSpace gradient that slides sideways and reflects: a slow shimmer
        doc.defs.append(
            f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="0" y1="0" '
            f'x2="{span}" y2="0" spreadMethod="reflect">{s}'
            f'<animateTransform attributeName="gradientTransform" type="translate" '
            f'values="0 0;{span} 0;0 0" dur="12s" repeatCount="indefinite"/></linearGradient>')
    else:
        doc.defs.append(f'<linearGradient id="{gid}" x1="0" y1="0" x2="{x2}" y2="{y2}">{s}</linearGradient>')
    return f"url(#{gid})"


def chip(doc: Doc, label: str, x: float, y: float, *, size: float = 15,
         color: str = MUTED, border: str = LINE_2, fill: str = SURFACE_2) -> float:
    """Small rounded tag with mono label; returns its width."""
    tw = MONO.width(label, size, 0.4)
    padx, h = 13, size * 2.0
    w = tw + padx * 2
    doc.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{h/2:.1f}" '
            f'fill="{fill}" stroke="{border}"/>')
    t, _ = doc.text(MONO, label, x + padx, y + h / 2 + size * 0.36, size, fill=color, tracking=0.4)
    doc.add(t)
    return w


def wrap(font: Font, text: str, size: float, max_w: float) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for wd in words:
        trial = f"{cur} {wd}".strip()
        if font.width(trial, size) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def avatar(doc: Doc, cx: float, cy: float, r: float, uid: str = "av") -> None:
    """GitHub profile photo, embedded (README images cannot load external files)."""
    import base64
    data = base64.b64encode(AVATAR.read_bytes()).decode()
    doc.defs.append(f'<clipPath id="{uid}"><circle cx="{cx}" cy="{cy}" r="{r}"/></clipPath>')
    doc.add(f'<image href="data:image/jpeg;base64,{data}" x="{cx-r}" y="{cy-r}" width="{2*r}" '
            f'height="{2*r}" clip-path="url(#{uid})" preserveAspectRatio="xMidYMid slice"/>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{LINE_2}"/>')
