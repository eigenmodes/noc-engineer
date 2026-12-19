#!/usr/bin/env python3
"""Round 2: three CONCEPTS (not three skins of one layout). Each is built from a real artifact:
K1 the product itself (a Mattermost answer), K2 an incident replayed in time, K3 the system drawn precisely.
Example content is marked as an example; real screenshots/numbers replace it later.
  python3 concepts.py  -> ../concepts.html and ../png/K*.png
"""
from pathlib import Path
from build import FONTS, LOGO, BASE, OUT, FIT

K1 = f"""
<section class="slide k1">
  <div class="k1-copy">
    <h2>שואלים במטרמוסט.<br>מקבלים מיקום, ראיות<br>ומה עושים עכשיו.</h2>
    <p>בלי טופס, בלי תור. הודעה פרטית לרפיקי, כמו לתורן.</p>
  </div>
  <span class="eg">דוגמה להמחשה</span>
  <div class="mm">
    <aside class="mm-side">
      <div class="mm-team">NOC</div>
      <div class="mm-sec">הודעות ישירות</div>
      <div class="mm-ch on"><img src="{LOGO}">Rafiki</div>
      <div class="mm-ch"><i></i>נועה כהן</div>
      <div class="mm-ch"><i></i>אבי לוי</div>
    </aside>
    <div class="mm-main">
      <header class="mm-head"><img src="{LOGO}"><b>Rafiki</b><span>BOT</span></header>
      <div class="mm-msgs">
        <div class="msg"><div class="av u">ד</div><div><div class="who">דנה <time>10:41</time></div>
          <p>יש צימוד בשרת PA-12 מ-10:30?</p></div></div>
        <div class="msg"><img class="av" src="{LOGO}"><div><div class="who">Rafiki <time>10:43</time></div>
          <p><b>כן. צימוד חריג ב-PA-12, פורט 3, מ-10:34.</b> שאר הפורטים בשרת תקינים.</p>
          <table><tr><th>שרת</th><th>פורט</th><th>צימוד</th><th>שבוע שעבר</th></tr>
            <tr><td dir="ltr">PA-12</td><td dir="ltr">3</td><td class="hot" dir="ltr">4.1%</td><td dir="ltr">0.2%</td></tr>
            <tr><td dir="ltr">PA-12</td><td dir="ltr">1, 2, 4</td><td dir="ltr">0.2%</td><td dir="ltr">0.2%</td></tr></table>
          <p class="ev">נבדק: Devek לפי שרת ופורט, 10:00–11:00, מול אותה שעה לפני שבוע.</p>
          <p class="rec">המלצה: לבדוק את הקו בפורט 3. אם הוא תקין, לפתוח משימה לצוות מטאור.</p>
        </div></div>
      </div>
      <div class="mm-input">כתבו הודעה ל-Rafiki</div>
    </div>
  </div>
</section>"""

K2_BEFORE = [("10:31", "התראה ב-Grafana"), ("10:50", "פנייה לצוות"), ("11:40", "בודקים שרת אחרי שרת"), ("12:10", "נמצא: פורט 3 ב-PA-12")]
K2_AFTER = [("10:31", "התראה ב-Grafana"), ("10:41", "שאלה לרפיקי"), ("10:43", "תשובה: פורט 3 ב-PA-12")]


def track(items, cls, stagger=False):
    t0 = 10 * 60 + 31
    t1 = 12 * 60 + 10
    def x(t):
        h, m = map(int, t.split(":"))
        return (h * 60 + m - t0) / (t1 - t0) * 100
    end = x(items[-1][0])
    def pt(i, t, l):
        pos = x(t)
        if pos < 2:
            place = "right:0;transform:none;text-align:right"
        elif pos > 95:
            place = "left:0;right:auto;transform:none;text-align:left"
        else:
            place = f"right:{pos:.2f}%"
        tick = 28 + (i * 72 if stagger else 0)
        return f'<div class="pt" style="{place};--tick:{tick}px"><time>{t}</time><span>{l}</span></div>'
    pts = "".join(pt(i, t, l) for i, (t, l) in enumerate(items))
    return f'<div class="trk {cls}"><div class="bar" style="width:{end:.2f}%"></div>{pts}</div>'


K2 = f"""
<section class="slide k2">
  <h2>אותה תקלה, פעמיים</h2>
  <p class="k2-sub">מהתראה ועד מיקום מדויק</p>
  <div class="k2-row"><div class="lbl"><b>בלי רפיקי</b><em><span>1:39</span> שעות</em></div>{track(K2_BEFORE, 'before')}</div>
  <div class="k2-row"><div class="lbl"><b>עם רפיקי</b><em><span>12</span> דקות</em></div>{track(K2_AFTER, 'after', stagger=True)}</div>
  <div class="k2-axis"><span>10:30</span><span>11:00</span><span>11:30</span><span>12:00</span></div>
  <span class="eg">תרחיש לדוגמה. יוחלף בתקלה אמיתית מ-Jira ומ-Langfuse</span>
</section>"""

