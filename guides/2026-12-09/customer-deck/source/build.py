# Builds the Rafiki customer deck: one offline HTML file (images inlined), arrow keys, P = print to PDF.
# Slides 1-3 reuse the architecture deck's slides as they are; the new slides use native RTL (scoped to .nx).
# Field examples (last slide) load from ./screenshots/ next to the HTML, so they can be added without a rebuild.
import base64, json, re, pathlib, sys
EXEC = len(sys.argv) > 1 and sys.argv[1] == 'exec'  # senior-management variant: simple architecture + one security slide
ROOT = pathlib.Path(__file__).resolve().parent
ARCH = ROOT / 'arch'
A = ROOT / 'assets'
def uri(name):
    mime = 'image/jpeg' if name.endswith('.jpg') else 'image/png'
    return f'data:{mime};base64,' + base64.b64encode((A / name).read_bytes()).decode()
LOGO, MAP, ROLES, BA = uri('rafiki-logo.png'), uri('arch-map-he.png'), uri('roles.jpg'), uri('before-after.jpg')
FOOT = '<div class="foot" dir="ltr"><p class="pg"></p><p>Rafiki · NOC</p></div>'
def head(k, t): return f'<div class="head"><p class="kicker">{k}</p><h2>{t}</h2></div>'
def en(s): return f'<span class="en">{s}</span>'

# ---- slides 1-3 from the architecture deck ----
cover = (ARCH / 'slides/cover.html').read_text()
cover = cover.replace('<p class="cs">Architecture</p>', '<p class="cs">by Team Meteor</p>')
cover = cover.replace('<p class="cm">December 2026</p>\n<p class="cm sep">Read-only</p>\n<p class="cm sep end">Hermes Agent v0.22.5</p>',
                      '<p class="cm">December 2026</p>\n<p class="cm sep">24/7</p>\n<p class="cm sep end">NOC</p>')
learn = (ARCH / 'slides/learn.html').read_text().replace('Rafiki · NOC Agent Architecture', 'Rafiki · NOC')
amap = (ARCH / 'slides/map.html').read_text()


# ---- 4. hats ----
hats = [("01", "שירות לקוחות", "מתארים לו את הבעיה בהודעה. הוא בודק את המערכות ומחזיר איפה הבעיה, ממתי היא קיימת ועל סמך מה."),
        ("02", "ניטור אנומליות", "כל שעה בודק את המדדים המרכזיים מול שבוע שעבר. כשמשהו חורג, אנחנו יודעים, לפעמים לפני שהרגשתם."),
        ("03", "דוחות ותובנות", "כל בוקר ב-09:00 הצוות מקבל סיכום: מה חרג, מה טופל ומה עדיין פתוח. אף תקלה לא נשכחת."),
        ("04", "טיפול בתקלות", f"פתחתם משימה ב-{en('Jira')}? הוא חוקר אותה ומוסיף למשימה את ממצאי החקירה.")]
hat_cards = ''.join(f'<div class="hc"><p class="num">{n}</p><div><h3>{h}</h3><p class="txt">{d}</p></div></div>' for n, h, d in hats)
s_hats = f'''<section id="hats" class="nx">
{head("מה הוא עושה", "סוכן אחד, ארבעה כובעים")}
<div class="hats"><div class="hgrid">{hat_cards}</div><img class="roles" src="{ROLES}" alt="ארבעת התפקידים של Rafiki"></div>
{FOOT}</section>'''

# ---- 5. journey ----
stops = [("לפני כשנה", "יצאנו לדרך", "למדנו את עולם סוכני ה-AI והתחלנו לבנות.", False),
         ("הסוכן הראשון", en("CrewAI"), f"התראה מ-{en('Grafana')} מפעילה חקירה, והממצאים נפתחים כמשימה ב-{en('Jira')}.", False),
         ("החודש האחרון", en("Hermes"), "תהליך למידה ובנייה: עברנו לפלטפורמה שלומדת ומשתפרת עם הזמן.", False),
         ("היום", en("Rafiki"), "מזהה אנומליות ומאתר את התקלה לפני שההתראה קופצת.", True)]
