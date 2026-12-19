#!/usr/bin/env python3
"""Three design directions for the new Rafiki decks: same 4 sample slides, three visual systems.

Offline: fonts and logo are embedded (base64), no network, no external CSS/JS.
  python3 build.py            -> ../A-control-room.html, ../B-swiss.html, ../C-editorial.html
  python3 build.py --render   -> also PNG per slide in ../png/ and a 2x2 sheet per direction
Content in [brackets] is a placeholder: numbers and screenshots come later from the owner.
"""
import base64
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent


def b64(p: str) -> str:
    return base64.b64encode((HERE / p).read_bytes()).decode()


FONTS = f"""
@font-face{{font-family:'OS';src:url(data:font/woff;base64,{b64('fonts/opensans.woff')}) format('woff');font-weight:300 800;font-stretch:75% 100%}}
@font-face{{font-family:'CardoB';src:url(data:font/woff;base64,{b64('fonts/cardo-bold.woff')}) format('woff');font-weight:700}}
@font-face{{font-family:'Mono';src:url(data:font/woff;base64,{b64('fonts/mono.woff')}) format('woff')}}
"""
LOGO = "data:image/png;base64," + b64("rafiki-logo.png")

BASE = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:#555}
body{font-family:'OS',sans-serif;-webkit-font-smoothing:antialiased}
.deck{display:flex;flex-direction:column;align-items:center;gap:40px;padding:40px 0}
.slide{width:1920px;height:1080px;position:relative;overflow:hidden;flex:none}
body.render{background:none}
body.render .deck{padding:0;gap:0}
.ph{opacity:.55}
.num-v{white-space:nowrap}.num-v small{font-family:'OS',sans-serif;font-size:.32em;margin-inline-start:.2em;opacity:.8}
"""

# ---------------- content (shared) ----------------
C = {
    "title": "Rafiki",
    "tag": "התורן שלא הולך הביתה",
    "sub": "עונה על שאלות תקלה ב-Mattermost וב-Jira, בכל שעה",
    "meta": "צוות מטאור, דצמבר 2026",
    "ask_t": "שאלה מדויקת, תשובה מדויקת",
    "ask": [("מה", "המונח המדויק", "צימוד בשרת, ולא סתם צימוד"),
            ("איפה", "על מה בודקים", "שרת, חוק, טופיק או לקוח"),
            ("מתי", "חלון זמן", "מ-10:30 עד 11:00")],
    "ask_bad": "יש בעיה בצימוד?",
    "ask_good": "יש צימוד בשרת [שם השרת] מ-10:30?",
    "how_t": "איך רפיקי מגיע לתשובה",
    "how_q": "שאלה",
    "how_path": "בודק לאורך מסלול התקלה, מההתחלה",
    "how_hit": "הסטייה הראשונה",
    "how_a": ["איפה בדיוק", "הראיות", "מה עושים עכשיו"],
    "num_t": "החודש הראשון",
    "num": [("שאלות ביום", ""), ("זמן תשובה חציוני", "דק׳"),
            ("משתמשים פעילים", ""), ("פניות שלא הגיעו לצוות", "%")],
    "num_src": "מקור: Langfuse, [טווח תאריכים]",
}


def foot(n):
    return f'<div class="foot"><span>Rafiki</span><span>{n:02d}</span></div>'


def slides():
    ask_items = "".join(f'<div class="ask-i"><div class="ask-k">{k}</div><div class="ask-h">{h}</div><div class="ask-d">{d}</div></div>'
                        for k, h, d in C["ask"])
    nodes = "".join(f'<div class="node{" hit" if i == 3 else ""}"><i></i><b>{i:02d}</b></div>' for i in range(1, 6))
    ans = "".join(f"<li>{a}</li>" for a in C["how_a"])
    nums = "".join(f'<div class="num"><div class="num-v"><span class="ph">[  ]</span><small>{u}</small></div><div class="num-l">{l}</div></div>' for l, u in C["num"])
    return f"""
<section class="slide s-cover">
  <img class="logo" src="{LOGO}" alt="Rafiki">
  <div class="cover-txt"><h1>{C['title']}</h1><p class="tag">{C['tag']}</p><p class="sub">{C['sub']}</p></div>
  <p class="meta">{C['meta']}</p>
</section>
<section class="slide s-ask">
  <h2>{C['ask_t']}</h2>
  <div class="ask-row">{ask_items}</div>
  <div class="ask-ex"><div class="bad"><span>במקום</span><q>{C['ask_bad']}</q></div><div class="good"><span>עדיף</span><q>{C['ask_good']}</q></div></div>
  {foot(2)}