K3 = """
<section class="slide k3">
  <h2>רפיקי, מבפנים</h2>
  <div class="bp">
    <div class="col">
      <div class="cap">פניות</div>
      <div class="nd">Mattermost</div><div class="nd">Jira</div><div class="nd">Claude Code</div><div class="nd dim">cron</div>
    </div>
    <div class="col mid">
      <div class="cap">Hermes Gateway, pod ב-OpenShift</div>
      <div class="pod">
        <div class="pod-h">Rafiki</div>
        <div class="pod-g"><span>SOUL.md</span><span>skills</span><span>knowledgebase</span><span>memory</span></div>
        <div class="pod-f">LLM פנימי, fallback כשעמוס</div>
      </div>
      <div class="nd side">Langfuse: כל צעד נרשם</div>
    </div>
    <div class="col">
      <div class="cap">מקורות, קריאה בלבד</div>
      <div class="nd">Prometheus</div><div class="nd">Grafana</div><div class="nd">ECK</div><div class="nd">Kafka</div><div class="nd">Jira, Confluence</div>
    </div>
  </div>
  <svg class="wires" viewBox="0 0 1920 1080" preserveAspectRatio="none">
    <path d="M1490 397 H1300"/><path d="M1490 477 H1300"/><path d="M1490 557 H1300"/><path d="M1490 637 H1300" class="dim"/>
    <path d="M620 397 H430"/><path d="M620 477 H430"/><path d="M620 557 H430"/><path d="M620 637 H430"/><path d="M620 717 H430"/>
  </svg>
</section>"""