stop_html = ''.join(f'<div class="stop{" now" if now else ""}"><div class="dot"></div><p class="when">{w}</p><h3>{t}</h3><p class="txt">{d}</p></div>' for w, t, d, now in stops)
s_journey = f'''<section id="journey" class="nx">
{head("הדרך שלנו", "כמעט שנה בדרך")}
<div class="tline"><div class="track"></div>{stop_html}</div>
<p class="jband">מסוכן שמגיב להתראה, <span class="hi">לסוכן שמזהה את התקלה לפני ההתראה.</span></p>
{FOOT}</section>'''

# ---- 6. then vs now ----
rows = [("מתי הוא מתחיל", f"כשהתראה מ-{en('Grafana')} קופצת", "לפני ההתראה: סריקת אנומליות כל שעה"),
        ("מי מפעיל אותו", "התראה", f"שאלה ב-{en('Mattermost')} או משימה ב-{en('Jira')}"),
        ("מה מקבלים", "אוסף מסקנות מהכלים שרצו", "איפה התקלה במסלול, ממתי, ועל סמך מה"),
        ("איך הוא חוקר", "תסריט קבוע של סוכנים", f"חקירה גמישה לפי {en('skills')} של הצוות"),
        ("לאורך זמן", "נשאר כמו שנכתב", "לומד ומשתפר מכל תקלה שנפתרה"),
        ("למי פונים קודם", "ישר לצוות מטאור", "ל-Rafiki, ולמטאור רק כשצריך")]
trs = ''.join(f'<div class="tr"><p class="rk">{k}</p><p class="then">{a}</p><p class="nowc">{b}</p></div>' for k, a, b in rows)
s_compare = f'''<section id="compare" class="nx">
{head("הטכנולוגיה", f"מ-{en('CrewAI')} ל-{en('Rafiki')}: איך הסוכן התפתח")}
<div class="cmp"><div class="tr th"><p class="rk"></p><p class="then">אז · {en("CrewAI")}</p><p class="nowc">היום · {en("Rafiki")}</p></div>{trs}</div>
{FOOT}</section>'''

# ---- 6b. value: then and now ----
vals = [("עצמאות ללקוחות", "כל שאלה הגיעה לצוות מטאור", "הלקוח שואל את Rafiki ומקבל תשובה בעצמו"),
        ("שעות תחקור", "שעות של חקירה ידנית בין מערכות", "חוסך שעות עבודה: הבדיקות רצות במקביל"),
        ("מענה ללקוח", "הלקוח מחכה שמישהו יתפנה", "מענה מהיר, בכל שעה"),
        ("זמן טיפול", "התקלה עוברת בין אנשים עד שמוצאים איפה", "מגיעים ישר למיקום, וזמן הטיפול מתקצר")]
vr = ''.join(f'<div class="vr"><p class="vk">{k}</p><p class="vthen">{a}</p><p class="varr">←</p><p class="vnow">{b}</p></div>' for k, a, b in vals)
s_value = f'''<section id="value" class="nx">
{head("מה זה נותן לכם", "עצמאות, מענה מהיר ופחות זמן טיפול")}
<div class="vals"><div class="vr vh"><p class="vk"></p><p class="vthen">בלי Rafiki</p><p class="varr"></p><p class="vnow">עם Rafiki</p></div>{vr}</div>
<div class="tier">
 <div class="ts"><p class="tn">1</p><div><p class="tt">הלקוח</p><p class="td">שואל בעצמו</p></div></div>
 <p class="tarr">←</p>
 <div class="ts hot"><p class="tn">2</p><div><p class="tt">{en("Rafiki")}</p><p class="td">שכבת מענה ראשונה, מיד</p></div></div>
 <p class="tarr">←</p>
 <div class="ts"><p class="tn">3</p><div><p class="tt">צוות מטאור</p><p class="td">רק כשצריך, עם הממצאים ביד</p></div></div>
</div>
{FOOT}</section>'''

# ---- 7. before / after ----
s_ba = f'<section id="beforeafter" class="nx full"><img src="{BA}" alt="לפני ואחרי Rafiki: התורן אבוד בין לוחות הניטור, והיום שאלה אחת ב-Mattermost"></section>'

