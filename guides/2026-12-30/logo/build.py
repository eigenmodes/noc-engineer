#!/usr/bin/env python3
"""NetClass logo: one source for every file in this folder.

  python3 build.py            # SVGs, PNGs, GIF and MP4 (needs rsvg-convert and ffmpeg)
  python3 build.py --svg      # SVGs only

The mark is an N built from bars, like books on a shelf, whose diagonal is a prism: the gray bars on the left are
the raw addresses, the prism turns gray into color, the colored bars on the right are the classes. The animation:
light runs the way an N is written, up the left stem, down the prism and up the right stem, gray before the
prism and colored after it. The wordmark is Inter Display SemiBold
(SIL Open Font License), converted to paths so the files need no font.
"""
from __future__ import annotations

import math
import shutil
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
FONT = Path("/usr/share/fonts/opentype/inter/InterDisplay-SemiBold.otf")

PALETTE = {
    "light": dict(stem=["#475569", "#64748B", "#94A3B8"], gray="#94A3B8", glass="#FFFFFF",
                  cls=["#2563EB", "#0EA5E9", "#14B8A6"], glow="#FFFFFF", net="#334155", klass="#2563EB", bg=None),
    "dark": dict(stem=["#CBD5E1", "#94A3B8", "#64748B"], gray="#94A3B8", glass="#FFFFFF",
                 cls=["#3B82F6", "#38BDF8", "#2DD4BF"], glow="#FFFFFF", net="#F1F5F9", klass="#60A5FA", bg="#0B1A33"),
}

# ---- the mark, in a 100 x 100 box -------------------------------------------------------------------------
# An N whose diagonal is a prism: gray bars (the raw addresses) on the left, the prism turns gray into color,
# the classes come out as colored bars on the right. The light runs the way an N is written: up the left
# stem, down the prism, up the right stem, gray before the prism and colored after it.
W, TOP, BOT = 7, 10, 90
LEFT = [10, 19, 28]
RIGHT = [65, 74, 83]
PRISM = (36, 53, 12)                    # x of its left edge at the top, at the bottom; width
CYCLE = 3.2                             # seconds
SEG = 18                                # height of the moving light
RISE = BOT - TOP - SEG
STAGGER = 0.03                          # share of the cycle between neighbouring bars
WINDOWS = {"left": (0.0, 0.30), "prism": (0.30, 0.55), "right": (0.55, 0.85)}
GLOW = 0.75                             # peak opacity of the light


def prism_x(y: float) -> float:
    xt, xb, _ = PRISM
    return xt + (xb - xt) * (y - TOP) / (BOT - TOP)


def prism_poly(y0: float, y1: float) -> str:
    bw = PRISM[2]
    return f"{prism_x(y0):.2f},{y0:.2f} {prism_x(y0) + bw:.2f},{y0:.2f} {prism_x(y1) + bw:.2f},{y1:.2f} {prism_x(y1):.2f},{y1:.2f}"


def mark_static(p: dict) -> str:
    c1, c2, c3 = p["cls"]
    s = [f'<defs><linearGradient id="nc-prism" gradientUnits="userSpaceOnUse" x1="0" y1="{TOP}" x2="0" y2="{BOT}">'
         f'<stop offset="0" stop-color="{p["gray"]}"/><stop offset=".5" stop-color="{c1}"/>'
         f'<stop offset=".78" stop-color="{c2}"/><stop offset="1" stop-color="{c3}"/></linearGradient></defs>']
    for x, c in zip(LEFT, p["stem"]):
        s.append(f'<rect x="{x}" y="{TOP}" width="{W}" height="{BOT - TOP}" rx="1.5" fill="{c}"/>')
    s.append(f'<polygon points="{prism_poly(TOP, BOT)}" fill="url(#nc-prism)"/>')
    # a facet: the glass edge of the prism
    s.append(f'<line x1="{prism_x(TOP) + 3:.2f}" y1="{TOP + 4}" x2="{prism_x(BOT) + 3:.2f}" y2="{BOT - 4}" '
             f'stroke="{p["glass"]}" stroke-width="1.2" stroke-linecap="round" opacity=".55"/>')
    for x, c in zip(RIGHT, p["cls"]):
        s.append(f'<rect x="{x}" y="{TOP}" width="{W}" height="{BOT - TOP}" rx="1.5" fill="{c}"/>')
    return "\n".join(s)


def tri(k: float) -> float:
    """Opacity over a window: 0 -> GLOW -> 0, linear like the CSS keyframes."""
    return GLOW * (1 - abs(2 * k - 1)) if 0 <= k <= 1 else 0.0


def window(ph: float, name: str, j: int = 0) -> float | None:
    a, b = WINDOWS[name]
    a, b = a + j * STAGGER, b + j * STAGGER
    return (ph - a) / (b - a) if a <= ph <= b else None