CSS = """
.eg{position:absolute;font-size:20px;letter-spacing:.02em;opacity:.55}
/* K1: product shot */
.k1{background:#111214;color:#F2F2F0}
.k1-copy{position:absolute;right:120px;top:210px;width:600px}
.k1 h2{font-size:64px;font-weight:700;line-height:1.18;letter-spacing:-.01em}
.k1-copy p{font-size:28px;color:#A3A6AB;margin-top:36px;line-height:1.5}
.k1 .eg{right:120px;bottom:170px;color:#A3A6AB}
.mm{position:absolute;left:100px;top:170px;width:1020px;height:740px;display:flex;border-radius:14px;overflow:hidden;
    box-shadow:0 40px 120px rgba(0,0,0,.55),0 0 0 1px rgba(255,255,255,.06);background:#fff;color:#1B1D22;font-size:22px}
.mm-side{width:250px;background:#1E325C;color:#C9D3E6;padding:24px 18px;flex:none}
.mm-team{font-weight:800;color:#fff;font-size:24px;margin-bottom:28px}
.mm-sec{font-size:15px;opacity:.7;margin-bottom:12px}
.mm-ch{display:flex;align-items:center;gap:10px;padding:9px 10px;border-radius:6px;font-size:19px}
.mm-ch img{width:24px;height:24px;border-radius:50%}
.mm-ch i{width:24px;height:24px;border-radius:50%;background:#3E5687;display:inline-block}
.mm-ch.on{background:rgba(255,255,255,.14);color:#fff;font-weight:700}
.mm-main{flex:1;display:flex;flex-direction:column}
.mm-head{display:flex;align-items:center;gap:12px;padding:18px 26px;border-bottom:1px solid #E6E7EA;font-size:22px}
.mm-head img{width:34px;height:34px;border-radius:50%}
.mm-head span{font-size:13px;font-weight:700;background:#E6E7EA;color:#5B5F68;padding:2px 7px;border-radius:4px}
.mm-msgs{flex:1;padding:22px 26px;display:flex;flex-direction:column;gap:26px}
.msg{display:flex;gap:16px}
.av{width:44px;height:44px;border-radius:50%;flex:none;display:flex;align-items:center;justify-content:center;font-weight:700}
.av.u{background:#E3B341;color:#1B1D22}
.who{font-weight:700;font-size:20px}.who time{font-weight:400;color:#8A8F98;font-size:16px;margin-inline-start:10px}
.msg p{margin-top:6px;line-height:1.5;font-size:21px}
.msg table{border-collapse:collapse;margin:14px 0 6px;font-size:19px;width:560px}
.msg th{text-align:right;font-weight:700;color:#5B5F68;border-bottom:1px solid #D9DBE0;padding:7px 10px}
.msg td{padding:7px 10px;border-bottom:1px solid #EEF0F2;font-family:'Mono','OS',monospace;font-size:18px;text-align:right}
.msg td.hot{color:#C2410C;font-weight:700}
.msg .ev{color:#5B5F68;font-size:18px}
.msg .rec{background:#F3F6FB;border-radius:6px;padding:10px 14px;font-size:20px}
.mm-input{margin:0 26px 24px;border:1px solid #D9DBE0;border-radius:8px;padding:14px 18px;color:#8A8F98;font-size:19px}
/* K2: incident replay */
.k2{background:#F4F3EF;color:#141414}
.k2 h2{position:absolute;right:140px;top:120px;font-size:96px;font-weight:800;letter-spacing:-.02em}
.k2-sub{position:absolute;right:140px;top:250px;font-size:32px;color:#6A6A66}
.k2-row{position:absolute;right:140px;left:140px;display:grid;grid-template-columns:300px 1fr;align-items:start;gap:40px}
.k2-row:nth-of-type(1){top:400px}.k2-row:nth-of-type(2){top:600px}
.lbl b{display:block;font-size:34px;font-weight:700}
.lbl em{display:block;font-style:normal;font-size:30px;margin-top:8px;color:#6A6A66}.lbl em span{font:400 64px 'Mono';letter-spacing:-.03em;color:#141414}
.k2-row:nth-of-type(2) .lbl em span{color:#D9480F}
.trk{position:relative;height:190px;border-top:1px solid #141414}
.bar{position:absolute;right:0;top:-6px;height:12px;background:#BDBDB7}
.trk.after .bar{background:#D9480F}
.pt{position:absolute;top:-14px;transform:translateX(50%);white-space:nowrap;text-align:center}
.pt::before{content:"";display:block;width:2px;height:var(--tick);background:#141414;margin:0 auto 10px}
.pt[style*="text-align:right"]::before{margin:0 0 10px auto}.pt[style*="text-align:left"]::before{margin:0 auto 10px 0}
.pt time{display:block;font:400 22px 'Mono'}
.pt span{display:block;font-size:20px;color:#3A3A37;margin-top:4px;line-height:1.3}
.k2-axis{position:absolute;right:480px;left:140px;bottom:150px;display:flex;justify-content:space-between;font:400 20px 'Mono';color:#8A8A85;border-top:1px dashed #BDBDB7;padding-top:10px}
.k2 .eg{right:140px;bottom:70px}
/* K3: blueprint */
.k3{background:#0B1622;color:#D6E2EE}
.k3 h2{position:absolute;right:140px;top:110px;font-size:80px;font-weight:700}
.bp{position:absolute;right:140px;left:140px;top:300px;display:grid;grid-template-columns:290px 1fr 290px;gap:190px}
.col{display:flex;flex-direction:column;gap:22px}
.cap{font-size:20px;color:#7FA3C4;margin-bottom:8px;border-bottom:1px solid #22384F;padding-bottom:10px}
.nd{border:1px solid #3B5A78;padding:14px 18px;font:400 24px 'Mono','OS';color:#D6E2EE}
.nd.dim{opacity:.5;border-style:dashed}
.pod{border:2px solid #E8F0F7;padding:34px;background:rgba(232,240,247,.04);min-height:362px}
.pod-h{font-size:56px;font-weight:800;color:#fff}
.pod-g{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:26px}
.pod-g span{border:1px solid #3B5A78;padding:12px 14px;font:400 22px 'Mono','OS'}
.pod-f{margin-top:26px;font-size:22px;color:#7FA3C4}
.nd.side{margin-top:28px;border-style:dashed;color:#7FA3C4;font-family:'OS'}
.wires{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
.wires path{stroke:#3B5A78;stroke-width:1.5;fill:none}.wires .dim{stroke-dasharray:6 6;opacity:.6}
"""


def main():
    html = f"""<!DOCTYPE html><html lang="he" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Rafiki · concepts</title>
<style>{FONTS}{BASE}{CSS}</style></head><body><main class="deck">{K1}{K2}{K3}</main>{FIT}</body></html>"""
    (OUT / "concepts.html").write_text(html, encoding="utf-8")
    from playwright.sync_api import sync_playwright
    (OUT / "png").mkdir(exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1920, "height": 1080})
        pg.goto((OUT / "concepts.html").as_uri() + "?render=1")
        pg.wait_for_timeout(400)
        for i, el in enumerate(pg.query_selector_all(".slide"), 1):
            el.screenshot(path=str(OUT / "png" / f"K{i}.png"))
        b.close()
    print("ok")


if __name__ == "__main__":
    main()
