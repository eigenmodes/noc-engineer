#!/usr/bin/env python3
"""Build the two Rafiki decks in three formats from one source (slides.py).

  python3 build.py            -> ../exec/  and ../customer/ : .html (offline, presenter-ready), .pdf, .pptx
  python3 build.py exec       -> one deck only
  python3 build.py exec --html-only   -> HTML only (no Playwright/Chromium needed); PDF and PPTX stay as they were

HTML: one file, fonts and images embedded, arrows / PageUp / PageDown / space, F for full screen.
PDF:  Chromium print of the same HTML, one 1920x1080 page per slide.
PPTX: each slide = the rendered design as background + every `.t` element as an editable Arial text box
      (Hebrew right-to-left), speaker notes from data-notes. Open fields (.fill) are editable text on their
      highlight. Large condensed display type is part of the background where it is not marked `.t`.
"""
import html as htmllib
import json
import sys
from pathlib import Path

from slides import DECKS, FONTS

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

BASE = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:#0B0B0C;height:100%;overflow:hidden}
body{font-family:'OS',sans-serif;-webkit-font-smoothing:antialiased;text-rendering:geometricPrecision}
#stage{position:absolute;left:50%;top:50%;width:1920px;height:1080px;transform-origin:0 0}
.slide{position:absolute;inset:0;width:1920px;height:1080px;overflow:hidden;visibility:hidden}
.slide.active{visibility:visible}
#count{position:fixed;left:16px;bottom:10px;font:400 13px 'OS',sans-serif;color:#777;letter-spacing:.04em;direction:ltr}
body.render,body.render html{overflow:visible;height:auto;background:none}
body.render #stage{position:static;transform:none!important;width:auto;height:auto}
body.render .slide{position:relative;visibility:visible}
body.render #count{display:none}
body.notext .t,body.notext .t *{color:transparent!important;text-decoration-color:transparent!important}
@page{size:1920px 1080px;margin:0}
@media print{html,body{overflow:visible;height:auto;background:none}#count{display:none}
  #stage{position:static;transform:none!important}.slide{position:relative;visibility:visible;page-break-after:always;break-after:page}}
"""

JS = """<script>
(function(){
const R=location.search.includes('render');
const S=[...document.querySelectorAll('.slide')], st=document.getElementById('stage'), cnt=document.getElementById('count');
if(R){document.body.classList.add('render');return}
let i=0; try{i=Math.min(S.length-1,parseInt(localStorage.getItem(KEY)||'0')||0)}catch(e){}
function fit(){const s=Math.min(innerWidth/1920,innerHeight/1080);st.style.transform=`translate(${-960*s}px,${-540*s}px) scale(${s})`}
function show(n){i=Math.max(0,Math.min(S.length-1,n));S.forEach((e,k)=>e.classList.toggle('active',k===i));cnt.textContent=(i+1)+' / '+S.length;try{localStorage.setItem(KEY,i)}catch(e){}}
addEventListener('keydown',e=>{if(['ArrowRight','ArrowDown','PageDown',' ','Enter'].includes(e.key)){show(i+1);e.preventDefault()}
 else if(['ArrowLeft','ArrowUp','PageUp','Backspace'].includes(e.key)){show(i-1);e.preventDefault()}
 else if(e.key==='Home')show(0);else if(e.key==='End')show(S.length-1);
 else if(e.key==='f'||e.key==='F'){document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen()}});
addEventListener('click',e=>{show(e.clientX>innerWidth/2?i+1:i-1)});
addEventListener('resize',fit);fit();show(i);
})();
</script>"""


def attr(text):
    """Escape for a double-quoted HTML attribute (apostrophes stay as they are)."""
    return htmllib.escape(text, quote=False).replace('"', "&quot;")


def page(deck):
    slides = "".join(f'<section class="slide s-{sid}" data-notes="{attr(notes)}">{body}</section>'
                     for sid, notes, body in deck["slides"])
    js = JS.replace("KEY", json.dumps("pos:" + deck["file"]))
    return f"""<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{deck['title']}</title>
<style>{FONTS}{BASE}{deck['css']}</style></head><body><div id="stage">{slides}</div><div id="count"></div>{js}</body></html>"""


EXTRACT = """(idx)=>{
 const s=document.querySelectorAll('.slide')[idx], sr=s.getBoundingClientRect();
 return [...s.querySelectorAll('.t')].map(el=>{
  const r=el.getBoundingClientRect(), cs=getComputedStyle(el), runs=[];
  const walk=n=>{for(const c of n.childNodes){
    if(c.nodeType===3){const t=c.textContent.replace(/\\s+/g,' ');if(t.trim()||t===' '){const ps=getComputedStyle(c.parentElement);
      runs.push({text:t,bold:parseInt(ps.fontWeight)>=700,color:ps.color,size:parseFloat(ps.fontSize)})}}
    else if(c.nodeName==='BR')runs.push({br:true});else if(c.nodeType===1)walk(c)}};
  walk(el);
  return {x:r.left-sr.left,y:r.top-sr.top,w:r.width,h:r.height,
   pad:[parseFloat(cs.paddingLeft),parseFloat(cs.paddingRight),parseFloat(cs.paddingTop),parseFloat(cs.paddingBottom)],
   align:cs.textAlign,dir:cs.direction,size:parseFloat(cs.fontSize),lh:cs.lineHeight,stretch:cs.fontStretch,runs};
 });
}"""


def rgb(css):
    import re
    m = re.findall(r"[\d.]+", css)
    return tuple(int(float(v)) for v in m[:3]) if len(m) >= 3 else (0, 0, 0)


def build_pptx(deck, shots, boxes, out):
    from lxml import etree
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
    from pptx.util import Emu, Pt

    EMU = 6350  # one CSS px at 1920 wide = 1/1920 of 13.333 in
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(1920 * EMU), Emu(1080 * EMU)
    blank = prs.slide_layouts[6]
    A = "http://schemas.openxmlformats.org/drawingml/2006/main"
    for (sid, notes, _), bg, items in zip(deck["slides"], shots, boxes):
        s = prs.slides.add_slide(blank)
        pic = s.shapes.add_picture(str(bg), 0, 0, prs.slide_width, prs.slide_height)
        pic.name = "design"
        for k, b in enumerate(items):
            if not b["runs"]:
                continue
            pl, pr, pt, pb = b["pad"]
            x, y, w, h = b["x"] + pl, b["y"] + pt, b["w"] - pl - pr, b["h"] - pt - pb
            rtl = b["dir"] == "rtl"
            al = b["align"]
            if al in ("start", "right") and rtl or al == "right" or (al == "end" and not rtl):
                align, x, w = PP_ALIGN.RIGHT, x - w * 0.12, w * 1.12
            elif al == "center":
                align, x, w = PP_ALIGN.CENTER, x - w * 0.06, w * 1.12
            else:
                align, w = PP_ALIGN.LEFT, w * 1.12
            x, w = max(0, x), min(w, 1920 - max(0, x))
            try:
                stretch = float(b["stretch"].rstrip("%")) / 100
            except ValueError:
                stretch = 1.0
            try:
                lhpx = float(b["lh"].rstrip("px"))
            except ValueError:
                lhpx = b["size"] * 1.35
            single = (b["h"] - pt - pb) <= lhpx * 1.5
            shrink = min(1.0, stretch + 0.04) * (1.0 if single else 0.95)
            tb = s.shapes.add_textbox(Emu(int(x * EMU)), Emu(int(y * EMU)), Emu(int(w * EMU)), Emu(int(max(h, 10) * EMU)))
            tb.name = f"text {k + 1}"
            tf = tb.text_frame
            tf.word_wrap, tf.auto_size, tf.vertical_anchor = not single, MSO_AUTO_SIZE.NONE, MSO_ANCHOR.TOP
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
            paras = [[]]
            for r in b["runs"]:
                if r.get("br"):
                    paras.append([])
                else:
                    paras[-1].append(r)
            for pi, runs in enumerate(paras):
                p = tf.paragraphs[0] if pi == 0 else tf.add_paragraph()
                p.alignment = align
                pPr = p._p.get_or_add_pPr()
                pPr.set("rtl", "1" if rtl else "0")
                try:
                    lh = float(b["lh"].rstrip("px"))
                    p.line_spacing = max(0.8, min(2.0, lh / b["size"]))
                except ValueError:
                    pass
                for ri, r in enumerate(runs):
                    t = r["text"]
                    if ri == 0:
                        t = t.lstrip()
                    if ri == len(runs) - 1:
                        t = t.rstrip()
                    if not t:
                        continue
                    run = p.add_run()
                    run.text = t
                    f = run.font
                    f.name, f.size, f.bold = "Arial", Pt(r["size"] * 0.5 * shrink), r["bold"]
                    f.color.rgb = RGBColor(*rgb(r["color"]))
                    rPr = run._r.get_or_add_rPr()
                    rPr.set("lang", "he-IL" if rtl else "en-US")
                    cs = etree.SubElement(rPr, f"{{{A}}}cs")
                    cs.set("typeface", "Arial")
        s.notes_slide.notes_text_frame.text = notes
    prs.save(str(out))


def build(key, html_only=False):
    deck = DECKS[key]
    out = ROOT / key
    out.mkdir(exist_ok=True)
    html = out / f"{deck['file']}.html"
    html.write_text(page(deck), encoding="utf-8")
    if html_only:
        print(f"{key}: {len(deck['slides'])} slides -> {html} (HTML only; PDF and PPTX not rebuilt)")
        return
    from playwright.sync_api import sync_playwright
    work = HERE / "work" / key
    work.mkdir(parents=True, exist_ok=True)
    shots, bgs, boxes = [], [], []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1920, "height": 1080})
        pg.goto(html.as_uri() + "?render=1")
        pg.wait_for_timeout(600)
        els = pg.query_selector_all(".slide")
        for i, el in enumerate(els):
            f = work / f"slide-{i + 1:02d}.png"
            el.screenshot(path=str(f))
            shots.append(f)
            boxes.append(pg.evaluate(EXTRACT, i))
        pg.evaluate("document.body.classList.add('notext')")
        pg.wait_for_timeout(200)
        for i, el in enumerate(els):
            f = work / f"bg-{i + 1:02d}.jpg"
            el.screenshot(path=str(f), type="jpeg", quality=90)
            bgs.append(f)
        pg.evaluate("document.body.classList.remove('notext','render')")
        pg.goto(html.as_uri() + "?render=1")
        pg.wait_for_timeout(600)
        pg.pdf(path=str(out / f"{deck['file']}.pdf"), width="1920px", height="1080px", print_background=True,
               margin={"top": "0", "right": "0", "bottom": "0", "left": "0"})
        b.close()
    build_pptx(deck, bgs, boxes, out / f"{deck['file']}.pptx")
    print(f"{key}: {len(shots)} slides -> {out}")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    bad = [a for a in args if a not in DECKS] + [a for a in sys.argv[1:] if a.startswith("--") and a != "--html-only"]
    if bad:
        sys.exit(f"unknown argument {bad}; decks: {', '.join(DECKS)}; option: --html-only")
    for k in (args or list(DECKS)):
        build(k, html_only="--html-only" in sys.argv)
