# Renders the Slides deck (project/) to PDF (vector text) and PPTX (one image per slide + speaker notes).
# Fonts: the deck uses Google Fonts; offline we substitute local Hebrew-capable faces.
import json, re, pathlib, sys
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parents[1]
P = ROOT / 'project'
OUT = ROOT / 'export'
OUT.mkdir(exist_ok=True)
BLOBS = {'/_blob/ba9149727fcb38bd9210e8bd6926c176': (ROOT / 'assets/rafiki-logo.png').as_uri()}
deck = json.loads((P / 'deck.json').read_text())
for m in re.finditer(r'/_blob/[0-9a-f]{32}', (P / 'slides/map.html').read_text()):
    BLOBS[m.group(0)] = (ROOT / 'assets/arch-map-he.png').as_uri()
css = (P / 'deck.css').read_text()
FONT_FIX = """
* { animation: none !important; transition: none !important; }
body, p, h1, h2, h3, div { font-family: 'Liberation Sans', 'DejaVu Sans', sans-serif; }
h1, h2, h3, .num, .sn, .st, .loopt, .tlt, .nn, .tdn, .tdt, .lr .n, .band, .cover .cs { font-family: 'FreeSerif', 'Liberation Serif', serif !important; }
.k, .t, .codeline { font-family: 'Liberation Mono', monospace !important; }
"""
BASE = """* { margin: 0 } body { font: 32px/1.2 sans-serif; background:#fff }
body > section { width: 1920px !important; height: 1080px !important; overflow: hidden !important; box-sizing: border-box !important; position: relative; isolation: isolate; break-after: page; page-break-after: always }
aside { display: none !important }
h1 { font-size: 96px; font-weight: 600 } h2 { font-size: 64px; font-weight: 600 } h3 { font-size: 44px; font-weight: 600 }
x-shape, x-icon { display: block } x-shape[kind=ellipse] { border-radius: 50% }
@page { size: 1920px 1080px; margin: 0 }"""
sections, notes = [], []
for sid in deck['order']:
    h = (P / f'slides/{sid}.html').read_text()
    for k, v in BLOBS.items(): h = h.replace(k, v)
    m = re.search(r'<aside>(.*?)</aside>', h, re.S)
    notes.append(m.group(1).replace('‫', '').replace('‬', '') if m else '')
    sections.append(h)
html = f"<!doctype html><html><head><meta charset='utf-8'><style>{BASE}</style><style>{css}</style><style>{FONT_FIX}</style></head><body>{''.join(sections)}</body></html>"
(OUT / 'deck-print.html').write_text(html)
with sync_playwright() as pw:
    b = pw.chromium.launch()
    pg = b.new_page(viewport={'width': 1920, 'height': 1080}, device_scale_factor=1.5)
    pg.goto((OUT / 'deck-print.html').as_uri()); pg.wait_for_timeout(800)
    # pinned children listed before the first flow child sit behind it (Slides paint order)
    pg.evaluate("""() => { for (const s of document.querySelectorAll('body > section')) {
        for (const c of s.children) { if (getComputedStyle(c).position !== 'absolute') break; c.style.zIndex = -1; } } }""")
    pg.pdf(path=str(OUT / 'rafiki-noc-agent-architecture.pdf'), width='1920px', height='1080px', print_background=True)
    for i, s in enumerate(pg.query_selector_all('body > section'), 1):
        s.screenshot(path=str(OUT / f'slide-{i:02d}.png'))
    b.close()
from pptx import Presentation
from pptx.util import Emu
prs = Presentation(); prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)
for i, n in enumerate(notes, 1):
    sl = prs.slides.add_slide(prs.slide_layouts[6])
    sl.shapes.add_picture(str(OUT / f'slide-{i:02d}.png'), 0, 0, prs.slide_width, prs.slide_height)
    sl.notes_slide.notes_text_frame.text = n
prs.save(str(OUT / 'rafiki-noc-agent-architecture.pptx'))
print('ok', len(notes))
