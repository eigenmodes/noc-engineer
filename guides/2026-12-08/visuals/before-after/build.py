from coati import coati
html = f'''<!doctype html><html lang="he" dir="rtl"><head><meta charset="utf-8"><style>
:root{{--paper:#F7F1E8;--card:#FCF9F3;--ink:#221913;--ink2:#3B2E25;--body:#5A4A3D;--mute:#76655A;--accent:#AD4A0B;--gold:#A2834F;--line:#DDD0BC;--ok:#2E6A49;--bad:#9C3B22;--dark:#19120E}}
*{{margin:0;padding:0;box-sizing:border-box}}
body{{width:1920px;height:1080px;background:var(--paper);font-family:'Liberation Sans',Arial,sans-serif;color:var(--body);padding:70px 96px 60px;display:flex;flex-direction:column;gap:34px}}
.kicker{{font-size:24px;font-weight:700;letter-spacing:2px;color:var(--accent)}}
h1{{font-family:'FreeSerif',Georgia,serif;font-size:62px;font-weight:700;color:var(--ink);line-height:1.1}}
.cols{{flex:1;display:flex;gap:40px}}
.panel{{flex:1;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:34px 38px;display:flex;flex-direction:column;gap:22px;position:relative}}
.panel.before{{border-top:6px solid var(--bad)}} .panel.after{{border-top:6px solid var(--ok)}}
.tag{{font-size:22px;font-weight:700;letter-spacing:1px}} .before .tag{{color:var(--bad)}} .after .tag{{color:var(--ok)}}
.top{{display:flex;gap:26px;align-items:flex-start}}
.top svg{{width:230px;height:230px;flex:none}}
h2{{font-family:'FreeSerif',Georgia,serif;font-size:40px;color:var(--ink);line-height:1.15}}
.sub{{font-size:24px;color:var(--mute);line-height:1.35;margin-top:8px}}
ol{{list-style:none;display:flex;flex-direction:column;gap:14px;margin-top:6px}}
li{{display:flex;gap:14px;align-items:center;font-size:26px;color:var(--ink2)}}
li .n{{flex:none;width:36px;height:36px;border-radius:50%;background:#F1DED6;color:var(--bad);font-weight:700;font-size:19px;display:flex;align-items:center;justify-content:center}}
li .sys{{font-weight:700;color:var(--ink);direction:ltr;unicode-bidi:isolate}}
.foot{{margin-top:auto;font-size:24px;font-weight:700;color:var(--ink);border-top:1px solid var(--line);padding-top:16px}}
.foot span{{color:var(--bad)}} .after .foot span{{color:var(--ok)}}
.chat{{display:flex;flex-direction:column;gap:14px}}
.q{{align-self:flex-start;background:#EEE4D4;border-radius:16px 16px 16px 4px;padding:12px 20px;font-size:24px;color:var(--ink)}}
.a{{display:flex;gap:14px;align-items:flex-start}}
.a img{{width:58px;height:58px;border-radius:50%;flex:none;border:2px solid var(--accent)}}
.bub{{background:#fff;border:1px solid var(--line);border-radius:16px 4px 16px 16px;padding:14px 20px;font-size:23px;line-height:1.5;color:var(--ink2);flex:1}}
.bub b{{color:var(--ink)}} .bub .l{{direction:ltr;unicode-bidi:isolate;font-weight:700;color:var(--accent)}}
.par{{display:flex;gap:10px;flex-wrap:wrap;align-items:center;font-size:21px;color:var(--mute)}}
.chip{{font-size:20px;font-weight:700;color:var(--ok);background:#E4EFE7;border-radius:30px;padding:5px 16px;direction:ltr;unicode-bidi:isolate}}
.path{{display:flex;align-items:center;gap:8px;font-size:20px;font-weight:700;color:var(--mute)}}
.path .st{{border:1px solid var(--line);border-radius:8px;padding:6px 12px;background:var(--paper);direction:ltr;unicode-bidi:isolate}}
.path .hot{{background:var(--accent);color:#fff;border-color:var(--accent)}}
.path .ar{{color:var(--gold)}}
.note{{position:absolute;left:38px;top:30px;font-size:18px;color:var(--mute)}}
</style></head><body>
<div><p class="kicker">חקירת תקלה</p><h1>לפני ואחרי Rafiki</h1></div>
<div class="cols">
 <div class="panel before">
  <div class="top"><div><p class="tag">לפני</p><h2>התורן מחפש לבד</h2><p class="sub">לקוח מדווח שאין נתונים. התורן פותח מערכת אחרי מערכת ומחבר את התמונה בראש.</p></div>{coati("stressed")}</div>
  <ol>
   <li><span class="n">1</span><span>מסתכל על ההתראה ב-<span class="sys">Grafana</span></span></li>
   <li><span class="n">2</span><span>מחפש לוגים ב-<span class="sys">ECK</span></span></li>
   <li><span class="n">3</span><span>בודק הרמטיות וצימוד במערכת החוקים</span></li>
   <li><span class="n">4</span><span>בודק קווים ב-<span class="sys">Keysight</span> וכתיבה ל-<span class="sys">Kafka</span></span></li>
   <li><span class="n">5</span><span>שואל בערוץ אם מישהו מכיר את זה</span></li>
   <li><span class="n">6</span><span>כותב ממצאים ב-<span class="sys">Jira</span> ידנית</span></li>
  </ol>
  <p class="foot"><span>ידני, צעד אחרי צעד.</span> הידע נשאר בראש של התורן.</p>
 </div>
 <div class="panel after">
  <p class="note">דוגמה להמחשה</p>
  <div class="top"><div><p class="tag">עם Rafiki</p><h2>שאלה אחת, תשובה עם מיקום</h2><p class="sub">Rafiki בודק את המערכות במקביל ומחזיר איפה התקלה במסלול, עם ראיות.</p></div>{coati("calm")}</div>
  <div class="chat">
   <p class="q">לקוח X לא מקבל נתונים מאתמול, מה קורה?</p>
   <div class="a"><img src="rafiki-logo.png"><p class="bub"><b>איפה:</b> <span class="l">In drop</span> בפורט 3 בשרת <span class="l">PA-12</span><br><b>ראיות:</b> גרף <span class="l">Grafana</span> ולוגים מ-<span class="l">ECK</span><br><b>נבדק ותקין:</b> קווי <span class="l">Keysight</span>, חוקים, <span class="l">Kafka</span><br><b>Jira:</b> נוספה הערה עם הממצאים</p></div>
  </div>
  <div class="par">בדק במקביל: <span class="chip">Grafana</span><span class="chip">ECK</span><span class="chip">Rules</span><span class="chip">Keysight</span><span class="chip">Jira</span></div>
  <div class="path"><span class="st">ND Bezeq</span><span class="ar">◂</span><span class="st">Keysight</span><span class="ar">◂</span><span class="st hot">PA / TBK</span><span class="ar">◂</span><span class="st">Rule</span><span class="ar">◂</span><span class="st">Kafka</span></div>
  <p class="foot"><span>אוטומטי ובמקביל.</span> כל תשובה קשורה למסלול התעבורה.</p>
 </div>
</div>
</body></html>'''
open("before-after.html", "w").write(html)
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width":1920,"height":1080}, device_scale_factor=2)
    pg.goto("file:///home/claude/rafiki-visuals/before-after.html"); pg.wait_for_timeout(300)
    over = pg.evaluate("() => [...document.querySelectorAll('.panel')].map(e => e.scrollHeight - e.clientHeight)")
    print("overflow", over)
    pg.screenshot(path="rafiki-before-after.png"); b.close()