# ---- 8. how to reach ----
s_reach = f'''<section id="reach" class="nx">
{head("איך פונים", "פשוט שואלים")}
<div class="reach">
 <div class="ways three">
  <div class="way"><p class="wk">{en("Mattermost")}</p><h3>הודעה פרטית</h3><p class="txt">כותבים לו כמו שכותבים לתורן. הוא בודק ומחזיר תשובה עם ראיות.</p></div>
  <div class="way"><p class="wk">{en("Jira")}</p><h3>משימה</h3><p class="txt">פותחים משימה כרגיל. הוא חוקר אותה ומוסיף למשימה את הממצאים.</p></div>
  <div class="way"><p class="wk">{en("Claude Code")}</p><h3>{"למהנדסי הצוות" if EXEC else "לצוות ה-NOC"}</h3><p class="txt">{"שואלים מתוך הטרמינל, באמצע העבודה." if EXEC else "הצוות שלנו שואל אותו גם מתוך הטרמינל."}</p><p class="cmdl">$ claude --model rafiki</p></div>
  <div class="tip"><p class="tk">כדי לקבל תשובה מהר יותר, כדאי לציין</p><p class="txt">איזה לקוח או ספקית · איזה שרת · ממתי זה קורה</p></div>
 </div>
 <div class="chat">
  <p class="who">את/ה</p><p class="qb"><span class="en">@Rafiki</span> יש לנו ירידה בתוצר מהבוקר, מה קורה?</p>
  <div class="ab"><img src="{LOGO}" alt=""><div><p class="who">{en("Rafiki")}</p><p class="abub">בודק את הנתונים, הלוגים והקווים.<br>אחזור עם המיקום המדויק והראיות.</p></div></div>
 </div>
</div>
{FOOT}</section>'''

# ---- 9. principles ----
pr = [("קריאה בלבד", "לא משנה דבר בסביבת הייצור."),
      ("ראיה לכל ממצא", "גרף, שאילתה או לוג. לא ניחושים."),
      ("אומר \"לא יודע\"", "כשאין נתונים, הוא אומר זאת ולא ממציא."),
      ("גישה מבוקרת", "רק משתמשים מורשים יכולים לדבר איתו."),
      ("שכבת מענה ראשונה", "עונה מיד, לפני שהפנייה מגיעה לצוות."),
      ("תחת ניטור", "כל שיחה מתועדת, והזמינות נמדדת כל הזמן.")]
s_pr = f'''<section id="principles" class="nx">
{head("העקרונות שלו", "אפשר לסמוך עליו")}
<div class="pgrid">{''.join(f'<div class="pc"><p class="ck">✓</p><h3>{t}</h3><p class="txt">{d}</p></div>' for t, d in pr)}</div>
{FOOT}</section>'''

# ---- 10. next ----
nx = [("01", "בדיקות איכות קבועות", "סט שאלות קבוע שבודק שהתשובות נשארות מדויקות אחרי כל שינוי."),
      ("02", "סביבת ניסוי נפרדת", "יכולות חדשות נבדקות בסביבה מבודדת לפני שהן מגיעות אליכם."),
      ("03", "עוד ידע מהשטח", "כל תקלה שנפתרת הופכת לידע שהוא משתמש בו בפעם הבאה.")]
s_next = f'''<section id="next" class="nx dk">
{head("מה הלאה", "ממשיכים לשפר")}
<div class="nrow">{''.join(f'<div class="nc"><p class="num">{n}</p><h3>{t}</h3><p class="txt">{d}</p></div>' for n, t, d in nx)}</div>
{FOOT}</section>'''

# ---- 11. field examples ----
ex = [("1", "שירות לקוחות", "1-customer-service.png", "שאלה בצ׳אט ותשובה עם ראיות"),
      ("2", "ניטור אנומליות", "2-anomaly-monitoring.png", "התראה על חריגה בערוץ הצוות"),
      ("3", "דוחות ותובנות", "3-daily-report.png", "סיכום הבוקר של 09:00"),
      ("4", "טיפול בתקלות", "4-incident-handling.png", f"ממצאי חקירה במשימת {en('Jira')}")]
frames = ''.join(f'''<div class="ex"><p class="exh"><span class="exn">{n}</span>{r}</p>
<div class="frame"><img src="screenshots/{f}" alt="{r}" onerror="this.remove()"><p class="ph">צילום מסך<br><span class="en">screenshots/{f}</span></p></div>
<p class="cap">{c}</p></div>''' for n, r, f, c in ex)
s_ex = f'''<section id="examples" class="nx">
{head("מהשטח", "ככה זה נראה בפועל")}
<div class="exs">{frames}</div>
{FOOT}</section>'''