def mark_frame(p: dict, t: float) -> str:
    """The animation at time t, drawn as a still (for GIF and MP4); same motion as mark_animated."""
    ph = (t / CYCLE) % 1.0
    s = [mark_static(p)]
    for side, xs in (("left", LEFT), ("right", RIGHT)):
        for j, x in enumerate(xs):
            k = window(ph, side, j)
            if k is not None and tri(k) > 0.01:
                y = BOT - SEG - RISE * k
                s.append(f'<rect x="{x}" y="{y:.2f}" width="{W}" height="{SEG}" rx="1.5" fill="{p["glow"]}" opacity="{tri(k):.3f}"/>')
    k = window(ph, "prism")
    if k is not None and tri(k) > 0.01:
        y = TOP + RISE * k
        s.append(f'<polygon points="{prism_poly(y, y + SEG)}" fill="{p["glow"]}" opacity="{tri(k):.3f}"/>')
    return "\n".join(s)


def mark_animated(p: dict) -> str:
    """The same motion in CSS, so the SVG moves by itself (README, browsers, slides)."""
    def keys(name: str, a: float, b: float, end: str) -> str:
        m = (a + b) / 2
        return (f"@keyframes {name}{{0%{{transform:translate(0,0);opacity:0}}"
                + (f"{a * 100:.1f}%{{transform:translate(0,0);opacity:0}}" if a > 0 else "")
                + f"{m * 100:.1f}%{{opacity:{GLOW}}}{b * 100:.1f}%{{transform:{end};opacity:0}}"
                + f"100%{{transform:{end};opacity:0}}}}")
    dx = prism_x(TOP + RISE) - prism_x(TOP)
    css = "".join([
        f".nc-l,.nc-p,.nc-r{{animation-duration:{CYCLE}s;animation-iteration-count:infinite;animation-timing-function:linear;opacity:0}}",
        ".nc-l{animation-name:nc-l}.nc-p{animation-name:nc-p}.nc-r{animation-name:nc-r}",
        keys("nc-l", *WINDOWS["left"], f"translate(0,-{RISE}px)"),
        keys("nc-p", *WINDOWS["prism"], f"translate({dx:.2f}px,{RISE}px)"),
        keys("nc-r", *WINDOWS["right"], f"translate(0,-{RISE}px)"),
        "@media (prefers-reduced-motion:reduce){.nc-l,.nc-p,.nc-r{animation:none;opacity:0}}",
    ])
    s = [f"<style>{css}</style>", mark_static(p)]
    for cls, xs in (("nc-l", LEFT), ("nc-r", RIGHT)):
        for j, x in enumerate(xs):
            s.append(f'<rect class="{cls}" style="animation-delay:{j * STAGGER * CYCLE:.3f}s" x="{x}" y="{BOT - SEG}" '
                     f'width="{W}" height="{SEG}" rx="1.5" fill="{p["glow"]}"/>')
    s.append(f'<polygon class="nc-p" points="{prism_poly(TOP, TOP + SEG)}" fill="{p["glow"]}"/>')
    return "\n".join(s)


# ---- the wordmark, as paths -------------------------------------------------------------------------------
def kerning(font: TTFont) -> dict[tuple[str, str], int]:
    """Pair kerning from GPOS (PairPos formats 1 and 2), enough for one word."""
    out: dict[tuple[str, str], int] = {}
    if "GPOS" not in font:
        return out
    gpos = font["GPOS"].table
    for lookup in gpos.LookupList.Lookup:
        subs = lookup.SubTable
        if lookup.LookupType == 9:
            subs = [s.ExtSubTable for s in subs]
        elif lookup.LookupType != 2:
            continue
        for st in subs:
            if getattr(st, "LookupType", 2) != 2:
                continue
            cov = st.Coverage.glyphs
            if st.Format == 1:
                for g1, ps in zip(cov, st.PairSet):
                    for rec in ps.PairValueRecord:
                        v = getattr(rec.Value1, "XAdvance", 0) if rec.Value1 else 0
                        if v:
                            out.setdefault((g1, rec.SecondGlyph), v)
            elif st.Format == 2:
                c1, c2 = st.ClassDef1.classDefs, st.ClassDef2.classDefs
                for g1 in cov:
                    row = st.Class1Record[c1.get(g1, 0)]
                    for g2 in font.getGlyphOrder():
                        rec = row.Class2Record[c2.get(g2, 0)]
                        v = getattr(rec.Value1, "XAdvance", 0) if rec.Value1 else 0
                        if v:
                            out.setdefault((g1, g2), v)
    return out


@lru_cache(maxsize=1)
def font_data():
    font = TTFont(FONT)
    return font, font.getGlyphSet(), font.getBestCmap(), font["hmtx"], kerning(font)


@lru_cache(maxsize=None)
def word_paths(parts: tuple[tuple[str, str], ...], size: float, x: float, baseline: float) -> tuple[str, float]:
    """((text, color), ...) -> SVG paths and the width they take."""
    font, gs, cmap, hmtx, kern = font_data()
    scale = size / font["head"].unitsPerEm
    text = "".join(t for t, _ in parts)
    names = [cmap[ord(ch)] for ch in text]
    colors = [c for t, c in parts for _ in t]
    out, pen_x = [], 0.0
    for i, (g, c) in enumerate(zip(names, colors)):
        pen = SVGPathPen(gs)
        gs[g].draw(TransformPen(pen, (scale, 0, 0, -scale, x + pen_x * scale, baseline)))
        d = pen.getCommands()
        if d:
            out.append(f'<path d="{d}" fill="{c}"/>')
        pen_x += hmtx[g][0] + (kern.get((g, names[i + 1]), 0) if i + 1 < len(names) else 0)
    return "\n".join(out), pen_x * scale


