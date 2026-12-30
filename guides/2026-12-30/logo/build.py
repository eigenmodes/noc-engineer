#!/usr/bin/env python3
"""NetClass logo: one source for every file in this folder.

  python3 build.py            # SVGs, PNGs, GIF and MP4 (needs rsvg-convert and ffmpeg)
  python3 build.py --svg      # SVGs only

The mark is an N built from bars, like books on a shelf: the left stem is the raw address space (grays), the
diagonal is the classifier, the right stem is the classes (three colors). The animation: addresses (small amber
squares) travel down the diagonal and the class they land in lights up. The wordmark is Inter Display SemiBold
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
    "light": dict(stem=["#475569", "#64748B", "#94A3B8"], diag=["#1E3A5F", "#7FA8C9"],
                  cls=["#2563EB", "#0EA5E9", "#14B8A6"], packet="#F59E0B", flash="#FFFFFF",
                  net="#334155", klass="#2563EB", bg=None),
    "dark": dict(stem=["#CBD5E1", "#94A3B8", "#64748B"], diag=["#E2E8F0", "#5B86AB"],
                 cls=["#3B82F6", "#38BDF8", "#2DD4BF"], packet="#FBBF24", flash="#FFFFFF",
                 net="#F1F5F9", klass="#60A5FA", bg="#0B1A33"),
}

# ---- the mark, in a 100 x 100 box -------------------------------------------------------------------------
W, GAP, TOP, BOT = 7, 2, 10, 90
LEFT = [10, 19, 28]
RIGHT = [65, 74, 83]
DIAG = [(36, 56, 9.5), (47, 67, 4.5)]   # (x at the top, x at the bottom, width) of each band: a bold stroke and a thin one
CYCLE = 3.6                             # seconds
PACKETS = 3
TRAVEL = 0.42                           # share of the cycle a packet spends on the diagonal
FLASH = 0.22                            # share of the cycle the class stays lit after a packet lands


def mark_static(p: dict) -> str:
    s = []
    for (xt, xb, bw), c in zip(DIAG, p["diag"]):
        s.append(f'<polygon points="{xt},{TOP} {xt + bw},{TOP} {xb + bw},{BOT} {xb},{BOT}" fill="{c}"/>')
    for x, c in zip(LEFT, p["stem"]):
        s.append(f'<rect x="{x}" y="{TOP}" width="{W}" height="{BOT - TOP}" rx="1.5" fill="{c}"/>')
    for x, c in zip(RIGHT, p["cls"]):
        s.append(f'<rect x="{x}" y="{TOP}" width="{W}" height="{BOT - TOP}" rx="1.5" fill="{c}"/>')
    return "\n".join(s)


def packet_xy(u: float) -> tuple[float, float]:
    """Position along the centre line of the first diagonal band, u from 0 (top) to 1 (bottom)."""
    xt, xb, bw = DIAG[0]
    y = TOP + 5 + (BOT - TOP - 16) * u
    return xt + bw / 2 + (xb - xt) * (y - TOP) / (BOT - TOP), y


def ease(u: float) -> float:
    return u * u * (3 - 2 * u)


def state_at(t: float):
    """Packets (x, y, opacity) and the light on each class at time t; used for GIF/MP4 frames."""
    packets, flash = [], [0.0] * PACKETS
    for i in range(PACKETS):
        ph = ((t / CYCLE) - i / PACKETS) % 1.0
        if ph < TRAVEL:
            u = ease(ph / TRAVEL)
            op = min(1.0, ph / 0.05) * (1.0 if u < 0.9 else max(0.0, (1 - u) / 0.1))
            x, y = packet_xy(u)
            packets.append((x, y, op))
        elif ph < TRAVEL + FLASH:
            k = (ph - TRAVEL) / FLASH
            flash[i] = math.sin(math.pi * k) * 0.55
    return packets, flash


def mark_frame(p: dict, t: float) -> str:
    packets, flash = state_at(t)
    s = [mark_static(p)]
    for x, a in zip(RIGHT, flash):
        if a > 0.01:
            s.append(f'<rect x="{x}" y="{TOP}" width="{W}" height="{BOT - TOP}" rx="1.5" fill="{p["flash"]}" opacity="{a:.3f}"/>')
    for x, y, op in packets:
        if op > 0.01:
            s.append(f'<rect x="{x - 3.5:.2f}" y="{y - 3.5:.2f}" width="7" height="7" rx="1.5" fill="{p["packet"]}" opacity="{op:.3f}"/>')
    return "\n".join(s)


def mark_animated(p: dict) -> str:
    """The same motion as state_at, in CSS, so the SVG moves by itself (README, browsers, slides)."""
    x0, y0 = packet_xy(0)
    x1, y1 = packet_xy(1)
    dx, dy = x1 - x0, y1 - y0
    tr, fl = TRAVEL * 100, (TRAVEL + FLASH) * 100
    css = f"""
.nc-p{{animation:nc-move {CYCLE}s linear infinite;opacity:0}}
.nc-f{{animation:nc-flash {CYCLE}s linear infinite;opacity:0}}
@keyframes nc-move{{0%{{transform:translate(0,0);opacity:0;animation-timing-function:ease-in-out}}
{tr * 0.12:.1f}%{{opacity:1}}{tr * 0.85:.1f}%{{opacity:1}}{tr:.1f}%{{transform:translate({dx}px,{dy}px);opacity:0}}100%{{transform:translate({dx}px,{dy}px);opacity:0}}}}
@keyframes nc-flash{{0%,{tr:.1f}%{{opacity:0}}{(tr + fl) / 2:.1f}%{{opacity:.55}}{fl:.1f}%,100%{{opacity:0}}}}
@media (prefers-reduced-motion:reduce){{.nc-p,.nc-f{{animation:none;opacity:0}}}}"""
    s = [f"<style>{css}</style>", mark_static(p)]
    for i, x in enumerate(RIGHT):
        d = -CYCLE + i * CYCLE / PACKETS
        s.append(f'<rect class="nc-f" style="animation-delay:{d:.2f}s" x="{x}" y="{TOP}" width="{W}" height="{BOT - TOP}" rx="1.5" fill="{p["flash"]}"/>')
    for i in range(PACKETS):
        d = -CYCLE + i * CYCLE / PACKETS
        s.append(f'<rect class="nc-p" style="animation-delay:{d:.2f}s" x="{x0 - 3.5:.2f}" y="{y0 - 3.5:.2f}" width="7" height="7" rx="1.5" fill="{p["packet"]}"/>')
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
                 "split[a][b];[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=none",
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
