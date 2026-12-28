"""Slide content for the two Rafiki decks.

Combined design (owner's choice, 2026-12-19):
  exec deck      = direction 1 "data as art" (light, mandrill palette) + the product shot + a light blueprint
  customer deck  = direction 3 "risograph" (two inks, halftone mascot) + the product shot

Markup conventions used by the exporter (build.py):
  .t            editable text in PowerPoint (one text box per element, runs keep bold/colour)
  .fill         an open field the owner fills in later (highlighted); always also .t
  .fill.done    a field that was filled: same size and place, no highlight (keep `fill`, add `done`)
  data-notes    speaker notes for the slide
Everything else is drawn into the slide's background image in PowerPoint.
"""
import base64
import math
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent


def b64(name, mime="image/png"):
    return f"data:{mime};base64," + base64.b64encode((HERE / name).read_bytes()).decode()


LOGO = b64("rafiki-logo.png")
BA_BEFORE = b64("ba-before.jpg", "image/jpeg")  # from guides/2026-12-08/visuals/before-after (v2, cropped)
BA_AFTER = b64("ba-after.jpg", "image/jpeg")
FONTS = f"""
@font-face{{font-family:'OS';src:url({b64('fonts/opensans.woff','font/woff')}) format('woff');font-weight:300 800;font-stretch:75% 100%}}
@font-face{{font-family:'Mono';src:url({b64('fonts/mono.woff','font/woff')}) format('woff')}}
"""

# ------------------------------------------------------------------ shared pieces
CHANNEL = [("Mattermost", "#D7263D", 0.62), ("Jira", "#1B6FE0", 0.28), ("Claude Code", "#E9A21B", 0.10)]
HOURLY = [3, 2, 2, 1, 1, 2, 4, 9, 16, 21, 24, 22, 15, 18, 23, 20, 17, 12, 8, 6, 5, 4, 4, 3]  # sample shape


def clock_svg(size=1000, r0=250, r1=470, ink="#111"):
    random.seed(7)
    cx = cy = size / 2
    o = [f'<svg viewBox="0 0 {size} {size}" width="{size}" height="{size}" xmlns="http://www.w3.org/2000/svg">']
    for h in range(24):
        a = math.radians(h * 15 - 90)
        x, y = cx + (r0 - 26) * math.cos(a), cy + (r0 - 26) * math.sin(a)
        o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{5 if h % 6 == 0 else 3}" fill="{ink}"/>')
        if h % 6 == 0:
            lx, ly = cx + (r0 - 64) * math.cos(a), cy + (r0 - 64) * math.sin(a)
            o.append(f'<text x="{lx:.1f}" y="{ly + 9:.1f}" text-anchor="middle" font-family="OS" font-size="26" font-weight="600" fill="{ink}">{h:02d}:00</text>')
    for h, n in enumerate(HOURLY):
        for k in range(n):
            t = h + (k + random.random() * 0.8) / max(n, 1)
            a = math.radians(t * 15 - 90)
            u = random.random()
            col = CHANNEL[0][1] if u < .62 else CHANNEL[1][1] if u < .90 else CHANNEL[2][1]
            L = r0 + 20 + random.random() * (r1 - r0 - 20) * (0.35 + 0.65 * n / 24)
            x0, y0, x1, y1 = cx + r0 * math.cos(a), cy + r0 * math.sin(a), cx + L * math.cos(a), cy + L * math.sin(a)
            o.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{col}" stroke-width="3.2" stroke-linecap="round" opacity=".9"/><circle cx="{x1:.1f}" cy="{y1:.1f}" r="5" fill="{col}"/>')
    o.append(f'<circle cx="{cx}" cy="{cy}" r="{r0}" fill="none" stroke="{ink}" stroke-width="1.5"/></svg>')
    return "".join(o)


def product_window(cls=""):
    """The Mattermost answer, drawn as an object. Sample content; replaced by a real screenshot later."""
    return f"""
<div class="win {cls}">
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


WIN_CSS = """
.win{width:1000px;height:640px;display:flex;border-radius:18px;overflow:hidden;background:#fff;font-size:23px;color:#1B1D22;
  box-shadow:0 2px 4px rgba(0,0,0,.08),0 18px 40px rgba(0,0,0,.14),0 60px 120px rgba(0,0,0,.22),0 0 0 1px rgba(0,0,0,.06)}