</section>
<section class="slide s-how">
  <h2>{C['how_t']}</h2>
  <div class="flow">
    <div class="box q">{C['how_q']}</div>
    <div class="path"><div class="path-l">{C['how_path']}</div><div class="nodes">{nodes}</div><div class="hit-l">{C['how_hit']}</div></div>
    <div class="box a"><ul>{ans}</ul></div>
  </div>
  {foot(3)}
</section>
<section class="slide s-num">
  <h2>{C['num_t']}</h2>
  <div class="nums">{nums}</div>
  <p class="src ph">{C['num_src']}</p>
  {foot(4)}
</section>"""


# ---------------- three visual systems ----------------
A = """
.slide{background:#0D1015;color:#E8EAED}
.slide::before{content:"";position:absolute;inset:0;background-image:linear-gradient(#1A2029 1px,transparent 1px),linear-gradient(90deg,#1A2029 1px,transparent 1px);background-size:96px 96px;opacity:.55}
.slide>*{position:relative}
h1,h2{font-weight:800;letter-spacing:-.01em}
h2{position:absolute;top:110px;right:140px;font-size:84px}
.foot{position:absolute;bottom:56px;right:140px;left:140px;display:flex;justify-content:space-between;font:400 22px 'Mono';color:#5E6773;border-top:1px solid #222A34;padding-top:18px}
.s-cover .logo{position:absolute;left:140px;top:50%;transform:translateY(-50%);width:520px;height:520px;border:1px solid #2A323D}
.cover-txt{position:absolute;right:140px;top:300px;width:1000px}
.s-cover h1{font-size:200px;line-height:1}
.tag{font-size:64px;font-weight:600;color:#F5A524;margin-top:28px}
.sub{font-size:34px;color:#8B94A1;margin-top:28px;font-weight:400}
.meta{position:absolute;right:140px;bottom:80px;font:400 24px 'Mono';color:#5E6773}
.ask-row{position:absolute;top:300px;right:140px;left:140px;display:grid;grid-template-columns:repeat(3,1fr);gap:48px}
.ask-i{border-top:2px solid #F5A524;padding-top:36px}
.ask-k{font-size:96px;font-weight:800}
.ask-h{font-size:34px;color:#F5A524;margin-top:12px;font-weight:600}
.ask-d{font-size:32px;color:#8B94A1;margin-top:16px}
.ask-ex{position:absolute;bottom:170px;right:140px;left:140px;display:grid;grid-template-columns:1fr 1fr;gap:48px;font-size:36px}
.ask-ex span{display:block;font:400 22px 'Mono';color:#5E6773;margin-bottom:12px}
.ask-ex q{quotes:none}.bad q{color:#5E6773;text-decoration:line-through}.good q{color:#E8EAED}
.flow{position:absolute;top:330px;right:140px;left:140px;display:grid;grid-template-columns:300px 1fr 420px;gap:56px;align-items:center}
.box{border:1px solid #2A323D;padding:40px;font-size:40px;font-weight:700;min-height:300px;display:flex;align-items:center}
.box.q{justify-content:center}
.box ul{list-style:none;font-size:34px;font-weight:600;line-height:1.9}
.box ul li::before{content:"";display:inline-block;width:10px;height:10px;background:#F5A524;margin-left:18px;vertical-align:middle}
.path-l{font-size:28px;color:#8B94A1;margin-bottom:40px}
.nodes{display:flex;justify-content:space-between;position:relative}
.nodes::before{content:"";position:absolute;top:21px;right:0;left:0;height:1px;background:#3A4350}
.node{position:relative;text-align:center}
.node i{display:block;width:44px;height:44px;border:1px solid #5E6773;background:#0D1015;margin:0 auto}
.node b{display:block;font:400 22px 'Mono';color:#5E6773;margin-top:14px}
.node.hit i{background:#F5A524;border-color:#F5A524}
.node.hit b{color:#F5A524}
.hit-l{font-size:28px;color:#F5A524;margin-top:30px;text-align:center}
.nums{position:absolute;top:330px;right:140px;left:140px;display:grid;grid-template-columns:repeat(4,1fr);gap:40px}
.num{border-top:1px solid #2A323D;padding-top:40px}
.num-v{font:400 120px 'Mono';color:#F5A524;letter-spacing:-.03em}
.num-l{font-size:32px;color:#8B94A1;margin-top:20px}
.src{position:absolute;bottom:170px;right:140px;font:400 24px 'Mono';color:#8B94A1}
"""

B = """
.slide{background:#FFFFFF;color:#0A0A0A}
h1,h2{font-weight:800;letter-spacing:-.03em}
h2{position:absolute;top:96px;right:120px;font-size:120px;line-height:1}
.foot{position:absolute;bottom:48px;right:120px;left:120px;display:flex;justify-content:space-between;font-size:22px;font-weight:600;border-top:2px solid #0A0A0A;padding-top:16px}
.s-cover{background:#FF4F00;color:#0A0A0A}
.s-cover .logo{position:absolute;left:120px;top:120px;width:220px;height:220px}
.cover-txt{position:absolute;right:120px;bottom:200px;left:120px}
.s-cover h1{font-size:360px;line-height:.82;letter-spacing:-.05em}
.tag{font-size:72px;font-weight:700;margin-top:40px}
.sub{font-size:34px;font-weight:500;margin-top:20px;max-width:1100px}
.meta{position:absolute;right:120px;top:120px;font-size:26px;font-weight:700}
.ask-row{position:absolute;top:330px;right:120px;left:120px;display:grid;grid-template-columns:repeat(3,1fr);gap:0}
.ask-i{border-top:2px solid #0A0A0A;padding:28px 0 0 40px}
.ask-k{font-size:150px;font-weight:800;line-height:1;letter-spacing:-.04em}
.ask-h{font-size:34px;font-weight:700;margin-top:24px}
.ask-d{font-size:30px;color:#555;margin-top:10px}
.ask-ex{position:absolute;bottom:140px;right:120px;left:120px;display:grid;grid-template-columns:1fr 1fr;border-top:2px solid #0A0A0A}
.ask-ex>div{padding:28px 0 0 40px;font-size:40px;font-weight:600}
.ask-ex span{display:block;font-size:22px;font-weight:700;margin-bottom:12px}
.ask-ex q{quotes:none}.bad q{color:#9A9A9A;text-decoration:line-through}.good span{color:#FF4F00}
.flow{position:absolute;top:360px;right:120px;left:120px;display:grid;grid-template-columns:320px 1fr 440px;gap:64px;align-items:start}
.box{border-top:2px solid #0A0A0A;padding-top:28px;font-size:48px;font-weight:800}
.box ul{list-style:none;font-size:36px;font-weight:700;line-height:1.7}
.box.a{border-top-color:#FF4F00}
.path-l{font-size:30px;font-weight:600;color:#555;margin-bottom:56px;padding-top:30px;border-top:2px solid #0A0A0A}
.nodes{display:flex;justify-content:space-between}
.node{flex:1;border-right:2px solid #0A0A0A;height:120px;position:relative}
.node:last-child{border-left:2px solid #0A0A0A}
.node i{display:none}
.node b{position:absolute;bottom:0;right:14px;font-size:28px;font-weight:700}
.node.hit{background:#FF4F00}
.hit-l{font-size:30px;font-weight:700;color:#FF4F00;margin-top:20px;text-align:center}
.nums{position:absolute;top:330px;right:120px;left:120px;display:grid;grid-template-columns:repeat(2,1fr);row-gap:40px}
.num{border-top:2px solid #0A0A0A;padding-top:20px;display:flex;align-items:baseline;gap:40px}
.num-v{font-size:170px;font-weight:800;letter-spacing:-.05em;line-height:1;min-width:360px}
.num-l{font-size:34px;font-weight:600}
.src{position:absolute;bottom:120px;right:120px;font-size:24px;font-weight:600}
"""

Cs = """
.slide{background:#F2ECE1;color:#1E1B16}
h1,h2{font-family:'CardoB',serif;font-weight:700}
h2{position:absolute;top:120px;right:180px;font-size:110px;line-height:1.05}
.foot{position:absolute;bottom:60px;right:180px;left:180px;display:flex;justify-content:space-between;font-size:22px;color:#6E655A;border-top:1px solid #1E1B16;padding-top:16px}
.s-cover .logo{position:absolute;left:180px;top:180px;width:420px;height:560px;object-fit:cover;filter:saturate(.9)}
.cover-txt{position:absolute;right:180px;top:220px;width:1000px}
.s-cover h1{font-size:230px;line-height:.95}
.tag{font-family:'CardoB',serif;font-size:76px;color:#A23B2A;margin-top:24px;line-height:1.1}
.sub{font-size:34px;color:#4A443B;margin-top:40px;line-height:1.5;max-width:820px}
.meta{position:absolute;right:180px;bottom:120px;font-size:24px;color:#6E655A;border-top:1px solid #1E1B16;padding-top:14px;width:1000px}
.ask-row{position:absolute;top:340px;right:180px;left:180px;display:grid;grid-template-columns:repeat(3,1fr);gap:72px}
.ask-i{border-top:1px solid #1E1B16;padding-top:30px}
.ask-k{font-family:'CardoB',serif;font-size:120px;line-height:1;color:#A23B2A}
.ask-h{font-size:34px;font-weight:700;margin-top:20px}
.ask-d{font-size:30px;color:#4A443B;margin-top:12px;line-height:1.5}
.ask-ex{position:absolute;bottom:170px;right:180px;left:180px;display:grid;grid-template-columns:1fr 1fr;gap:72px}
.ask-ex q{font-family:'CardoB',serif;font-size:52px;quotes:none}
.ask-ex span{display:block;font-size:22px;color:#6E655A;margin-bottom:10px}
.bad q{color:#A89E90;text-decoration:line-through;text-decoration-thickness:2px}
.flow{position:absolute;top:360px;right:180px;left:180px;display:grid;grid-template-columns:300px 1fr 420px;gap:64px;align-items:start}
.box{font-family:'CardoB',serif;font-size:64px;border-top:1px solid #1E1B16;padding-top:24px}
.box ul{font-family:'OS',sans-serif;list-style:none;font-size:34px;font-weight:600;line-height:1.8;counter-reset:a}
.box ul li{counter-increment:a}.box ul li::before{content:counter(a) ". ";color:#A23B2A;font-family:'CardoB',serif}
.path-l{font-size:30px;color:#4A443B;border-top:1px solid #1E1B16;padding-top:30px;margin-bottom:56px}
.nodes{display:flex;justify-content:space-between;position:relative}
.nodes::before{content:"";position:absolute;top:20px;right:0;left:0;border-top:1px dashed #1E1B16}
.node{text-align:center;position:relative}
.node i{display:block;width:40px;height:40px;border-radius:50%;border:1px solid #1E1B16;background:#F2ECE1;margin:0 auto}
.node b{display:block;font-family:'CardoB',serif;font-size:28px;margin-top:12px;color:#6E655A}
.node.hit i{background:#A23B2A;border-color:#A23B2A}.node.hit b{color:#A23B2A}
.hit-l{font-family:'CardoB',serif;font-size:40px;color:#A23B2A;margin-top:24px;text-align:center}
.nums{position:absolute;top:350px;right:180px;left:180px;display:grid;grid-template-columns:repeat(4,1fr);gap:56px}
.num{border-top:1px solid #1E1B16;padding-top:30px}
.num-v{font-family:'CardoB',serif;font-size:130px;line-height:1;color:#A23B2A}
.num-l{font-size:30px;color:#4A443B;margin-top:22px;line-height:1.4}
.src{position:absolute;bottom:170px;right:180px;font-size:24px;color:#6E655A;font-style:italic}
"""

DIRECTIONS = [("A-control-room", "כיוון A: חדר בקרה", A),
              ("B-swiss", "כיוון B: שוויצרי", B),
              ("C-editorial", "כיוון C: מגזין", Cs)]

FIT = """<script>
if(location.search.includes('render')){document.body.classList.add('render')}
else{const f=()=>{const s=Math.min(1,(innerWidth-40)/1920);document.querySelectorAll('.slide').forEach(e=>{e.style.zoom=s})};addEventListener('resize',f);f()}
</script>"""


def page(title, css):
    return f"""<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Rafiki · {title}</title>
<style>{FONTS}{BASE}{css}</style></head><body><main class="deck">{slides()}</main>{FIT}</body></html>"""


def main():
    for slug, title, css in DIRECTIONS:
        (OUT / f"{slug}.html").write_text(page(title, css), encoding="utf-8")
        print("wrote", slug)
    if "--render" in sys.argv:
        render()


def render():
    from playwright.sync_api import sync_playwright
    from PIL import Image, ImageDraw, ImageFont
    png = OUT / "png"
    png.mkdir(exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1920, "height": 1080})
        for slug, title, _ in DIRECTIONS:
            pg.goto((OUT / f"{slug}.html").as_uri() + "?render=1")
            pg.wait_for_timeout(400)
            shots = []
            for i, el in enumerate(pg.query_selector_all(".slide"), 1):
                f = png / f"{slug}-{i}.png"
                el.screenshot(path=str(f))
                shots.append(f)
            # 2x2 sheet with a label strip
            W, H, pad, top = 960, 540, 24, 90
            sheet = Image.new("RGB", (W * 2 + pad * 3, H * 2 + pad * 3 + top), "#2B2B2B")
            d = ImageDraw.Draw(sheet)
            try:
                fnt = ImageFont.truetype("/usr/share/fonts/truetype/google-fonts/ofl/opensans/OpenSans[wdth,wght].ttf", 40)
            except OSError:
                fnt = ImageFont.load_default()
            d.text((pad, 24), slug.replace("-", " ").upper(), fill="#FFFFFF", font=fnt)
            for k, f in enumerate(shots):
                im = Image.open(f).resize((W, H), Image.LANCZOS)
                x = pad + (k % 2) * (W + pad)
                y = top + pad + (k // 2) * (H + pad)
                sheet.paste(im, (x, y))
            sheet.save(OUT / f"{slug}-sheet.png")
            print("rendered", slug)
        b.close()


if __name__ == "__main__":
    main()