# ---- exec: simplified architecture ----
def chips(items, cls="chip"): return ''.join(f'<p class="{cls}"><span class="en">{t}</span></p>' for t in items)
SRC = [("🔥", "Prometheus", "metrics"), ("📊", "Grafana", "alerts"), ("📜", "ECK", "logs"),
       ("🔀", "Kafka", "write rate"), ("📡", "Keysight", "traffic"), ("🧩", "NetClass", "rules"),
       ("♟️", "Bishop / Gambit", ""), ("🎫", "Jira", "tickets"), ("📘", "Confluence", "docs")]
srcs = ''.join(f'<div class="st"><p class="si">{i}</p><div><p class="s-n"><span class="en">{n}</span></p>' + (f'<p class="s-d"><span class="en">{d}</span></p>' if d else '') + '</div></div>' for i, n, d in SRC)
s_arch = f"""<section id="arch" class="nx">
{head("ארכיטקטורה", "איך זה עובד")}
<div class="arch">
 <div class="anode"><p class="ah">פניות</p><div class="ach">{chips(["Mattermost", "Jira", "Claude Code"])}</div></div>
 <p class="aarr">←</p>
 <div class="acore"><img src="{LOGO}" alt=""><h3>{en("Rafiki")}</h3><div class="ach dk">{chips(["Hermes Agent", "Skills", "LLM"])}</div></div>
 <p class="aarr">↔</p>
 <div class="anode src"><p class="ah">מקורות מידע</p><p class="ro">Read-only</p><div class="sgr">{srcs}</div></div>
</div>
<div class="aout"><p class="ah2">תשובה עם מיקום וראיות</p><p class="aarr sm">←</p><div class="ach row">{chips(["Mattermost", "Jira", "Claude Code", "Daily Report"])}</div></div>
{FOOT}</section>"""

# ---- exec: one security slide ----
sec = [("קריאה בלבד", f"רואה את המערכות, לא משנה אותן. ב-{en('Jira')} רק מוסיף תגובה עם ממצאים.", False),
       ("פקודות חסומות", "רשימה של פקודות כתיבה ומחיקה שחסומות תמיד, גם כשאין אדם שמאשר.", False),
       ("כלים ייעודיים", "עובד רק עם הכלים שבנינו לו, לקריאה בלבד. כלים כלליים כמו הרצת קוד וגלישה כבויים.", False),
       ("אישור אדם", "פעולה רגישה ממתינה לאישור. במשימות מתוזמנות היא נחסמת.", False),
       ("רק מורשים", "רק משתמשים מוגדרים מדברים איתו. פקודות ניהול רק למנהלי המערכת.", False),
       ("הכל מתועד", "כל שיחה נרשמת, ומידע רגיש מוסתר ברישום.", False),
       ("סודות מחוץ לקוד", "מפתחות וסיסמאות שמורים בנפרד מהקוד ומה-skills.", False),
       ("גיבוי", f"בסיס הנתונים מגובה ל-{en('Artifactory')}, וההגדרות וה-skills ל-{en('Git')}.", False),
       (en("NetworkPolicy"), "Rafiki ידבר רק עם המערכות שהוא צריך, ולא עם שום דבר אחר.", True)]
s_sec = f'''<section id="security" class="nx">
{head("אבטחה ובקרה", "רואה הכל, לא משנה כלום")}
<div class="sgrid3">{''.join(f'<div class="sc{" planned" if pl else ""}"><div class="sch"><h3>{t}</h3>' + ('<p class="ptag">מתוכנן</p>' if pl else '<p class="ck">✓</p>') + f'</div><p class="txt">{d}</p></div>' for t, d, pl in sec)}</div>
<p class="jband">ההגנה יושבת בהרשאות ובהגדרות, <span class="hi">לא בבקשה מהמודל.</span></p>
{FOOT}</section>'''