.win aside{width:220px;background:#1E325C;color:#C9D3E6;padding:28px 18px;flex:none}
.win .team{color:#fff;font-weight:800;font-size:26px;margin-bottom:34px}
.win .ch{display:flex;gap:10px;align-items:center;padding:10px 12px;border-radius:7px;font-size:21px}
.win .ch img,.win .ch i{width:26px;height:26px;border-radius:50%;display:inline-block;background:#3E5687}
.win .ch.on{background:rgba(255,255,255,.14);color:#fff;font-weight:700}
.win .main{flex:1;padding:0 30px}
.win header{display:flex;gap:12px;align-items:center;padding:22px 0;border-bottom:1px solid #E7E8EB;font-size:24px}
.win header img{width:38px;height:38px;border-radius:50%}
.win .msg{display:flex;gap:16px;margin-top:30px}
.win .msg .av{width:48px;height:48px;border-radius:50%;flex:none;background:#E3B341;display:flex;align-items:center;justify-content:center;font-weight:700}
.win .msg b{font-size:22px}.win .msg time{color:#8A8F98;font-size:17px;margin-inline-start:10px}
.win .msg p{margin-top:6px;line-height:1.5}
.win table{border-collapse:collapse;margin:14px 0;width:520px;font-size:20px}
.win th{text-align:right;color:#5B5F68;border-bottom:1px solid #D9DBE0;padding:8px 10px;font-weight:700}
.win td{padding:8px 10px;border-bottom:1px solid #EEF0F2;text-align:right}
.win td.hot{color:#C8331F;font-weight:800}
.win .rec{background:#F3F6FB;border-radius:8px;padding:12px 16px;font-size:21px}
"""

# ------------------------------------------------------------------ EXEC deck (data as art)
def dots(n, cls):
    return "".join(f'<i class="{cls}"></i>' for _ in range(n))


def strip(hours, cls, tall=()):
    """24h strip, RTL: 00 on the right, 24 on the left."""
    return "".join(f'<i class="{cls}{" tall" if h in tall else ""}" style="right:{h / 24 * 100:.2f}%"></i>' for h in hours)


CHAT_H = [0.6, 2.7, 7.6, 8.2, 8.9, 9.4, 10.1, 10.7, 11.5, 12.4, 13.2, 14.0, 14.6, 15.3, 16.1, 16.8, 17.5, 19.2, 21.4, 23.1]
JIRA_H = [9.5, 11.2, 13.8, 15.1, 16.4]

EXEC_SLIDES = [
    ("cover", "פתיחה: רפיקי הוא התורן שלא הולך הביתה. כל קו בשעון הוא שאלה אמיתית מהיממה האחרונה. להחליף את נתוני הדוגמה ביממה אמיתית מ-Langfuse.", f"""
<div class="clock">{clock_svg()}</div>
<div class="copy">
  <img class="mark" src="{LOGO}" alt="">
  <h1 class="t">Rafiki</h1>
  <p class="sub t">סוכן NOC על Hermes Agent, לקריאה בלבד</p>
  <p class="lead t">כל קו הוא שאלה שמישהו שאל.<br>גם בשלוש בלילה.</p>
  <ul class="legend">{''.join(f'<li><i style="background:{c}"></i><span class="t">{n}</span></li>' for n, c, _ in CHANNEL)}</ul>
  <p class="fill t">להשלים: יממה אמיתית מ-Langfuse (מספר שאלות, מתוכן בלילה)</p>
</div>"""),

    ("beforeafter", "לפני ואחרי, בתמונה אחת. פעם התורן קפץ בין לוחות ניטור ולוגים. היום שואלים את רפיקי במטרמוסט ומקבלים איפה התקלה, עם ראיות.", f"""
<h2 class="t">לפני ואחרי</h2>
<div class="ba">
  <figure class="pn before"><p class="lab t"><b>פעם</b> התורן קופץ בין לוחות ניטור ולוגים</p><img src="{BA_BEFORE}" alt=""></figure>
  <figure class="pn after"><p class="lab t"><b>היום</b> שאלה אחת, תשובה עם מיקום</p><img src="{BA_AFTER}" alt=""></figure>
</div>"""),

    ("bottom", "שורה תחתונה במספרים. כל שדה מסומן מגיע מ-Langfuse ומ-Jira לאותו טווח תאריכים.", """
<h2 class="t">שורה תחתונה</h2>
<div class="facts">
  <div class="fact"><p class="fill big t">להשלים</p><p class="t">שאלות ביום, בממוצע</p></div>
  <div class="fact"><p class="fill big t">להשלים</p><p class="t">מהפניות נסגרו בלי לערב את הצוות</p></div>
  <div class="fact"><p class="fill big t">להשלים</p><p class="t">דקות, זמן תשובה חציוני</p></div>
</div>
<p class="src fill t">להשלים: מקור וטווח תאריכים</p>"""),

    ("dots", "אותה תקלה, בדקות. כל נקודה היא דקה של מהנדס שמחפש. להחליף בתקלה אמיתית: כמה זמן לקח בלי רפיקי, וכמה עם.", f"""
<h2 class="t">אותה תקלה, בדקות</h2>
<div class="rows">
  <div class="row"><div class="lab"><b class="t">99</b><span class="t">דקות עד מיקום, בלי רפיקי</span></div><div class="grid">{dots(99, 'g')}</div></div>
  <div class="row"><div class="lab"><b class="red t">12</b><span class="t">דקות עם רפיקי</span></div><div class="grid">{dots(12, 'r')}</div></div>
</div>
<p class="note t">כל נקודה היא דקה אחת של מהנדס שמחפש</p>
<p class="fill corner t">להשלים: תקלה אמיתית מ-Jira (מספרים לדוגמה)</p>"""),

    ("product", "מה המשתמש רואה: הודעה פרטית במטרמוסט, ותשובה עם מיקום, ראיות והמלצה. להחליף בצילום מסך אמיתי אחרי הסתרה.", f"""
<div class="stage">{product_window('tilt')}</div>
<div class="copy2"><p class="kicker t">מה המשתמש רואה</p><h2 class="t">שואלים כמו<br>שכותבים לתורן.<br>מקבלים מיקום,<br>ראיות והמלצה.</h2>
  <p class="cc t">מהנדסים פונים אליו גם מהטרמינל:</p><p class="cmd t">claude --model rafiki</p></div>
<p class="fill corner t">להחליף בצילום מסך אמיתי</p>"""),

    ("roles", "ארבעה תפקידים באותו סוכן: שירות לקוחות בצ'אט, זיהוי אנומליות כל שעה מול שבוע שעבר, דוח בוקר ב-09:00, וחקירת משימות Jira עם הוספת הממצאים למשימה. הפסים מראים מתי כל תפקיד עובד ביממה. זה דפוס להמחשה, לא נתונים.", f"""
<h2 class="t">ארבעה תפקידים, סוכן אחד</h2>
<div class="rl">
  <div class="rw"><div class="lb"><p class="nm t">שירות לקוחות</p><p class="ds t">הודעה פרטית במטרמוסט, בכל שעה</p></div><div class="sp">{strip(CHAT_H, 'c')}</div></div>
  <div class="rw"><div class="lb"><p class="nm t">זיהוי אנומליות</p><p class="ds t">כל שעה, מול אותה שעה בשבוע שעבר. לפני שההתראה קופצת</p></div><div class="sp">{strip(range(24), 'a')}</div></div>
  <div class="rw"><div class="lb"><p class="nm t">דוח בוקר</p><p class="ds t">כל יום ב-09:00, לתורן: מה קרה בלילה ומה פתוח</p></div><div class="sp">{strip([9], 'r', tall=(9,))}<b class="at" style="right:37.5%">09:00</b></div></div>
  <div class="rw"><div class="lb"><p class="nm t">חקירת משימות Jira</p><p class="ds t">קריאה נפתחת לצוות מטאור, הוא חוקר ומוסיף ממצאים</p></div><div class="sp">{strip(JIRA_H, 'j')}</div></div>
  <div class="ax"><span style="right:0">00</span><span style="right:25%">06</span><span style="right:50%">12</span><span style="right:75%">18</span><span style="right:100%">24</span></div>
</div>
<p class="demo">הפסים: דפוס להמחשה, לא נתונים</p>"""),

    ("journey", "לפני כשנה התחלנו ללמוד את עולם סוכני ה-AI. הסוכן הראשון, על CrewAI, הגיב להתראות של Grafana ופתח משימה ב-Jira עם הממצאים. בחודש האחרון עברנו ל-Hermes, פלטפורמה שלומדת. ההבדל המהותי: הסוכן הקודם התחיל רק כשהתראה קפצה ורץ לפי תסריט קבוע. רפיקי מתחיל לפני ההתראה, חוקר לפי הסקילים של הצוות ומשתפר עם הזמן.", """
<h2 class="t">הדרך עד כאן</h2>
<p class="names t">השם התחלף בדרך: meteorBot, Nocati, Rafiki</p>
<div class="tl">
  <div class="stp"><i></i><p class="when t">לפני כשנה</p><p class="nm t">לומדים</p><p class="ds t">מתחילים ללמוד סוכנים</p></div>
  <div class="stp"><i></i><p class="fill t">להשלים: חודש</p><p class="nm t">CrewAI</p><p class="ds t">הסוכן הראשון: התראה מ-Grafana, חקירה, משימה ב-Jira</p></div>
  <div class="stp"><i></i><p class="when t">נובמבר 2026</p><p class="nm t">Hermes</p><p class="ds t">פלטפורמה שלומדת: סקילים ומשימות מתוזמנות</p></div>
  <div class="stp now"><i></i><p class="when t">דצמבר 2026</p><p class="nm t">Rafiki חי</p><p class="ds t">לקוחות במטרמוסט וב-Jira, מהנדסים ב-Claude Code</p></div>
</div>
<div class="vs">
  <div class="vh"><p></p><p class="t">הסוכן הקודם</p><p class="t">Rafiki</p></div>
  <div class="vr"><p class="t">מתי מתחיל</p><p class="t">כשהתראה קופצת</p><p class="t">לפני ההתראה</p></div>
  <div class="vr"><p class="t">איך חוקר</p><p class="t">לפי תסריט קבוע</p><p class="t">לפי הסקילים של הצוות</p></div>
  <div class="vr"><p class="t">לאורך זמן</p><p class="t">נשאר אותו דבר</p><p class="t">משתפר מכל תקלה</p></div>
</div>"""),

    ("arch", "איך זה בנוי: שלוש דרכי פנייה, pod אחד ב-OpenShift, מקורות לקריאה בלבד, וכל צעד נרשם ב-Langfuse.", """
<h2 class="t">איך זה בנוי</h2>
<div class="bp">
  <div class="col"><p class="cap t">פניות</p><p class="nd t">Mattermost</p><p class="nd t">Jira</p><p class="nd t">Claude Code</p><p class="nd dim t">משימות מתוזמנות</p></div>
  <div class="col mid"><p class="cap t">Hermes Gateway, pod ב-OpenShift</p>
    <div class="pod"><p class="pod-h t">Rafiki</p><div class="pod-g"><p class="t">SOUL.md</p><p class="t">skills</p><p class="t">knowledgebase</p><p class="t">memory</p></div><p class="pod-f t">LLM פנימי, ומודל חלופי כשעמוס</p></div>
    <p class="nd side t">Langfuse: כל צעד נרשם</p></div>
  <div class="col src"><p class="cap t">תשעה מקורות, קריאה בלבד</p><p class="nd t">Prometheus</p><p class="nd t">Grafana</p><p class="nd t">ECK</p><p class="nd t">Kafka</p><p class="nd t">Keysight</p><p class="nd t">NetClass</p><p class="nd t">King</p><p class="nd t">Jira</p><p class="nd t">Confluence</p></div>
</div>
<svg class="wires" viewBox="0 0 1920 1080" preserveAspectRatio="none">
 <path d="M1490 403 H1300"/><path d="M1490 487 H1300"/><path d="M1490 571 H1300"/><path d="M1490 655 H1300" class="dim"/>
 <path d="M430 386 H470"/><path d="M430 446 H470"/><path d="M430 506 H470"/><path d="M430 566 H470"/><path d="M430 626 H470"/><path d="M430 686 H470"/><path d="M430 746 H470"/><path d="M430 806 H470"/><path d="M430 866 H470"/><path d="M470 386 V866"/><path d="M470 553 H620"/></svg>"""),

    ("learning", "זה היתרון המרכזי של Hermes. הוא פותר תקלה עם הכלים, שומר את מה שעבד כסקיל, משתפר בכל שימוש ומעדכן את הסקיל, ולאורך זמן צובר הקשר על המערכות והצוות. ביום הראשון הוא עובד לפי הסקילים שכתבנו, ועם הזמן מוסיף משלו. כל שינוי שלו מגיע כ-Pull Request, ואנחנו מחליטים מה נכנס.", """
<h2 class="t">לומד מכל תקלה</h2>
<div class="lp">
  <div class="lc"><i style="width:120px;height:120px;background:#D7263D"></i><p class="nm t">פותר</p><p class="ds t">תקלה, עם הכלים שלו</p></div>
  <div class="lc"><i style="width:150px;height:150px;background:#1B6FE0"></i><p class="nm t">שומר</p><p class="ds t">את מה שעבד, כסקיל</p></div>
  <div class="lc"><i style="width:180px;height:180px;background:#E9A21B"></i><p class="nm t">משתפר</p><p class="ds t">מעדכן את הסקיל בכל שימוש</p></div>
  <div class="lc"><i style="width:210px;height:210px;background:#111"></i><p class="nm t">צובר</p><p class="ds t">הקשר על המערכות והצוות</p></div>
</div>
<div class="dd">
  <div><p class="k t">ביום הראשון</p><p class="t">עובד לפי הסקילים שכתבנו</p></div>
  <div><p class="k t">עם הזמן</p><p class="t">מוסיף סקילים משלו. כל שינוי מגיע כ-Pull Request לאישור שלנו</p></div>
</div>
<p class="fill corner t">להשלים: כמה סקילים היום</p>"""),

    ("security", "אבטחה לאורך הדרך של פנייה: מה נכנס, למה יש לו גישה, ומי מפקח. שש בקרות שכבר פועלות. הרשאות נאכפות במערכת, לא בפרומפט, אז שום טקסט בשאלה או בטיקט לא מרחיב אותן.", """
<h2 class="t">עובד כמו איש צוות,<br>בגבולות ברורים</h2>
<p class="sub t">שש בקרות שכבר פועלות, לאורך הדרך של כל פנייה</p>
<div class="path">
  <div class="st"><i style="background:#D7263D"></i><p class="k t">מה נכנס</p>
    <p class="h t">רק מי שמורשה</p><p class="d t">רק משתמשים מורשים במאטרמוסט שואלים. פקודות ניהול רק לאדמינים.</p>
    <p class="h t">פנייה היא לא פקודה</p><p class="d t">ההרשאות נאכפות במערכת, לא בפרומפט. טקסט בשאלה, בטיקט או בהתראה לא מרחיב אותן.</p></div>
  <div class="st"><i style="background:#1B6FE0"></i><p class="k t">למה יש לו גישה</p>
    <p class="h t">קריאה בלבד</p><p class="d t">חשבונות לקריאה בלבד בכל המקורות, ורק כלים ייעודיים. ב-Jira רק תגובות.</p>
    <p class="h t">פקודות מסוכנות חסומות</p><p class="d t">כתיבה ומחיקה חסומות ברמת המערכת. סודות מחוץ לקוד.</p></div>
  <div class="st"><i style="background:#111"></i><p class="k t">מי מפקח</p>
    <p class="h t">רפיקי ממליץ, אדם מבצע</p><p class="d t">כל פעולה בסביבה נעשית בידי אדם, ואפשר לעצור את רפיקי בכל רגע.</p>
    <p class="h t">הכול מתועד</p><p class="d t">כל שיחה וכל צעד ב-Langfuse, עם הסתרת מידע רגיש. הגדרות בגיט, גיבוי ל-Artifactory.</p></div>
</div>
<p class="nx t">בהמשך: NetworkPolicy, רק למערכות שהוא צריך</p>
<p class="fill t">להשלים: אישור אבטחת מידע, אם קיים</p>
<p class="src t">מבוסס על: OWASP Top 10 לסוכנים (2026), הנחיות CISA ו-NSA לאימוץ סוכנים (2026), מדיניות האבטחה של Hermes</p>"""),

    ("risks", "מה יכול להשתבש, ומה כבר עושים עם זה. השקף הזה עונה על ההתנגדויות לפני שהן עולות.", """
<h2 class="t">מה יכול להשתבש</h2>
<div class="rk">
  <div class="rh"><p class="t">הסיכון</p><p class="t">מה עושים</p></div>
  <div class="rr"><i style="background:#D7263D"></i><p class="t"><b>המודל הפנימי עמוס או נופל</b></p><p class="t">מעבר אוטומטי למודל חלופי פנוי</p></div>
  <div class="rr"><i style="background:#1B6FE0"></i><p class="t"><b>רפיקי טועה בתשובה</b></p><p class="t">פידבק נכנס ל-eval, ושער לפני כל דיפלוי</p></div>
  <div class="rr"><i style="background:#E9A21B"></i><p class="t"><b>רפיקי נוגע במשהו בסביבה</b></p><p class="t">חשבונות לקריאה בלבד, וחסימה של פקודות הרסניות</p></div>
  <div class="rr"><i style="background:#111"></i><p class="t"><b>מי שבנה אותו לא זמין</b></p><p class="t">הכול בגיט, גיבוי ל-Artifactory ו-runbook</p></div>
</div>
<p class="fill corner t">להשלים: בעלים שני בצוות</p>"""),

    ("quality", "איך הוא משתפר בלי לשבור: כל ממצא הופך לבדיקה קבועה, וכל דיפלוי עובר שער.", """
<h2 class="t">משתפר בלי לשבור</h2>
<p class="qtxt t">כל ממצא הופך לבדיקה קבועה,<br>וכל דיפלוי עובר שער.</p>
<div class="loop">
  <svg viewBox="0 0 700 700" class="ring"><circle cx="350" cy="350" r="260" fill="none" stroke="#111" stroke-width="2"/>
   <path d="M350 90 A260 260 0 0 1 610 350" fill="none" stroke="#D7263D" stroke-width="10"/>
   <path d="M610 350 A260 260 0 0 1 350 610" fill="none" stroke="#1B6FE0" stroke-width="10"/>
   <path d="M350 610 A260 260 0 0 1 90 350" fill="none" stroke="#E9A21B" stroke-width="10"/>
   <path d="M90 350 A260 260 0 0 1 350 90" fill="none" stroke="#111" stroke-width="10"/></svg>
  <p class="st s1 t"><b>ממצא</b><br>Langfuse Health, אודיט, פידבק</p>
  <p class="st s2 t"><b>תיקון</b><br>בקובץ הנכון</p>
  <p class="st s3 t"><b>בדיקה קבועה</b><br>נכנסת ל-eval</p>
  <p class="st s4 t"><b>שער</b><br>לפני כל דיפלוי</p>
</div>
<p class="fill corner t">להשלים: ציון eval נוכחי</p>"""),

    ("cost", "עלות מול ערך, בחודש. משמאל החשבון: תקלות בחודש כפול דקות שנחסכו בכל תקלה. כל המספרים פתוחים ומגיעים מ-Jira, מ-Langfuse ומ-OpenShift.", """
<h2 class="t">עלות מול ערך, בחודש</h2>
<div class="cv">
  <div class="cost"><p class="cap t">עלות</p>
    <div class="ln"><p class="t">pod ב-OpenShift</p><p class="fill t">להשלים</p></div>
    <div class="ln"><p class="t">צריכת LLM</p><p class="fill t">להשלים</p></div>
    <div class="ln"><p class="t">שעות צוות לתחזוקה</p><p class="fill t">להשלים</p></div></div>
  <div class="val"><p class="cap t">ערך</p>
    <div class="eq"><div><p class="fill big t">להשלים</p><p class="t">תקלות בחודש</p></div><b>×</b>
      <div><p class="fill big t">להשלים</p><p class="t">דקות שנחסכו בתקלה</p></div><b>=</b>
      <div><p class="fill big t">להשלים</p><p class="t">שעות חקירה שחזרו לצוות</p></div></div></div>
</div>
<p class="fill corner t">להשלים: מקור וטווח תאריכים</p>"""),

    ("roadmap", "תוכנית ל-90 יום. התאריכים והיעד של 90 היום פתוחים.", """
<h2 class="t">90 הימים הבאים</h2>
<div class="road">
  <div class="rc"><p class="rh t">30 יום</p><p class="t">מדידת בסיס</p><p class="t">פלט קבוע לכלים, בלי ניחושים</p><p class="t">כללי "לשאול לפני שמנחשים"</p></div>
  <div class="rc"><p class="rh t">60 יום</p><p class="t">שדרוג Hermes לגרסה 1.0.4</p><p class="t">eval לילי ושער ב-Jenkins</p></div>
  <div class="rc"><p class="rh t">90 יום</p><p class="fill t">להשלים: היעד הבא</p></div>
</div>
<p class="fill corner t">להשלים: תאריכים</p>"""),

    ("ask", "הבקשה. זה השקף שבשבילו המצגת קיימת.", f"""
<img class="mark-big" src="{LOGO}" alt="">
<h2 class="t">מה אנחנו מבקשים</h2>
<p class="fill ask t">להשלים: הבקשה מההנהלה (משאבים, החלטה או גיבוי)</p>
<p class="sig t">צוות מטאור</p>"""),
]

EXEC_CSS = WIN_CSS + """
.slide{background:#F6F7F9;color:#111}
h1{font-size:180px;font-weight:800;letter-spacing:-.04em;line-height:.9;font-stretch:90%}
h2{position:absolute;right:150px;top:110px;font-size:92px;font-weight:800;letter-spacing:-.03em;font-stretch:90%;line-height:1}
.fill{background:#FFE14D;color:#111;font-weight:700;padding:6px 16px;display:inline-block;font-size:24px;border-radius:2px}
.fill.corner{position:absolute;left:150px;bottom:64px}
.fill.done{background:none}
.s-cover .clock{position:absolute;left:-90px;top:40px;width:1000px;height:1000px}
.s-cover .copy{position:absolute;right:150px;top:150px;width:760px}
.s-cover .mark{width:120px;height:120px;border-radius:50%;object-fit:cover;display:block;margin-bottom:46px}
.s-cover .sub{font-size:30px;font-weight:700;color:#D7263D;margin-top:30px}
.s-cover .lead{font-size:46px;font-weight:600;line-height:1.3;margin-top:36px}
.s-cover .legend{list-style:none;display:flex;gap:34px;margin-top:60px;font-size:26px;font-weight:600}
.s-cover .legend i{display:inline-block;width:18px;height:18px;border-radius:50%;margin-inline-end:10px;vertical-align:-2px}
.s-cover .fill{margin-top:70px}
.s-beforeafter figure{margin:0}
.s-beforeafter .ba{position:absolute;right:150px;left:150px;top:290px;display:grid;grid-template-columns:1fr 1fr;gap:60px}
.s-beforeafter .lab{font-size:30px;font-weight:600;margin-bottom:22px;line-height:1.3}
.s-beforeafter .lab b{font-weight:800;margin-inline-end:12px}
.s-beforeafter .before .lab b{color:#8A8F98}.s-beforeafter .after .lab b{color:#D7263D}
.s-beforeafter img{display:block;width:100%;aspect-ratio:1600/1290;object-fit:cover;border-radius:14px;
  box-shadow:0 2px 4px rgba(0,0,0,.08),0 18px 40px rgba(0,0,0,.14)}
.s-beforeafter .after img{outline:4px solid #D7263D;outline-offset:6px}
.s-bottom .facts{position:absolute;right:150px;left:150px;top:330px;display:grid;grid-template-columns:repeat(3,1fr);gap:70px}
.s-bottom .fact{border-top:3px solid #111;padding-top:34px}
.s-bottom .fill.big{font-size:84px;padding:4px 26px;letter-spacing:-.02em}
.s-bottom .fact p:last-child{font-size:32px;font-weight:600;margin-top:26px;line-height:1.35}
.s-bottom .src{position:absolute;right:150px;bottom:110px}
.s-dots .rows{position:absolute;right:150px;left:150px;top:320px;display:flex;flex-direction:column;gap:70px}
.s-dots .row{display:grid;grid-template-columns:420px 1fr;gap:60px;align-items:start}
.s-dots .lab b{display:block;font-size:150px;font-weight:800;line-height:.9;letter-spacing:-.05em;color:#B9BDC4}
.s-dots .lab b.red{color:#D7263D}
.s-dots .lab span{display:block;font-size:28px;font-weight:600;margin-top:16px}
.s-dots .grid{display:grid;grid-template-columns:repeat(25,1fr);gap:14px;padding-top:20px}
.s-dots .grid i{display:block;aspect-ratio:1;border-radius:50%;background:#C9CDD3}.s-dots .grid i.r{background:#D7263D}
.s-dots .note{position:absolute;right:150px;bottom:130px;font-size:28px;color:#4A4F57}
.s-product{background:radial-gradient(120% 90% at 30% 35%,#FFFFFF 0%,#ECEDEF 55%,#DCDEE1 100%)}
.s-product .stage{position:absolute;left:110px;top:210px;perspective:2400px}
.s-product .win.tilt{transform:rotateY(10deg) rotateX(2deg);transform-origin:left center}
.s-product .copy2{position:absolute;right:150px;top:200px;width:640px}
.s-product .kicker{font-size:28px;font-weight:700;color:#D7263D;margin-bottom:28px}
.s-product h2{position:static;font-size:64px;font-weight:700;line-height:1.22;letter-spacing:-.015em;font-stretch:100%}
.s-product .cc{font-size:28px;font-weight:600;margin-top:44px;color:#4A4F57}
.s-product .cmd{font:400 30px 'Mono','OS';direction:ltr;text-align:right;margin-top:10px;color:#111}
.s-arch .bp{position:absolute;right:140px;left:140px;top:300px;display:grid;grid-template-columns:290px 1fr 290px;gap:190px}
.s-arch .col{display:flex;flex-direction:column;gap:22px}
.s-arch .cap{font-size:22px;color:#4A4F57;font-weight:600;margin-bottom:8px;border-bottom:2px solid #111;padding-bottom:10px}
.s-arch .nd{border:1.5px solid #111;padding:12px 18px;font-size:26px;font-weight:600;background:#fff}
.s-arch .nd.dim{border-style:dashed;color:#6A6F77;background:transparent}
.s-arch .pod{border:3px solid #D7263D;padding:34px;background:#fff;min-height:362px}
.s-arch .pod-h{font-size:56px;font-weight:800}
.s-arch .pod-g{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:26px}
.s-arch .pod-g p{border:1.5px solid #C9CDD3;padding:12px 14px;font:400 23px 'Mono','OS';direction:ltr;text-align:right}
.s-arch .pod-f{margin-top:26px;font-size:24px;color:#4A4F57}
.s-arch .nd.side{margin-top:28px;border-style:dashed;color:#1B6FE0;border-color:#1B6FE0;background:transparent}
.s-arch .col.src{gap:12px}
.s-arch .col.src .nd{height:48px;padding:0 16px;display:flex;align-items:center;font-size:23px}
.s-arch .wires{position:absolute;inset:0;width:100%;height:100%}
.s-arch .wires path{stroke:#111;stroke-width:1.5;fill:none}.s-arch .wires .dim{stroke-dasharray:6 6;opacity:.5}
.s-learning .lp{position:absolute;right:150px;left:150px;top:290px;height:330px;display:grid;grid-template-columns:repeat(4,1fr);gap:40px;align-items:end}
.s-learning .lp::before{content:"";position:absolute;right:60px;left:60px;top:215px;height:2px;background:#111}
.s-learning .lc{position:relative;display:flex;flex-direction:column;align-items:center;text-align:center}
.s-learning .lc i{display:block;border-radius:50%;margin-bottom:auto;position:absolute;bottom:115px}
.s-learning .nm{font-size:44px;font-weight:800}
.s-learning .ds{font-size:26px;color:#4A4F57;margin-top:6px}
.s-learning .dd{position:absolute;right:150px;left:150px;top:720px;display:grid;grid-template-columns:1fr 1.6fr;gap:70px}
.s-learning .dd>div{border-top:3px solid #111;padding-top:22px;font-size:32px;font-weight:600;line-height:1.35}
.s-learning .dd>div:last-child{border-color:#D7263D}
.s-learning .k{font-size:24px;font-weight:700;color:#4A4F57;margin-bottom:10px}
.s-security h2{line-height:1.02}
.s-security .sub{position:absolute;right:150px;top:330px;font-size:30px;font-weight:700;color:#D7263D}
.s-security .path{position:absolute;right:150px;left:150px;top:420px;display:grid;grid-template-columns:repeat(3,1fr);gap:70px}
.s-security .path::before{content:"";position:absolute;right:0;left:0;top:11px;height:2px;background:#111}
.s-security .st{position:relative}
.s-security .st i{display:block;width:24px;height:24px;border-radius:50%;margin-bottom:26px;position:relative}
.s-security .st .k{font-size:24px;font-weight:700;color:#4A4F57;margin-bottom:22px}
.s-security .st .h{font-size:36px;font-weight:800;letter-spacing:-.01em;margin-bottom:8px}
.s-security .st .d{font-size:26px;font-weight:600;line-height:1.35;color:#2A2D33;margin-bottom:34px}
.s-security .nx{position:absolute;right:150px;bottom:150px;font-size:26px;font-weight:700;color:#1B6FE0}
.s-security .fill{position:absolute;left:150px;bottom:140px}
.s-security .src{position:absolute;right:150px;left:150px;bottom:64px;font-size:20px;font-weight:600;color:#6A6F77}
.s-roles .rl{position:absolute;right:150px;left:150px;top:300px}
.s-roles .rw{display:grid;grid-template-columns:600px 1fr;gap:70px;align-items:center;padding:24px 0;border-bottom:1.5px solid #C9CDD3}
.s-roles .nm{font-size:40px;font-weight:800;letter-spacing:-.01em}
.s-roles .ds{font-size:25px;line-height:1.35;color:#4A4F57;margin-top:6px}
.s-roles .sp{position:relative;height:70px;border-bottom:2px solid #111}
.s-roles .sp i{position:absolute;bottom:0;width:6px;height:44px;margin-right:-3px;border-radius:3px 3px 0 0}
.s-roles .sp i.c{background:#D7263D}.s-roles .sp i.a{background:#111;height:30px}.s-roles .sp i.r{background:#E9A21B;width:14px;margin-right:-7px}
.s-roles .sp i.tall{height:70px}.s-roles .sp i.j{background:#1B6FE0}
.s-roles .at{position:absolute;bottom:76px;transform:translateX(50%);font-size:22px;font-weight:800;color:#E9A21B;direction:ltr}
.s-roles .ax{position:relative;margin-right:670px;height:40px;font-size:20px;color:#6A6F77;direction:ltr}
.s-roles .ax span{position:absolute;top:12px;transform:translateX(50%)}
.s-roles .demo{position:absolute;left:150px;bottom:64px;font-size:20px;color:#6A6F77}
.s-journey .tl{position:absolute;right:150px;left:150px;top:310px;display:grid;grid-template-columns:repeat(4,1fr);gap:50px}
.s-journey .tl::before{content:"";position:absolute;right:0;left:0;top:13px;height:3px;background:#111}
.s-journey .stp{position:relative}
.s-journey .stp i{display:block;width:30px;height:30px;border-radius:50%;background:#F6F7F9;border:3px solid #111;margin-bottom:30px}
.s-journey .stp.now i{background:#D7263D;border-color:#D7263D;box-shadow:0 0 0 10px rgba(215,38,61,.15)}
.s-journey .when{font-size:28px;font-weight:700;color:#4A4F57}
.s-journey .nm{white-space:nowrap;font-size:52px;font-weight:800;letter-spacing:-.02em;margin-top:18px}
.s-journey .now .nm{color:#D7263D}
.s-journey .ds{font-size:27px;line-height:1.4;margin-top:14px;color:#2A2E35}
.s-journey .names{position:absolute;right:150px;top:222px;font-size:26px;color:#4A4F57}
.s-journey .vs{position:absolute;right:150px;left:150px;top:720px}
.s-journey .vh,.s-journey .vr{display:grid;grid-template-columns:300px 1fr 1fr;gap:40px;align-items:center}
.s-journey .vh{font-size:24px;font-weight:700;color:#4A4F57;padding-bottom:12px;border-bottom:3px solid #111}
.s-journey .vh p:last-child{color:#D7263D}
.s-journey .vr{padding:16px 0;border-bottom:1.5px solid #C9CDD3;font-size:30px;font-weight:600}
.s-journey .vr p:first-child{font-size:24px;color:#4A4F57;font-weight:700}
.s-journey .vr p:nth-child(2){color:#6A6F77}
.s-journey .vr p:last-child{font-weight:800}
.s-risks .rk{position:absolute;right:150px;left:150px;top:300px}
.s-risks .rh,.s-risks .rr{display:grid;grid-template-columns:40px 640px 1fr;align-items:center}
.s-risks .rh{grid-template-columns:680px 1fr;font-size:24px;font-weight:700;color:#4A4F57;padding-bottom:14px;border-bottom:3px solid #111}
.s-risks .rr{padding:30px 0;border-bottom:1.5px solid #C9CDD3;font-size:32px}
.s-risks .rr i{width:20px;height:20px;border-radius:50%}
.s-risks .rr b{font-weight:800}
.s-cost .cv{position:absolute;right:150px;left:150px;top:310px;display:grid;grid-template-columns:560px 1fr;gap:110px}
.s-cost .cap{font-size:24px;font-weight:700;color:#4A4F57;border-bottom:3px solid #111;padding-bottom:12px;margin-bottom:12px}
.s-cost .ln{display:flex;justify-content:space-between;align-items:center;padding:24px 0;border-bottom:1.5px solid #C9CDD3;font-size:32px;font-weight:600}
.s-cost .eq{display:flex;align-items:flex-start;gap:30px;margin-top:40px}
.s-cost .eq>div{flex:1}
.s-cost .eq b{font-size:80px;font-weight:300;line-height:1;margin-top:4px;color:#D7263D}
.s-cost .fill.big{font-size:56px;padding:4px 20px}
.s-cost .eq p:not(.fill){font-size:27px;font-weight:600;margin-top:20px;line-height:1.3}
.s-quality .loop{position:absolute;left:0;top:0;width:1920px;height:1080px}
.s-quality .ring{position:absolute;left:420px;top:300px;width:600px;height:600px}
.s-quality .st{position:absolute;font-size:24px;line-height:1.4;width:320px;text-align:center}
.s-quality .st b{font-size:34px}
.s-quality .s1{left:560px;top:180px}.s-quality .s2{left:1040px;top:555px}.s-quality .s3{left:560px;top:920px}.s-quality .s4{left:80px;top:555px}
.s-quality .qtxt{position:absolute;right:150px;top:270px;font-size:40px;font-weight:700;line-height:1.35;width:560px}
.s-quality .fill.corner{left:auto;right:150px;bottom:120px}
.s-roadmap .road{position:absolute;right:150px;left:150px;top:320px;display:grid;grid-template-columns:repeat(3,1fr);gap:60px}
.s-roadmap .rc{border-top:3px solid #111;padding-top:30px;min-height:420px}
.s-roadmap .rc:nth-child(1){border-color:#D7263D}.s-roadmap .rc:nth-child(2){border-color:#1B6FE0}.s-roadmap .rc:nth-child(3){border-color:#E9A21B}
.s-roadmap .rh{font-size:56px;font-weight:800;letter-spacing:-.02em;margin-bottom:30px}
.s-roadmap .rc p:not(.rh):not(.fill){font-size:30px;font-weight:600;line-height:1.35;margin-bottom:22px}
.s-ask{background:#111;color:#F6F7F9}
.s-ask .mark-big{position:absolute;left:150px;top:50%;transform:translateY(-50%);width:520px;height:520px;border-radius:50%;object-fit:cover}
.s-ask h2{top:260px}
.s-ask .ask{position:absolute;right:150px;top:450px;font-size:44px;max-width:900px;line-height:1.35;padding:14px 24px}
.s-ask .sig{position:absolute;right:150px;bottom:120px;font-size:30px;font-weight:700;color:#E9A21B}
"""

# ------------------------------------------------------------------ CUSTOMER deck (risograph)
GRAIN = '<div class="grain"></div>'
PINK, BLUE = "#FF48B0", "#0078BF"

CUST_SLIDES = [
    ("cover", "פתיחה: רפיקי, התורן שלא הולך הביתה.", f"""
<div class="mandrill"><img class="ink" src="{b64('riso-blue.png')}"><img class="ink" src="{b64('riso-pink.png')}"></div>
<h1 class="pk">רפיקי</h1><h1 class="bl ghost">רפיקי</h1>
<p class="line t">התורן שלא הולך הביתה.<br>עונה על שאלות תקלה, בכל שעה.</p>
<p class="meta t">צוות מטאור</p>{GRAIN}"""),

    ("problem", "הבעיה: תקלות לא מחכות לשעות עבודה, ואת מי שאלתם עד היום כבר עסוק או ישן.", f"""
<div class="huge"><span class="bl">02:00</span></div>
<p class="say t">תקלה בשתיים בלילה.<br>מישהו צריך לדעת איפה.</p>{GRAIN}"""),

    ("what", "מה רפיקי עושה, בשלוש שורות.", f"""
<p class="kick t">רפיקי</p>
<div class="three"><p class="t"><span>בודק</span> את המערכות בשבילכם</p><p class="t"><span>מוצא</span> איפה בדיוק הבעיה</p><p class="t"><span>אומר</span> מה עושים עכשיו</p></div>{GRAIN}"""),

    ("product", "ככה זה נראה. להחליף בצילום מסך אמיתי.", f"""
<div class="stage">{product_window()}</div>
<div class="copy2"><h2 class="t">הודעה פרטית<br>במטרמוסט.</h2><p class="t">כמו לתורן. בלי טופס ובלי תור.</p></div>
<p class="fill corner t">להחליף בצילום מסך אמיתי</p>{GRAIN}"""),

    ("jira", "פתחתם קריאה לצוות מטאור? רפיקי כבר בודק, ומגיב על הקריאה עם מה שמצא. הוא רק מגיב: לא משנה סטטוס ולא סוגר. להחליף בצילום מסך אמיתי.", f"""
<div class="tk">
  <p class="key">MTR-1234</p><p class="ttl">איבוד פקטות בשרת PA-12</p>
  <div class="meta2"><span>צוות מטאור</span><span>פתוחה</span></div>
  <div class="cm"><img src="{LOGO}"><div><b>Rafiki</b><time>לפני 4 דקות</time>
    <p>בדקתי: איבוד של 2.4% ב-PA-12, פורט 3, מ-08:12. שאר הפורטים תקינים.</p>
    <p class="rec">המלצה: לבדוק את הקו בפורט 3.</p></div></div>
</div>
<div class="copy3"><h2 class="t">פתחתם קריאה?<br>רפיקי כבר בודק.</h2>
  <p class="t">הוא מגיב על הקריאה עם מה שמצא. לא משנה סטטוס ולא סוגר. הצוות ממשיך מאיפה שהוא עצר.</p></div>
<p class="fill corner t">להחליף בצילום מסך אמיתי</p>{GRAIN}"""),

    ("examples", "על מה אפשר לשאול. אלה הנושאים שמגיעים אלינו הכי הרבה. להחליף בשאלות אמיתיות מהשבוע.", f"""
<h2 class="t">על מה אפשר לשאול</h2>
<div class="qs">
  <div><p class="tp t">הרמטיות</p><p class="q t">יש בעיית הרמטיות בטופיק X מ-09:00?</p></div>
  <div><p class="tp t">צימוד</p><p class="q t">יש צימוד בשרת PA-12 מ-10:30?</p></div>
  <div><p class="tp t">קצב חוקים</p><p class="q t">קצב החוקים של חוק 4411 ירד היום?</p></div>
  <div><p class="tp t">איבוד פקטות</p><p class="q t">יש איבוד בפורט 3 של PA-12 בשעה האחרונה?</p></div>
  <div><p class="tp t">עומס</p><p class="q t">השרת PA-07 עמוס עכשיו?</p></div>
  <div><p class="tp t">תחזוקה</p><p class="q t">מה השתנה ב-PA-12 מאז העדכון אתמול?</p></div>
</div>
<p class="fill corner t">להחליף בשאלות אמיתיות מהשבוע</p>{GRAIN}"""),

    ("ask", "איך שואלים טוב: מה, איפה ומתי. ככה רפיקי בודק את הדבר הנכון. אם חסר משהו, הוא ישאל.", f"""
<h2 class="t">שאלה טובה בשלוש מילים</h2>
<div class="wwh">
  <div><p class="w pk">מה</p><p class="t">המונח המדויק<br>צימוד בשרת, לא סתם צימוד</p></div>
  <div><p class="w bl">איפה</p><p class="t">שרת, חוק, טופיק או לקוח</p></div>
  <div><p class="w pk">מתי</p><p class="t">חלון זמן<br>מ-10:30 עד 11:00</p></div>
</div>
<div class="ex"><p class="bad t">יש בעיה בצימוד?</p><p class="good t">יש צימוד בשרת PA-12 מ-10:30?</p></div>
<p class="hint t">חסר משהו? רפיקי ישאל לפני שהוא בודק.</p>{GRAIN}"""),

    ("path", "רפיקי בודק לאורך כל המסלול, מההתחלה, ומצביע על המקום הראשון שבו משהו סוטה. את התחנות ממלא הצוות.", f"""
<h2 class="t">בודק את כל המסלול, מההתחלה</h2>
<div class="track">{''.join(f'<div class="stn"><i></i><p class="fill t">תחנה {k}</p></div>' for k in range(1, 6))}</div>
<p class="say2 t">ומצביע על המקום הראשון שבו משהו סוטה.</p>
<p class="fill corner t">להשלים: שמות התחנות במסלול</p>{GRAIN}"""),

    ("does", "מה כן ומה לא. רפיקי קורא וממליץ, אדם מבצע. לכל ממצא יש ראיה, וכשאין נתונים הוא אומר שהוא לא יודע.", f"""
<div class="cols">
  <div class="cc"><p class="colh bl">כן</p><p class="t">בודק מטריקות, לוגים וקריאות</p><p class="t">מוצא שרת, פורט וחוק</p><p class="t">מביא ראיה לכל ממצא</p><p class="t">ממליץ מה לעשות ולמי לפנות</p><p class="t">מגיב על משימות ב-Jira</p></div>
  <div class="cc"><p class="colh pk">לא</p><p class="t">לא משנה הגדרות</p><p class="t">לא מפעיל מחדש שום דבר</p><p class="t">לא סוגר קריאות לבד</p><p class="t">לא רואה שיחות של אחרים</p><p class="t">לא ממציא: בלי נתונים, אומר "לא יודע"</p></div>
</div>{GRAIN}"""),

    ("background", "גם כשלא שואלים: כל שעה רפיקי בודק את המטריקות מול אותה שעה בשבוע שעבר ומתריע לצוות לפני שההתראה קופצת. וכל בוקר ב-09:00 התורן מקבל דוח: מה קרה בלילה ומה עדיין פתוח.", f"""
<h2 class="t">גם כשלא שואלים</h2>
<div class="bg2">
  <div><p class="w bl">כל שעה</p><p class="t">בודק את המטריקות מול אותה שעה בשבוע שעבר, ומתריע לצוות לפני שההתראה קופצת</p></div>
  <div><p class="w pk">09:00</p><p class="t">דוח בוקר לתורן: מה קרה בלילה, ומה עדיין פתוח</p></div>
</div>
<p class="say5 t">לפעמים התקלה כבר מזוהה, עוד לפני שפניתם.</p>{GRAIN}"""),

    ("meteor", "מתי פונים לצוות מטאור. רפיקי הוא שכבת המענה הראשונה, לא האחרונה.", f"""
<h2 class="t">מתי פונים לצוות מטאור</h2>
<div class="mt">
  <div><p class="w pk">לשנות</p><p class="t">צריך לשנות הגדרה, חוק,<br>או להפעיל משהו מחדש</p></div>
  <div><p class="w bl">לא מספיק</p><p class="t">התשובה לא פתרה,<br>או שנראה שהיא לא נכונה</p></div>
  <div><p class="w pk">לא שלנו</p><p class="t">התקלה בתחום של צוות אחר.<br>רפיקי יגיד למי לפנות</p></div>
</div>
<p class="say4 t">רפיקי הוא שכבת המענה הראשונה, לא האחרונה.</p>
<p class="fill corner t">להשלים: איך פונים לצוות מטאור</p>{GRAIN}"""),

    ("beforeafter", "פעם והיום. פעם התורן קפץ בין לוחות ניטור. היום שאלה אחת במטרמוסט, ורפיקי מוצא איפה. השקף הבא שם לזה מספרים.", f"""
<div class="ba">
  <figure class="pn before"><p class="w bl">פעם</p><img src="{BA_BEFORE}" alt=""><p class="cap t">התורן קופץ בין לוחות הניטור</p></figure>
  <figure class="pn after"><p class="w pk">היום</p><img src="{BA_AFTER}" alt=""><p class="cap t">שאלה אחת במטרמוסט, תשובה עם מיקום</p></figure>
</div>{GRAIN}"""),

    ("numbers", "אותה תקלה: שעה ו-39 דקות בלי רפיקי, 12 דקות איתו. להחליף בתקלה אמיתית.", f"""
<div class="big"><span class="n1">1:39</span><span class="n2">0:12</span></div>
<div class="leg"><p><i class="sw b"></i><span class="t">בלי רפיקי: שעה ו-39 דקות מהתראה למיקום</span></p><p><i class="sw p"></i><span class="t">עם רפיקי: 12 דקות, אותה תקלה</span></p><p class="fill t">להשלים: תקלה אמיתית (מספרים לדוגמה)</p></div>{GRAIN}"""),

    ("feedback", "פידבק משפר אותו. כל תשובה לא טובה נכנסת לבדיקות הקבועות, ומה שעבד נשמר כסקיל. ככה הוא לומד מכל תקלה.", f"""
<div class="qm"><span class="bl">?</span><span class="pk">!</span></div>
<h2 class="t">תשובה לא טובה?<br>תגידו לו.</h2>
<p class="say3 t">כל תשובה שסומנה כלא טובה נכנסת לבדיקות הקבועות, ולא חוזרת. ומה שעבד נשמר אצלו כידע לפעם הבאה.</p>
<p class="fill corner t">להשלים: איך נותנים פידבק אצלכם</p>{GRAIN}"""),

    ("next", "מה הלאה: בודקים אותו אחרי כל שינוי עם סט שאלות קבוע, יכולות חדשות נבדקות קודם בסביבת ניסוי נפרדת, וכל תקלה שנפתרת הופכת לידע שלו.", f"""
<h2 class="t">מה הלאה</h2>
<div class="nx3">
  <div><p class="w pk">נבדק</p><p class="t">אחרי כל שינוי, עם סט שאלות קבוע</p></div>
  <div><p class="w bl">מנוסה</p><p class="t">יכולות חדשות נבדקות קודם בסביבת ניסוי נפרדת</p></div>
  <div><p class="w pk">לומד</p><p class="t">כל תקלה שנפתרת הופכת לידע שלו</p></div>
</div>{GRAIN}"""),

    ("close", "סיום: איך מתחילים עכשיו.", f"""
<div class="mandrill sm"><img class="ink" src="{b64('riso-blue.png')}"><img class="ink" src="{b64('riso-pink.png')}"></div>
<h2 class="t">מתחילים עכשיו</h2>
<p class="go t">הודעה פרטית ל-Rafiki במטרמוסט.</p>
<p class="fill t">להשלים: ערוץ ואיש קשר בצוות מטאור</p>{GRAIN}"""),
]

CUST_CSS = WIN_CSS + f"""
.slide{{background:#FBFBF8;color:{BLUE}}}
.grain{{position:absolute;inset:0;background:url({b64('grain.png')}) repeat;background-size:256px 256px;mix-blend-mode:multiply;opacity:.45;pointer-events:none}}
.pk{{color:{PINK}}}.bl{{color:{BLUE}}}
h1,.huge span,.w,.big span,.colh{{mix-blend-mode:multiply}}
h2{{position:absolute;right:120px;top:110px;font-size:110px;font-weight:800;font-stretch:80%;letter-spacing:-.02em;line-height:1;color:{BLUE};mix-blend-mode:multiply}}
.fill{{background:#FFE800;color:#16181B;font-weight:700;padding:6px 16px;display:inline-block;font-size:24px;mix-blend-mode:multiply}}
.fill.corner{{position:absolute;left:110px;bottom:60px}}
.fill.done{{background:none}}
.mandrill{{position:absolute;left:40px;top:-40px;width:1160px;height:1160px}}
.mandrill .ink{{position:absolute;inset:0;width:100%;height:100%;mix-blend-mode:multiply}}
.s-cover h1{{position:absolute;right:110px;top:150px;font-size:330px;font-weight:800;font-stretch:75%;letter-spacing:-.02em;line-height:.9}}
.s-cover .ghost{{transform:translate(-9px,7px);opacity:.9}}
.s-cover .line{{position:absolute;right:120px;top:560px;font-size:44px;font-weight:700;line-height:1.35;width:720px}}
.s-cover .meta{{position:absolute;right:120px;bottom:80px;font-size:26px;font-weight:700;color:{PINK}}}
.s-problem .huge{{position:absolute;left:60px;top:40px;direction:ltr}}
.s-problem .huge span{{font-size:640px;font-weight:800;font-stretch:75%;letter-spacing:-.04em;line-height:1}}
.s-problem .say{{position:absolute;right:120px;bottom:150px;font-size:64px;font-weight:800;line-height:1.2;color:{PINK};mix-blend-mode:multiply}}
.s-what .kick{{position:absolute;right:120px;top:170px;font-size:44px;font-weight:700;color:{PINK}}}
.s-what .three{{position:absolute;right:120px;left:120px;top:300px}}
.s-what .three p{{font-size:128px;font-weight:800;font-stretch:80%;line-height:1.12;letter-spacing:-.02em;margin-bottom:26px}}
.s-what .three span{{color:{PINK}}}
.s-product .stage{{position:absolute;left:110px;top:220px;transform:rotate(-2deg)}}
.s-product .win{{box-shadow:14px 14px 0 {PINK},0 0 0 3px {BLUE}}}
.s-product .copy2{{position:absolute;right:120px;top:250px;width:620px}}
.s-product .copy2 h2{{position:static}}
.s-product .copy2 p{{font-size:38px;font-weight:700;margin-top:34px;color:{PINK};mix-blend-mode:multiply}}
.s-jira .tk{{position:absolute;left:110px;top:250px;width:930px;background:#fff;padding:48px 54px;transform:rotate(-2deg);
  box-shadow:14px 14px 0 {PINK},0 0 0 3px {BLUE};color:#1B1D22;font-size:29px}}
.s-jira .key{{font:700 22px 'Mono','OS';color:#1B6FE0;direction:ltr;text-align:right}}
.s-jira .ttl{{font-size:48px;font-weight:800;margin-top:10px}}
.s-jira .meta2{{display:flex;gap:14px;margin:20px 0 30px}}
.s-jira .meta2 span{{background:#EEF0F4;padding:6px 14px;border-radius:4px;font-size:20px;font-weight:700}}
.s-jira .cm{{display:flex;gap:18px;border-top:1px solid #E1E3E8;padding-top:28px}}
.s-jira .cm img{{width:52px;height:52px;border-radius:50%;flex:none}}
.s-jira .cm b{{font-size:24px}}.s-jira .cm time{{color:#8A8F98;font-size:18px;margin-inline-start:10px}}
.s-jira .cm p{{margin-top:8px;line-height:1.5}}
.s-jira .cm .rec{{background:#F3F6FB;padding:10px 14px;border-radius:6px;margin-top:14px}}
.s-jira .copy3{{position:absolute;right:110px;top:230px;width:730px}}
.s-jira .copy3 h2{{position:static}}
.s-jira .copy3 p{{max-width:580px;font-size:34px;font-weight:700;line-height:1.4;margin-top:40px;color:{PINK};mix-blend-mode:multiply}}
.s-examples .qs{{position:absolute;right:120px;left:120px;top:320px;display:grid;grid-template-columns:repeat(3,1fr);gap:90px 70px}}
.s-examples .qs>div{{border-top:6px solid {BLUE};padding-top:22px;mix-blend-mode:multiply}}
.s-examples .tp{{font-size:64px;font-weight:800;font-stretch:80%;color:{PINK};line-height:1}}
.s-examples .q{{font-size:36px;font-weight:700;line-height:1.4;margin-top:18px;color:#16181B}}
.s-background .bg2{{position:absolute;right:120px;left:120px;top:300px;display:grid;grid-template-columns:1fr 1fr;gap:130px}}
.s-background .w{{white-space:nowrap;font-size:230px;font-weight:800;font-stretch:75%;line-height:.9;mix-blend-mode:multiply;direction:rtl}}
.s-background .bg2>div:last-child .w{{direction:ltr;text-align:right}}
.s-background .bg2 p.t{{font-size:36px;font-weight:700;line-height:1.4;margin-top:30px;color:#16181B}}
.s-background .say5{{position:absolute;right:120px;bottom:120px;font-size:46px;font-weight:800;color:{PINK};mix-blend-mode:multiply}}
.s-meteor .mt{{position:absolute;right:120px;left:120px;top:310px;display:grid;grid-template-columns:repeat(3,1fr);gap:70px}}
.s-meteor .w{{white-space:nowrap;font-size:125px;font-weight:800;font-stretch:75%;line-height:.95;mix-blend-mode:multiply}}
.s-meteor .mt p.t{{font-size:34px;font-weight:700;line-height:1.4;margin-top:24px;color:#16181B}}
.s-meteor .say4{{position:absolute;right:120px;bottom:150px;font-size:48px;font-weight:800;color:{PINK};mix-blend-mode:multiply}}
.s-ask .wwh{{position:absolute;right:120px;left:120px;top:290px;display:grid;grid-template-columns:repeat(3,1fr);gap:60px}}
.s-ask .w{{font-size:220px;font-weight:800;font-stretch:75%;line-height:.9}}
.s-ask .wwh p.t{{font-size:30px;font-weight:700;line-height:1.4;margin-top:18px;color:#16181B}}
.s-ask .ex{{position:absolute;right:120px;left:120px;bottom:180px;display:grid;grid-template-columns:1fr 1fr;gap:60px;font-size:40px;font-weight:700}}
.s-ask .bad{{color:#8C8F94;text-decoration:line-through;text-decoration-thickness:3px}}
.s-ask .good{{color:{BLUE}}}
.s-ask .hint{{position:absolute;right:120px;bottom:90px;font-size:28px;font-weight:700;color:{PINK};mix-blend-mode:multiply}}
.s-path .track{{position:absolute;right:160px;left:160px;top:470px;display:flex;justify-content:space-between}}
.s-path .track::before{{content:"";position:absolute;right:0;left:0;top:36px;height:10px;background:{BLUE};mix-blend-mode:multiply}}
.s-path .stn{{position:relative;text-align:center;width:220px}}
.s-path .stn i{{display:block;width:82px;height:82px;border-radius:50%;background:{PINK};margin:0 auto;mix-blend-mode:multiply}}
.s-path .stn .fill{{margin-top:30px;font-size:28px}}
.s-path .say2{{position:absolute;right:120px;top:720px;font-size:48px;font-weight:800;color:{PINK};mix-blend-mode:multiply}}
.s-does .cols{{position:absolute;right:120px;left:120px;top:110px;display:grid;grid-template-columns:1fr 1fr;gap:90px}}
.s-does .colh{{font-size:260px;font-weight:800;font-stretch:75%;line-height:.85;margin-bottom:40px}}
.s-does .cc p.t{{font-size:40px;font-weight:700;line-height:1.3;margin-bottom:18px;color:#16181B}}
.s-beforeafter figure{{margin:0}}
.s-beforeafter .ba{{position:absolute;right:130px;left:130px;top:70px;display:grid;grid-template-columns:1fr 1fr;gap:110px}}
.s-beforeafter .w{{font-size:150px;font-weight:800;font-stretch:75%;line-height:.95;margin-bottom:26px}}
.s-beforeafter img{{display:block;width:100%;aspect-ratio:1600/1290;object-fit:cover}}
.s-beforeafter .before img{{transform:rotate(1.5deg);box-shadow:-14px 14px 0 {BLUE},0 0 0 3px {BLUE}}}
.s-beforeafter .after img{{transform:rotate(-1.5deg);box-shadow:14px 14px 0 {PINK},0 0 0 3px {BLUE}}}
.s-beforeafter .cap{{font-size:34px;font-weight:700;margin-top:40px;color:#16181B}}
.s-numbers .big span{{position:absolute;font-weight:800;font-stretch:75%;letter-spacing:-.04em;line-height:.8;direction:ltr}}
.s-numbers .n1{{left:60px;top:170px;font-size:690px;color:{BLUE}}}
.s-numbers .n2{{left:780px;bottom:40px;font-size:470px;color:{PINK}}}
.s-numbers .leg{{position:absolute;right:120px;top:120px;font-size:32px;font-weight:700;line-height:1.7;color:#16181B;width:660px}}
.s-numbers .leg .fill{{margin-top:16px}}
.s-numbers .sw{{display:inline-block;width:22px;height:22px;margin-inline-end:14px;vertical-align:-3px}}
.s-numbers .sw.b{{background:{BLUE}}}.s-numbers .sw.p{{background:{PINK}}}
.s-feedback h2{{top:200px;font-size:150px;color:{PINK}}}
.s-feedback .qm{{position:absolute;left:120px;top:20px;direction:ltr;font-weight:800;font-stretch:75%;line-height:1}}
.s-feedback .qm span{{font-size:900px;mix-blend-mode:multiply;display:inline-block}}.s-feedback .qm .pk{{margin-left:-120px}}
.s-feedback .say3{{position:absolute;right:120px;top:620px;font-size:44px;font-weight:700;line-height:1.35;width:900px}}
.s-next .nx3{{position:absolute;right:120px;left:120px;top:300px}}
.s-next .nx3>div{{display:grid;grid-template-columns:420px 1fr;align-items:center;gap:50px;padding:14px 0;border-bottom:4px solid {BLUE};mix-blend-mode:multiply}}
.s-next .w{{font-size:150px;font-weight:800;font-stretch:75%;line-height:1;mix-blend-mode:multiply}}
.s-next .nx3 p.t{{font-size:44px;font-weight:700;line-height:1.3;color:#16181B}}
.s-close .mandrill.sm{{left:80px;top:140px;width:800px;height:800px}}
.s-close h2{{top:300px;font-size:150px}}
.s-close .go{{position:absolute;right:120px;top:500px;font-size:54px;font-weight:800;color:{PINK};mix-blend-mode:multiply}}
.s-close .fill{{position:absolute;right:120px;top:620px;font-size:30px}}
"""

DECKS = {
    "exec": {"title": "Rafiki · מצגת מנהלים", "file": "rafiki-exec", "slides": EXEC_SLIDES, "css": EXEC_CSS, "dark_ui": False},
    "customer": {"title": "Rafiki · מצגת לקוחות", "file": "rafiki-customers", "slides": CUST_SLIDES, "css": CUST_CSS, "dark_ui": False},
}