# ---- files -----------------------------------------------------------------------------------------------
def svg(w: float, h: float, body: str, bg: str | None = None, title: str = "NetClass") -> str:
    back = f'<rect width="{w}" height="{h}" fill="{bg}"/>' if bg else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img">'
            f"<title>{title}</title>{back}\n{body}\n</svg>\n")


def mark_at(inner: str, x: float, y: float, size: float) -> str:
    return f'<g transform="translate({x},{y}) scale({size / 100})">\n{inner}\n</g>'


def horizontal(p: dict, inner: str, bg: str | None) -> str:
    h = 160
    words, ww = word_paths((("Net", p["net"]), ("Class", p["klass"])), 74, 176, 107)
    return svg(176 + ww + 36, h, mark_at(inner, 20, 10, 140) + "\n" + words, bg)


def stacked(p: dict, inner: str, bg: str | None) -> str:
    words, ww = word_paths((("Net", p["net"]), ("Class", p["klass"])), 56, 0, 0)
    w = max(220, ww + 60)
    words, _ = word_paths((("Net", p["net"]), ("Class", p["klass"])), 56, (w - ww) / 2, 262)
    return svg(w, 300, mark_at(inner, (w - 190) / 2, 10, 190) + "\n" + words, bg)


def icon(inner: str, bg: str | None, rounded: bool = False) -> str:
    back = ""
    if bg and rounded:
        back = f'<rect width="512" height="512" rx="112" fill="{bg}"/>'
        bg = None
    return svg(512, 512, back + mark_at(inner, 56, 56, 400), bg)


def build_svgs() -> dict[str, str]:
    L, D = PALETTE["light"], PALETTE["dark"]
    files = {
        "netclass-logo-light.svg": horizontal(L, mark_static(L), None),
        "netclass-logo-dark.svg": horizontal(D, mark_static(D), D["bg"]),
        "netclass-logo-stacked-light.svg": stacked(L, mark_static(L), None),
        "netclass-logo-stacked-dark.svg": stacked(D, mark_static(D), D["bg"]),
        "netclass-icon.svg": icon(mark_static(L), None),
        "netclass-icon-app.svg": icon(mark_static(D), D["bg"], rounded=True),
        "netclass-logo-animated-light.svg": horizontal(L, mark_animated(L), None),
        "netclass-logo-animated-dark.svg": horizontal(D, mark_animated(D), D["bg"]),
        "netclass-icon-animated.svg": icon(mark_animated(D), D["bg"], rounded=True),
    }
    for name, text in files.items():
        (HERE / name).write_text(text, encoding="utf-8")
    return files


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True, capture_output=True)


def build_raster() -> None:
    for name, width in [("netclass-logo-light", 2000), ("netclass-logo-dark", 2000),
                        ("netclass-logo-stacked-light", 1200), ("netclass-logo-stacked-dark", 1200),
                        ("netclass-icon", 1024), ("netclass-icon-app", 1024)]:
        run(["rsvg-convert", "-w", str(width), "-o", str(HERE / f"{name}.png"), str(HERE / f"{name}.svg")])
    # Animation frames from the same state_at as the CSS, then GIF (palette) and MP4.
    D, L = PALETTE["dark"], PALETTE["light"]
    fps = 30
    n = int(CYCLE * fps)
    for variant, p, bg in [("dark", D, D["bg"]), ("light", L, "#FFFFFF")]:
        with tempfile.TemporaryDirectory() as tmp:
            for i in range(n):
                f = Path(tmp) / f"f{i:04d}.svg"
                f.write_text(horizontal(p, mark_frame(p, i / fps), bg), encoding="utf-8")
                run(["rsvg-convert", "-w", "960", "-o", str(Path(tmp) / f"f{i:04d}.png"), str(f)])
            frames = str(Path(tmp) / "f%04d.png")
            gif = HERE / f"netclass-logo-animated-{variant}.gif"
            run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", frames, "-vf",
                 "split[a][b];[a]palettegen=max_colors=256:stats_mode=full[p];[b][p]paletteuse=dither=sierra2_4a",
                 "-loop", "0", str(gif)])
            if variant == "dark":
                run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", frames, "-vf",
                     "pad=ceil(iw/2)*2:ceil(ih/2)*2,format=yuv420p,loop=2:size=" + str(n),
                     "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", str(HERE / "netclass-logo-animated.mp4")])


if __name__ == "__main__":
    build_svgs()
    if "--svg" not in sys.argv:
        if not (shutil.which("rsvg-convert") and shutil.which("ffmpeg")):
            sys.exit("rsvg-convert and ffmpeg are needed for PNG/GIF/MP4 (or run with --svg)")
        build_raster()
    print("\n".join(sorted(p.name for p in HERE.iterdir() if p.name != "build.py")))