new_css = '''
.nx{direction:rtl}
.nx p,.nx h2,.nx h3{text-align:right}
.nx .en{direction:ltr;unicode-bidi:isolate}
.nx .foot p.pg{text-align:left}
/* hats */
.hats{flex:1;display:flex;gap:44px;align-items:stretch;min-height:0}
.hgrid{flex:1;display:grid;grid-template-columns:1fr 1fr;grid-auto-rows:1fr;gap:24px}
.hc{background:var(--card);border:1px solid var(--line);border-top:3px solid var(--accent);border-radius:6px;padding:28px 30px;display:flex;flex-direction:column;gap:10px}
.hc .num{font-size:48px}
.hc h3{margin-bottom:6px}
.hc .txt{font-size:25px;line-height:1.45}
.roles{width:760px;height:600px;object-fit:cover;border-radius:10px;border:1px solid var(--line);flex:none}
/* journey */
.tline{position:relative;display:grid;grid-template-columns:repeat(4,1fr);gap:44px;margin-top:70px}
.track{position:absolute;right:22px;left:22px;top:21px;height:3px;background:linear-gradient(to left,var(--line),var(--accent))}
.stop{position:relative;display:flex;flex-direction:column;gap:10px}
.stop .dot{width:44px;height:44px;border-radius:50%;background:var(--paper);border:3px solid var(--gold);margin-bottom:22px}
.stop.now .dot{background:var(--accent);border-color:var(--accent);box-shadow:0 0 0 10px rgba(173,74,11,.15)}
.stop .when{font-size:28px;font-weight:700;letter-spacing:1px;color:var(--gold)}
.stop.now .when{color:var(--accent)}
.stop h3{font-size:60px}
.stop .txt{font-size:29px;line-height:1.45}
.nx .jband{margin-top:auto;font-family:'Frank Ruhl Libre','David','Times New Roman',serif;font-size:44px;font-weight:700;color:var(--ink);border-top:2px solid var(--ink);padding-top:26px}
.nx .jband .hi{color:var(--accent)}
/* compare */
.cmp{display:flex;flex-direction:column;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 40px}
.tr{display:grid;grid-template-columns:300px 1fr 1fr;gap:40px;align-items:center;padding:20px 0;border-bottom:1px solid var(--line)}
.tr:last-child{border-bottom:none}
.tr.th{border-bottom:2px solid var(--ink);padding:18px 0 14px}
.tr .rk{font-size:26px;font-weight:700;color:var(--ink)}
.tr .then{font-size:27px;color:var(--mute)}
.tr .nowc{font-size:27px;font-weight:600;color:var(--ink2);border-right:4px solid var(--ok);padding-right:18px}
.tr.th .then{font-size:30px;font-weight:700;color:#9C3B22}
.tr.th .nowc{font-size:30px;font-weight:700;color:var(--ok);border-right:none;padding-right:22px}
/* value */
.vals{display:flex;flex-direction:column;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:6px 40px}
.vr{display:grid;grid-template-columns:280px 1fr 50px 1fr;gap:28px;align-items:center;padding:30px 0;border-bottom:1px solid var(--line)}
.vr:last-child{border-bottom:none}
.vr.vh{border-bottom:2px solid var(--ink);padding:14px 0 10px}
.vr.vh .vthen{font-size:28px;font-weight:700;color:#9C3B22;text-decoration:none}
.vr.vh .vnow{font-size:28px;font-weight:700;color:var(--ok)}
.vk{font-size:31px;font-weight:700;color:var(--ink)}
.vthen{font-size:29px;color:var(--mute)}
.varr{font-size:30px;color:var(--gold);text-align:center !important}
.vnow{font-size:31px;font-weight:600;color:var(--ink2)}
.tier{margin-top:auto;display:flex;align-items:stretch;gap:18px}
.ts{flex:1;display:flex;gap:18px;align-items:center;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:20px 26px}
.ts.hot{background:var(--accent);border-color:var(--accent)}
.ts.hot .tt,.ts.hot .td,.ts.hot .tn{color:#fff}
.tn{font-family:'Frank Ruhl Libre','David',serif;font-size:56px;font-weight:300;color:var(--gold);line-height:1}
.tt{font-size:30px;font-weight:700;color:var(--ink)}
.td{font-size:24px;color:var(--body)}
.tarr{font-size:34px;color:var(--gold);align-self:center}
/* exec architecture */
.arch{flex:1;display:flex;align-items:stretch;gap:30px;min-height:0}
.anode{flex:1;background:var(--card);border:1px solid var(--line);border-radius:12px;padding:28px 24px;display:flex;flex-direction:column;gap:22px}
.ah{font-size:32px;font-weight:700;color:var(--ink);display:flex;gap:14px;align-items:center}
.anode .ro{align-self:flex-start;margin-top:-10px;font-size:20px;font-weight:700;color:var(--ok);background:#E4EFE7;border-radius:30px;padding:4px 14px;direction:ltr}
.ach{display:flex;flex-direction:column;gap:12px}
.ach .chip{font-size:28px;font-weight:600;color:var(--ink2);background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:12px 20px;text-align:right}
.ach.row{flex-direction:row;gap:14px}
.ach.dk{flex-direction:row;gap:12px;justify-content:center}
.ach.dk .chip{font-size:24px;color:var(--dInk);background:transparent;border-color:var(--dLine);border-radius:30px;padding:6px 18px}
.aarr{align-self:center;font-size:52px;color:var(--gold)}
.aarr.sm{font-size:36px}
.acore{width:500px;flex:none;background:linear-gradient(160deg,#231914,#120D0A);border-radius:14px;padding:40px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px}
.acore img{width:190px;height:190px;border-radius:50%;border:3px solid var(--accentLt)}
.acore h3{color:var(--dInk);font-size:76px;text-align:center !important}
.aout{display:flex;gap:22px;align-items:center;background:var(--card);border:1px solid var(--line);border-right:5px solid var(--ok);border-radius:10px;padding:18px 30px}
.aout .ah2{font-size:30px;font-weight:700;color:var(--ok)}
.aout .chip{font-size:24px;padding:8px 18px}
.anode.src{flex:2.3}
.anode{min-width:0}
.st>div{min-width:0}
.anode:not(.src){flex:1}
.anode:not(.src) .chip{font-size:24px !important}
.sgr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px}
.st{display:flex;gap:12px;align-items:center;background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:14px 14px}
.st .si{font-size:30px;line-height:1;width:44px;height:44px;display:flex;align-items:center;justify-content:center;background:#fff;border:1px solid var(--line);border-radius:10px;flex:none;text-align:center !important}
.st .s-n{font-size:21px;font-weight:700;color:var(--ink);line-height:1.15}
.st .s-d{font-size:18px;color:var(--mute)}
.acore{width:360px !important}
.acore img{width:160px !important;height:160px !important}
.acore h3{font-size:64px !important}
.ach.dk{flex-wrap:wrap}
#security .jband{font-size:38px;padding-top:20px}
.sgrid3{display:grid;grid-template-columns:repeat(3,1fr);gap:18px}
.sc{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:26px 28px;display:flex;flex-direction:column;gap:6px}
.sc.planned{border:2px dashed var(--accentLt);background:#FBF3EA}
.sch{display:flex;justify-content:space-between;align-items:center;gap:12px}
.sch h3{font-size:32px}
.sc .txt{font-size:22px;line-height:1.4}
.sc .ck{width:38px;height:38px;border-radius:50%;background:#E4EFE7;color:var(--ok);font-size:20px;font-weight:700;display:flex;align-items:center;justify-content:center;flex:none;text-align:center !important}
.ptag{font-size:19px;font-weight:700;color:var(--accent);background:#F6E3D3;border-radius:20px;padding:4px 14px;flex:none}
#security .pgrid{flex:none;grid-auto-rows:auto}
#security .pc{padding:28px 34px;gap:10px}
#security .pc h3{font-size:40px}
#security .pc .txt{font-size:26px}
/* full image */
.nx.full{padding:0}
.nx.full img{width:1920px;height:1080px;object-fit:cover;display:block}
/* reach */
.reach{flex:1;display:flex;gap:70px;align-items:stretch}
.ways{flex:1;display:flex;flex-direction:column;gap:26px}
.way{background:var(--card);border:1px solid var(--line);border-right:4px solid var(--accent);border-radius:6px;padding:34px 36px;display:flex;flex-direction:column;gap:10px}
.way h3{font-size:44px}
.way .txt,.tip .txt{font-size:29px}
.wk{font-size:22px;font-weight:700;letter-spacing:1px;color:var(--accent)}
.tip{padding:6px 4px;display:flex;flex-direction:column;gap:6px}
.tip .tk{font-size:26px;font-weight:700;color:var(--gold)}
.ways.three{gap:12px}
.ways.three .way{padding:16px 30px;gap:4px}
.ways.three .way h3{font-size:32px}
.ways.three .way .txt{font-size:24px}
.ways.three .tip{padding:0 4px}
.ways.three .tip .tk{font-size:24px}
.ways.three .tip .txt{font-size:26px}
.nx .cmdl{font-family:'JetBrains Mono',Consolas,'DejaVu Sans Mono',monospace;font-size:24px;color:var(--accent);direction:ltr;text-align:right}
.chat{width:760px;flex:none;background:#fff;border:1px solid var(--line);border-radius:14px;padding:48px 44px;display:flex;flex-direction:column;justify-content:center;gap:14px;box-shadow:0 18px 40px rgba(34,25,19,.08)}
.chat .who{font-size:22px;font-weight:700;color:var(--mute)}
.qb{align-self:flex-start;background:#EEE4D4;border-radius:18px 18px 18px 4px;padding:20px 28px;font-size:31px;color:var(--ink);margin-bottom:22px}
.ab{display:flex;gap:16px;align-items:flex-start}
.ab img{width:84px;height:84px;border-radius:50%;border:2px solid var(--accent);flex:none}
.abub{background:var(--paper);border:1px solid var(--line);border-radius:4px 18px 18px 18px;padding:20px 28px;font-size:30px;line-height:1.5;color:var(--ink2);margin-top:8px}
/* principles */
.pgrid{flex:1;display:grid;grid-template-columns:repeat(3,1fr);grid-auto-rows:1fr;gap:28px}
.pc{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:40px 40px;display:flex;flex-direction:column;justify-content:center;gap:14px}
.pc h3{font-size:44px}
.pc .txt{font-size:29px}
.pc .ck{width:58px;height:58px;border-radius:50%;background:#E4EFE7;color:var(--ok);font-size:28px;font-weight:700;display:flex;align-items:center;justify-content:center;text-align:center}
/* next (dark) */
.nx.dk{background:linear-gradient(120deg,#231914 0%,#120D0A 75%)}
.nx.dk h2,.nx.dk h3{color:var(--dInk)} .nx.dk .kicker{color:var(--accentLt)} .nx.dk .txt{color:var(--dBody)}
.nx.dk .foot{border-top-color:var(--dLine)} .nx.dk .foot p{color:var(--dBody)}
.nrow{flex:1;display:grid;grid-template-columns:repeat(3,1fr);gap:34px;margin-top:10px}
.nc{border:1px solid var(--dLine);border-top:3px solid var(--accentLt);border-radius:6px;padding:48px 44px;justify-content:center;background:rgba(255,255,255,.03);display:flex;flex-direction:column;gap:14px}
.nc .num{color:var(--gold);font-size:96px}
.nc h3{font-size:48px}
.nc .txt{font-size:30px;line-height:1.5}
/* examples */
.exs{flex:1;display:grid;grid-template-columns:repeat(4,1fr);gap:26px;min-height:0}
.ex{display:flex;flex-direction:column;gap:12px;min-height:0}
.exh{font-size:26px;font-weight:700;color:var(--ink);display:flex;gap:12px;align-items:center}
.exn{width:40px;height:40px;border-radius:50%;background:var(--accent);color:#fff;font-size:22px;display:inline-flex;align-items:center;justify-content:center;flex:none}
.frame{flex:1;position:relative;background:var(--paper2);border:2px dashed var(--line);border-radius:10px;overflow:hidden;display:flex;align-items:center;justify-content:center;min-height:0}
.frame img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#fff}
.frame:has(img){border-style:solid}
.ph{font-size:22px;color:var(--mute);text-align:center !important;line-height:1.5}
.ph .en{font-size:16px}
.cap{font-size:22px;color:var(--body)}
'''

