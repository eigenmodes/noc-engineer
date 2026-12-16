"""Build PDF, PPTX and offline HTML for each deck from 1920x1080 slide PNGs."""
import base64
import html
import io
import json
import pathlib
import re
import sys

from PIL import Image
from pptx import Presentation
from pptx.util import Emu

R = pathlib.Path('/home/claude/render')
G = pathlib.Path('/home/claude/noc-engineer/guides')
OUT = G / '2026-12-16' / 'presentations'

DECKS = [
    # folder, file stem, title, png dir, premium project (for notes) or None
    ('customer', 'rafiki-customers', 'Rafiki – מצגת לקוחות', R / 'customer-0909-png', None),
    ('exec', 'rafiki-exec', 'Rafiki – מצגת הנהלה', R / 'exec-0909-png', None),
    ('customer-premium', 'rafiki-customers-premium', 'Rafiki – מצגת לקוחות (Premium)', R / 'customer-png',
     G / '2026-12-12' / 'customer-deck-premium' / 'project'),
    ('exec-premium', 'rafiki-exec-premium', 'Rafiki – מצגת הנהלה (Premium)', R / 'exec-png',
     G / '2026-12-12' / 'exec-deck-premium' / 'project'),
]


def notes_for(project):
    if project is None:
        return None
    order = json.loads((project / 'deck.json').read_text())['order']
    notes = []
    for sid in order:
        s = (project / 'slides' / f'{sid}.html').read_text()
        m = re.search(r'<aside>(.*?)</aside>', s, re.S)
        notes.append(html.unescape(re.sub(r'<[^>]+>', '', m.group(1))).strip() if m else '')
    return notes


def jpeg_bytes(img, q=92):
    b = io.BytesIO()
    img.save(b, 'JPEG', quality=q, optimize=False)
    return b.getvalue()


VIEWER = """<!DOCTYPE html>
<html lang="he" dir="rtl"><head><meta charset="utf-8"><title>{title}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
html,body{{margin:0;height:100%;background:#0d1014;overflow:hidden}}
.s{{position:absolute;inset:0;display:none;align-items:center;justify-content:center}}
.s.on{{display:flex}}
.s img{{max-width:100vw;max-height:100vh;width:auto;height:auto}}
#n{{position:fixed;bottom:12px;left:16px;color:#9da3aa;font:14px system-ui,sans-serif;opacity:.7}}
@media print{{@page{{size:1920px 1080px;margin:0}}html,body{{overflow:visible;height:auto;background:none}}
.s{{position:static;display:block;page-break-after:always}}.s img{{width:1920px;height:1080px;max-width:none;max-height:none}}#n{{display:none}}}}
</style></head><body>
{slides}
<div id="n" dir="ltr"></div>
<script>
const S=[...document.querySelectorAll('.s')];let i=Math.max(0,Math.min(S.length-1,(parseInt(location.hash.slice(1))||1)-1));
function show(k){{i=Math.max(0,Math.min(S.length-1,k));S.forEach((s,j)=>s.classList.toggle('on',j===i));document.getElementById('n').textContent=(i+1)+' / '+S.length;history.replaceState(null,'','#'+(i+1));}}
document.addEventListener('keydown',e=>{{if(['ArrowLeft','ArrowDown','PageDown',' ','Enter'].includes(e.key)){{e.preventDefault();show(i+1)}}
else if(['ArrowRight','ArrowUp','PageUp','Backspace'].includes(e.key)){{e.preventDefault();show(i-1)}}
else if(e.key==='Home')show(0);else if(e.key==='End')show(S.length-1);else if(e.key==='p'||e.key==='P')window.print();
else if(e.key==='f'||e.key==='F'){{document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen()}}}});
document.addEventListener('click',e=>show(e.clientX<innerWidth/2?i+1:i-1));
show(i);
</script></body></html>"""


def build(folder, stem, title, pngdir, project):
    pngs = sorted(pngdir.glob('slide-*.png'))
    imgs = [Image.open(p).convert('RGB') for p in pngs]
    assert all(im.size == (1920, 1080) for im in imgs), folder
    notes = notes_for(project)
    if notes is not None:
        assert len(notes) == len(imgs), (folder, len(notes), len(imgs))
    out = OUT / folder
    out.mkdir(parents=True, exist_ok=True)
    jpgs = [jpeg_bytes(im) for im in imgs]

    # PDF: one 1920x1080 page per slide
    pages = [Image.open(io.BytesIO(j)) for j in jpgs]
    pages[0].save(out / f'{stem}.pdf', 'PDF', save_all=True, append_images=pages[1:], resolution=144)

    # PPTX: 16:9, one full-bleed picture per slide, speaker notes where the deck has them
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)
    blank = prs.slide_layouts[6]
    for k, j in enumerate(jpgs):
        sl = prs.slides.add_slide(blank)
        sl.shapes.add_picture(io.BytesIO(j), 0, 0, prs.slide_width, prs.slide_height)
        if notes and notes[k]:
            sl.notes_slide.notes_text_frame.text = notes[k]
    prs.core_properties.title = title
    prs.save(out / f'{stem}.pptx')

    # HTML: one offline file, slides embedded
    slides = '\n'.join(
        f'<div class="s"><img alt="שקף {k + 1}" src="data:image/jpeg;base64,{base64.b64encode(j).decode()}"></div>'
        for k, j in enumerate(jpgs))
    (out / f'{stem}.html').write_text(VIEWER.format(title=html.escape(title), slides=slides), encoding='utf-8')
    print(folder, len(imgs), 'slides',
          *(f"{p.name} {p.stat().st_size / 1e6:.1f}MB" for p in sorted(out.glob(stem + '.*'))))


for d in DECKS:
    build(*d)
