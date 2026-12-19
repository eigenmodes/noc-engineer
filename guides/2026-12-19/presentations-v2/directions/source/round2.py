#!/usr/bin/env python3
"""Round 2 (Huashu method): three directions from the direction cards, 2 representative slides each.
D1 data as art (mandrill palette), D2 product in the studio, D3 risograph print.
Sample data is deterministic and labelled as sample. Output: ../../directions-v2/{D1,D2,D3}.html + png/.
"""
import base64
import math
import random
from pathlib import Path

from build import FONTS, LOGO

HERE = Path(__file__).resolve().parent
OUT = HERE.parent.parent / "directions-v2"
OUT.mkdir(exist_ok=True)


def b64(p):
    return "data:image/png;base64," + base64.b64encode((HERE / p).read_bytes()).decode()


BASE = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{background:#3a3a3a}
body{font-family:'OS',sans-serif;-webkit-font-smoothing:antialiased;text-rendering:geometricPrecision}
.deck{display:flex;flex-direction:column;align-items:center;gap:40px;padding:40px 0}
.slide{width:1920px;height:1080px;position:relative;overflow:hidden;flex:none}
body.render{background:none}body.render .deck{padding:0;gap:0}
.sample{position:absolute;font-size:18px;letter-spacing:.01em}
"""
FIT = """<script>
if(location.search.includes('render')){document.body.classList.add('render')}
else{const f=()=>{const s=Math.min(1,(innerWidth-40)/1920);document.querySelectorAll('.slide').forEach(e=>{e.style.zoom=s})};addEventListener('resize',f);f()}
</script>"""

# ---------------- sample data (deterministic) ----------------
random.seed(7)
HOURLY = [3, 2, 2, 1, 1, 2, 4, 9, 16, 21, 24, 22, 15, 18, 23, 20, 17, 12, 8, 6, 5, 4, 4, 3]  # sample shape
CHANNEL = [("Mattermost", "#D7263D", 0.62), ("Jira", "#1B6FE0", 0.28), ("Claude Code", "#E9A21B", 0.10)]


def clock_svg(size=1000, r0=250, r1=470):
    cx = cy = size / 2
    out = [f'<svg viewBox="0 0 {size} {size}" width="{size}" height="{size}" xmlns="http://www.w3.org/2000/svg">']
    # hour ring + labels
    for h in range(24):
        a = math.radians(h * 15 - 90)
        x1, y1 = cx + (r0 - 26) * math.cos(a), cy + (r0 - 26) * math.sin(a)
        out.append(f'<circle cx="{x1:.1f}" cy="{y1:.1f}" r="{3 if h % 6 else 5}" fill="#111"/>')
        if h % 6 == 0:
            lx, ly = cx + (r0 - 62) * math.cos(a), cy + (r0 - 62) * math.sin(a)
            out.append(f'<text x="{lx:.1f}" y="{ly + 9:.1f}" text-anchor="middle" font-family="OS" font-size="26" font-weight="600" fill="#111">{h:02d}:00</text>')
    # one mark per question, radial length jitter, colour by channel
    for h, n in enumerate(HOURLY):
        for k in range(n):
            t = h + (k + random.random() * 0.8) / max(n, 1)
            a = math.radians(t * 15 - 90)
            ch = random.random()
            col = CHANNEL[0][1] if ch < CHANNEL[0][2] else CHANNEL[1][1] if ch < CHANNEL[0][2] + CHANNEL[1][2] else CHANNEL[2][1]
            L = r0 + 20 + random.random() * (r1 - r0 - 20) * (0.35 + 0.65 * n / 24)
            x0, y0 = cx + r0 * math.cos(a), cy + r0 * math.sin(a)
            x1, y1 = cx + L * math.cos(a), cy + L * math.sin(a)
            out.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{col}" stroke-width="3.2" stroke-linecap="round" opacity=".9"/>')
            out.append(f'<circle cx="{x1:.1f}" cy="{y1:.1f}" r="5" fill="{col}"/>')
    out.append(f'<circle cx="{cx}" cy="{cy}" r="{r0}" fill="none" stroke="#111" stroke-width="1.5"/>')
    out.append("</svg>")
    return "".join(out)


def dots(n, cls, per_row=33):
    return "".join(f'<i class="{cls}"></i>' for _ in range(n))


TOTAL = sum(HOURLY)
NIGHT = sum(HOURLY[0:7]) + sum(HOURLY[20:24])

# ---------------- D1: data as art ----------------
D1 = f"""
<section class="slide d1 cover">
  <div class="clock">{clock_svg()}</div>
  <div class="copy">
    <img class="mark" src="{LOGO}" alt="">
    <h1>Rafiki</h1>
    <p class="lead">כל קו הוא שאלה שמישהו שאל.<br>גם בשלוש בלילה.</p>
    <ul class="legend">{''.join(f'<li><i style="background:{c}"></i>{n}</li>' for n, c, _ in CHANNEL)}</ul>
    <p class="stat"><b>{TOTAL}</b> שאלות ביממה, <b>{NIGHT}</b> מהן בין 20:00 ל-07:00</p>
  </div>
  <span class="sample">נתוני דוגמה. יוחלפו ביממה אמיתית מ-Langfuse</span>
</section>
<section class="slide d1 data">
  <h2>אותה תקלה, בדקות</h2>
  <div class="rows">
    <div class="row"><div class="lab"><b>99</b><span>דקות עד מיקום, בלי רפיקי</span></div><div class="grid">{dots(99, 'g')}</div></div>
    <div class="row"><div class="lab"><b class="red">12</b><span>דקות עם רפיקי</span></div><div class="grid">{dots(12, 'r')}</div></div>
  </div>
  <p class="note">כל נקודה היא דקה אחת של מהנדס שמחפש</p>
  <span class="sample">תרחיש לדוגמה. יוחלף בתקלה אמיתית</span>
</section>"""

D1_CSS = """
.d1{background:#F6F7F9;color:#111}
.d1 .sample{left:120px;bottom:60px;color:#7A7F87}
.d1.cover .clock{position:absolute;left:-90px;top:40px;width:1000px;height:1000px}
.d1 .copy{position:absolute;right:150px;top:200px;width:700px}
.d1 .mark{width:120px;height:120px;border-radius:50%;object-fit:cover;display:block;margin-bottom:46px}
.d1 h1{font-size:180px;font-weight:800;letter-spacing:-.04em;line-height:.9;font-stretch:90%}
.d1 .lead{font-size:46px;font-weight:600;line-height:1.3;margin-top:44px}
.d1 .legend{list-style:none;display:flex;gap:34px;margin-top:64px;font-size:26px;font-weight:600}
.d1 .stat{font-size:30px;margin-top:70px;padding-top:26px;border-top:2px solid #111;color:#2A2E35}.d1 .stat b{font-weight:800;color:#111}
.d1 .legend i{display:inline-block;width:18px;height:18px;border-radius:50%;margin-inline-end:10px;vertical-align:-2px}
.d1.data h2{position:absolute;right:150px;top:120px;font-size:96px;font-weight:800;letter-spacing:-.03em;font-stretch:90%}
.d1 .rows{position:absolute;right:150px;left:150px;top:330px;display:flex;flex-direction:column;gap:70px}
.d1 .row{display:grid;grid-template-columns:420px 1fr;gap:60px;align-items:start}
.d1 .lab b{display:block;font-size:150px;font-weight:800;line-height:.9;letter-spacing:-.05em;color:#B9BDC4}
.d1 .lab b.red{color:#D7263D}
.d1 .lab span{display:block;font-size:28px;font-weight:600;margin-top:16px}
.d1 .grid{display:grid;grid-template-columns:repeat(25,1fr);gap:14px;padding-top:20px}
.d1 .grid i{display:block;aspect-ratio:1;border-radius:50%;background:#C9CDD3}
.d1 .grid i.r{background:#D7263D}
.d1 .note{position:absolute;right:150px;bottom:130px;font-size:28px;color:#4A4F57}
"""

# ---------------- D2: product in the studio ----------------
MM = f"""
<div class="win">
  <aside><div class="team">NOC</div><div class="ch on"><img src="{LOGO}">Rafiki</div><div class="ch"><i></i>נועה</div><div class="ch"><i></i>אבי</div></aside>
  <div class="main">
    <header><img src="{LOGO}"><b>Rafiki</b></header>
    <div class="msg"><div class="av">ד</div><div><b>דנה</b><time>10:41</time><p>יש צימוד בשרת PA-12 מ-10:30?</p></div></div>
    <div class="msg"><img class="av" src="{LOGO}"><div><b>Rafiki</b><time>10:43</time>
      <p><strong>כן. צימוד חריג ב-PA-12, פורט 3, מ-10:34.</strong> שאר הפורטים תקינים.</p>
      <table><tr><th>פורט</th><th>צימוד</th><th>לפני שבוע</th></tr><tr><td dir="ltr">3</td><td dir="ltr" class="hot">4.1%</td><td dir="ltr">0.2%</td></tr><tr><td dir="ltr">1, 2, 4</td><td dir="ltr">0.2%</td><td dir="ltr">0.2%</td></tr></table>
      <p class="rec">המלצה: לבדוק את הקו בפורט 3, ואם תקין, משימה לצוות מטאור.</p></div></div>
  </div>
</div>"""


def ring(frac, color, label, value, unit):
    r = 180
    c = 2 * math.pi * r
    return f"""<div class="dial"><svg viewBox="0 0 440 440"><circle cx="220" cy="220" r="{r}" fill="none" stroke="#C7C9CC" stroke-width="10"/>
<circle cx="220" cy="220" r="{r}" fill="none" stroke="{color}" stroke-width="22" stroke-dasharray="{c*frac:.1f} {c:.1f}" transform="rotate(-90 220 220)" stroke-linecap="butt"/></svg>
<div class="dv"><b>{value}</b><span>{unit}</span></div><p>{label}</p></div>"""


D2 = f"""
<section class="slide d2 cover">
  <div class="stage">{MM}</div>
  <div class="copy"><p class="brand">Rafiki</p><h1>שואלים כמו<br>שכותבים לתורן.<br>מקבלים מיקום,<br>ראיות והמלצה.</h1></div>
  <span class="sample">דוגמה להמחשה</span>
</section>
<section class="slide d2 data">
  <div class="copy"><p class="brand">Rafiki</p><h1>מהתראה למיקום מדויק</h1></div>
  <div class="dials">{ring(1.0, '#8E9196', 'בלי רפיקי', '1:39', 'שעות')}{ring(12/99, '#E0312B', 'עם רפיקי', '12', 'דקות')}</div>
  <p class="cap">אותה תקלה. העיגול המלא הוא הזמן בלי רפיקי.</p>
  <span class="sample">תרחיש לדוגמה. יוחלף בתקלה אמיתית</span>
</section>"""

D2_CSS = """
.d2{background:radial-gradient(120% 90% at 30% 35%,#F2F3F4 0%,#DEDFE1 55%,#CDCFD2 100%);color:#16181B}
.d2 .sample{right:150px;bottom:60px;color:#6E7278}
.d2 .copy{position:absolute;right:150px;top:200px;width:640px}
.d2 .brand{font-size:26px;font-weight:700;letter-spacing:.02em;color:#6E7278;margin-bottom:28px}
.d2 h1{font-size:64px;font-weight:700;line-height:1.22;letter-spacing:-.015em}
.d2 .stage{position:absolute;left:110px;top:200px;perspective:2400px}
.d2 .win{width:1000px;height:640px;display:flex;border-radius:18px;overflow:hidden;background:#fff;transform:rotateY(10deg) rotateX(2deg);transform-origin:left center;
  box-shadow:0 2px 4px rgba(0,0,0,.08),0 18px 40px rgba(0,0,0,.14),0 60px 120px rgba(0,0,0,.22),0 0 0 1px rgba(0,0,0,.06);font-size:23px;color:#1B1D22}
.d2 aside{width:220px;background:#1E325C;color:#C9D3E6;padding:28px 18px;flex:none}
.d2 .team{color:#fff;font-weight:800;font-size:26px;margin-bottom:34px}
.d2 .ch{display:flex;gap:10px;align-items:center;padding:10px 12px;border-radius:7px;font-size:21px}
.d2 .ch img,.d2 .ch i{width:26px;height:26px;border-radius:50%;display:inline-block;background:#3E5687}
.d2 .ch.on{background:rgba(255,255,255,.14);color:#fff;font-weight:700}
.d2 .main{flex:1;padding:0 30px}
.d2 header{display:flex;gap:12px;align-items:center;padding:22px 0;border-bottom:1px solid #E7E8EB;font-size:24px}
.d2 header img{width:38px;height:38px;border-radius:50%}
.d2 .msg{display:flex;gap:16px;margin-top:30px}
.d2 .msg .av{width:48px;height:48px;border-radius:50%;flex:none;background:#E3B341;display:flex;align-items:center;justify-content:center;font-weight:700}
.d2 .msg b{font-size:22px}.d2 .msg time{color:#8A8F98;font-size:17px;margin-inline-start:10px}
.d2 .msg p{margin-top:6px;line-height:1.5}
.d2 table{border-collapse:collapse;margin:14px 0;width:520px;font-size:20px}
.d2 th{text-align:right;color:#5B5F68;border-bottom:1px solid #D9DBE0;padding:8px 10px;font-weight:700}
.d2 td{padding:8px 10px;border-bottom:1px solid #EEF0F2;text-align:right}
.d2 td.hot{color:#C8331F;font-weight:800}
.d2 .rec{background:#F3F6FB;border-radius:8px;padding:12px 16px;font-size:21px}
.d2.data .dials{position:absolute;left:150px;top:230px;display:flex;gap:90px}
.d2 .dial{position:relative;width:440px;text-align:center;filter:drop-shadow(0 30px 40px rgba(0,0,0,.18))}
.d2 .dial svg{width:440px;height:440px;background:radial-gradient(circle at 40% 35%,#FFFFFF,#E9EAEC 70%);border-radius:50%}
.d2 .dv{position:absolute;top:150px;left:0;right:0}
.d2 .dv b{display:block;font-size:110px;font-weight:800;letter-spacing:-.04em;line-height:1}
.d2 .dv span{font-size:28px;font-weight:600;color:#6E7278}
.d2 .dial p{font-size:32px;font-weight:700;margin-top:34px}
.d2 .cap{position:absolute;left:150px;bottom:150px;font-size:28px;color:#4A4E54}
"""

# ---------------- D3: risograph ----------------
GRAIN = """<svg class="grain" viewBox="0 0 1920 1080" preserveAspectRatio="none"><filter id="n"><feTurbulence type="fractalNoise" baseFrequency=".9" numOctaves="2" stitchTiles="stitch"/><feColorMatrix values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 .55 0"/></filter><rect width="100%" height="100%" filter="url(#n)"/></svg>"""
D3 = f"""
<section class="slide d3 cover">
  <div class="mandrill"><img class="ink b" src="{b64('riso-blue.png')}"><img class="ink p" src="{b64('riso-pink.png')}"></div>
  <h1 class="ink-p">רפיקי</h1>
  <h1 class="ink-b ghost">רפיקי</h1>
  <p class="line">התורן שלא הולך הביתה.<br>עונה על שאלות תקלה, בכל שעה.</p>
  <p class="meta">צוות מטאור, דצמבר 2026</p>
  {GRAIN}
</section>
<section class="slide d3 data">
  <div class="big"><span class="n1">1:39</span><span class="n2">0:12</span></div>
  <div class="leg"><p><i class="sw b"></i>בלי רפיקי: שעה ו-39 דקות מהתראה למיקום</p><p><i class="sw p"></i>עם רפיקי: 12 דקות, אותה תקלה</p></div>
  <span class="sample">תרחיש לדוגמה. יוחלף בתקלה אמיתית</span>
  {GRAIN}
</section>"""

D3_CSS = """
.d3{background:#FBFBF8;color:#0078BF}
.d3 .grain{position:absolute;inset:0;width:100%;height:100%;mix-blend-mode:multiply;opacity:.35;pointer-events:none}
.d3 .mandrill{position:absolute;left:40px;top:-40px;width:1160px;height:1160px}
.d3 .ink{position:absolute;inset:0;width:100%;height:100%;mix-blend-mode:multiply}
.d3.cover h1{position:absolute;right:110px;top:150px;font-size:330px;font-weight:800;font-stretch:75%;letter-spacing:-.02em;line-height:.9;mix-blend-mode:multiply}
.d3 .ink-p{color:#FF48B0}.d3 .ink-b{color:#0078BF}
.d3 .ghost{transform:translate(-9px,7px);opacity:.9}
.d3 .line{position:absolute;right:120px;top:560px;font-size:44px;font-weight:700;line-height:1.35;color:#0078BF;mix-blend-mode:multiply;width:720px}
.d3 .meta{position:absolute;right:120px;bottom:80px;font-size:24px;font-weight:600;color:#FF48B0;mix-blend-mode:multiply}
.d3 .sample{left:110px;bottom:60px;color:#0078BF;opacity:.7}
.d3 .big{position:absolute;inset:0}
.d3 .big span{position:absolute;font-weight:800;font-stretch:75%;letter-spacing:-.04em;line-height:.8;mix-blend-mode:multiply;direction:ltr}
.d3 .n1{left:60px;top:170px;font-size:690px;color:#0078BF}
.d3 .n2{left:780px;bottom:40px;font-size:470px;color:#FF48B0}
.d3 .leg{position:absolute;right:120px;top:130px;font-size:32px;font-weight:700;line-height:1.7;color:#16181B;width:640px}
.d3 .sw{display:inline-block;width:22px;height:22px;margin-inline-end:14px;vertical-align:-3px}
.d3 .sw.b{background:#0078BF}.d3 .sw.p{background:#FF48B0}
"""

DIRS = [("D1-data-art", D1, D1_CSS), ("D2-studio-product", D2, D2_CSS), ("D3-riso", D3, D3_CSS)]


def main():
    from playwright.sync_api import sync_playwright
    png = OUT / "png"
    png.mkdir(exist_ok=True)
    for slug, body, css in DIRS:
        html = f"""<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rafiki · {slug}</title><style>{FONTS}{BASE}{css}</style></head><body><main class="deck">{body}</main>{FIT}</body></html>"""
        (OUT / f"{slug}.html").write_text(html, encoding="utf-8")
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1920, "height": 1080})
        for slug, _, _ in DIRS:
            pg.goto((OUT / f"{slug}.html").as_uri() + "?render=1")
            pg.wait_for_timeout(500)
            for i, el in enumerate(pg.query_selector_all(".slide"), 1):
                el.screenshot(path=str(png / f"{slug}-{i}.png"))
        b.close()
    print("ok", TOTAL, NIGHT)


if __name__ == "__main__":
    main()