deck = json.loads((ARCH / 'deck.json').read_text())
css = (ARCH / 'deck.css').read_text()
fonts = ' '.join(f'<link rel="stylesheet" href="{f["href"]}">' for f in deck['faces'].values() if 'href' in f)
sections = []
for h in [cover, learn, s_arch if EXEC else amap, s_hats, s_journey, s_ba, s_compare, s_value, s_reach, s_sec if EXEC else s_pr, s_next, s_ex]:
    h = h.replace('/_blob/ba9149727fcb38bd9210e8bd6926c176', LOGO)
    h = re.sub(r'/_blob/[0-9a-f]{32}', MAP, h)
    sections.append(h)
html = f'''<!doctype html>
<html lang="he"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rafiki · הסוכן התורן של צוות ה-NOC</title>
{fonts}
<style>
* {{ margin: 0 }}
html, body {{ height: 100%; background: #0E0A08; overflow: hidden }}
body {{ font: 32px/1.2 'Heebo', Arial, 'Segoe UI', sans-serif }}
h1 {{ font-size: 96px; font-weight: 600 }} h2 {{ font-size: 64px; font-weight: 600 }} h3 {{ font-size: 44px; font-weight: 600 }}
x-shape, x-icon {{ display: block }} x-shape[kind=ellipse] {{ border-radius: 50% }}
aside {{ display: none !important }}
#stage {{ position: absolute; left: 50%; top: 50%; width: 1920px; height: 1080px; transform-origin: center }}
#stage > section {{ position: absolute; inset: 0; width: 1920px; height: 1080px; box-sizing: border-box; overflow: hidden; isolation: isolate; display: none }}
#stage > section.on {{ display: flex }}
#stage > section.cover.on, #stage > section.mapslide.on, #stage > section.full.on {{ display: block }}
#hud {{ position: fixed; bottom: 14px; left: 50%; transform: translateX(-50%); font: 14px Arial, sans-serif; color: #9C8A7A; user-select: none }}
@media print {{
  @page {{ size: 1920px 1080px; margin: 0 }}
  html, body {{ height: auto; overflow: visible; background: none }}
  #stage {{ position: static; transform: none !important; width: auto; height: auto }}
  #stage > section {{ position: relative; display: flex !important; break-after: page }}
  #stage > section.cover, #stage > section.mapslide, #stage > section.full {{ display: block !important }}
  #hud {{ display: none }}
  * {{ animation: none !important }}
}}
</style>
<style>{css}</style>
<style>{new_css}</style>
<style>
.pg::before {{ content: none }}
body, p, div {{ font-family: 'Heebo', Arial, 'Segoe UI', sans-serif }}
h1, h2, h3, .num, .sn, .st, .loopt, .tlt, .nn, .tdn, .tdt, .lr .n, .band, .cover .cs, .cover h1 {{ font-family: 'Frank Ruhl Libre', 'David', 'Times New Roman', serif }}
.k, .t, .codeline {{ font-family: 'JetBrains Mono', Consolas, 'Courier New', monospace }}
.cover .cs.he {{ font-size: 54px; font-weight: 500; letter-spacing: 0; direction: rtl }}
</style></head>
<body>
<div id="stage">
{''.join(sections)}
</div>
<div id="hud">← → מעבר בין שקפים · P הדפסה ל-PDF</div>
<script>
const S = [...document.querySelectorAll('#stage > section')]; let i = 0;
S.forEach((s, j) => {{ const pg = s.querySelector('.pg'); if (pg) pg.textContent = j + 1; }});
for (const s of S) for (const c of s.children) {{ if (getComputedStyle(c).position !== 'absolute') break; c.style.zIndex = -1; }}
function fit() {{ const k = Math.min(innerWidth / 1920, innerHeight / 1080);
  document.getElementById('stage').style.transform = `translate(-50%, -50%) scale(${{k}})`; }}
function show(n) {{ i = Math.max(0, Math.min(S.length - 1, n)); S.forEach((s, j) => s.classList.toggle('on', j === i));
  document.getElementById('hud').textContent = (i + 1) + ' / ' + S.length + '  ·  ← → מעבר  ·  P הדפסה'; history.replaceState(null, '', '#' + (i + 1)); }}
addEventListener('keydown', e => {{
  if (['ArrowLeft', 'PageDown', ' '].includes(e.key)) show(i + 1);
  else if (['ArrowRight', 'PageUp'].includes(e.key)) show(i - 1);
  else if (e.key === 'Home') show(0); else if (e.key === 'End') show(S.length - 1);
  else if (e.key.toLowerCase() === 'p') print();
}});
addEventListener('click', e => show(e.clientX < innerWidth / 2 ? i + 1 : i - 1));
addEventListener('resize', fit); fit(); show((parseInt(location.hash.slice(1)) || 1) - 1);
</script>
</body></html>'''
pass
out = ROOT.parent.parent / 'exec-deck' / 'rafiki-exec.html' if EXEC else ROOT.parent / 'rafiki-customers.html'
out.parent.mkdir(exist_ok=True)
out.write_text(html, encoding='utf-8')
print('ok', len(sections), 'slides', round(len(html) / 1e6, 1), 'MB')
