# Generates project/slides/*.html. Slides' renderer lays out LTR and ignores CSS direction,
# so RTL is done by hand: rows are written right-to-left in reverse source order, Hebrew text
# is wrapped in RLE...PDF so bidi resolves with an RTL base, and text is right-aligned in CSS.
import re, pathlib
OUT = pathlib.Path(__file__).resolve().parents[1] / 'project' / 'slides'
HEB = re.compile('[֐-׿]')
def R(s):  # RTL embedding for a text run that contains Hebrew
    return f'‫{s}‬' if HEB.search(s) else s
def p(cls, s, extra=''):
    c = f' class="{cls}"' if cls else ''
    return f'<p{c}{extra}>{R(s)}</p>'
def rise(i): return f' rise" style="--i:{i}"'
FOOT = '<div class="foot"><p class="pg"></p><p>Rafiki · NOC Agent Architecture</p></div>'
def head(k, t): return f'<div class="head">\n{p("kicker", k)}\n<h2>{R(t)}</h2>\n</div>'
def notes(s): return f'<aside>{s}</aside>'
def rtl(items): return list(reversed(items))  # visual right-to-left = reversed source
def chain(chips, hot=None, cls='chain'):
    parts = []
    for i, c in enumerate(chips):
        if i: parts.append('<p class="arr">←</p>')
        parts.append(p('chip hot' if c == hot else 'chip', c))
    return f'<div class="{cls}">' + ''.join(rtl(parts)) + '</div>'
def li(t, d, last=False):
    return f'<div class="li{" last" if last else ""}"><p class="t">{t}</p>{p("d", d)}</div>'
def kv(k, v, tag=None, last=False):
    t = p('tag', tag) if tag else ''
    return f'<div class="kv{" last" if last else ""}"><p class="k">{k}</p>{p("v", v)}{t}</div>'
def kvt(rows, i=0, extra=''):
    body = '\n'.join(kv(*r[:2], tag=(r[2] if len(r) > 2 else None), last=(n == len(rows) - 1)) for n, r in enumerate(rows))
    return (f'<div class="kvt{extra}{rise(i)}>\n<div class="kvh"><p class="hk">הגדרה</p>{p("hv", "מה היא עושה")}</div>\n{body}\n</div>')
slides = {}

slides['cover'] = f'''<section id="cover" class="cover" data-transition="fade">
<x-shape class="halo" kind="ellipse"></x-shape>
<x-shape class="orbit" kind="ellipse"></x-shape>
<img class="logo" src="/_blob/ba9149727fcb38bd9210e8bd6926c176" alt="Rafiki logo">
<div class="block">
<p class="ck">NOC AGENT</p>
<h1>Rafiki</h1>
<div class="rulewrap"><div class="rule"></div></div>
<p class="cs">Architecture</p>
</div>
<div class="colophon">
<p class="cm">December 2026</p>
<p class="cm sep">Read-only</p>
<p class="cm sep end">Hermes Agent v0.22.5</p>
</div>
{notes("Rafiki הוא סוכן NOC שרץ על Hermes Agent של Nous Research, בגרסה נעולה v0.22.5. הוא קורא בלבד: לא משנה שום דבר בפרודקשן. המצגת עוברת על מה הוא עושה, איך הוא בנוי, איך הוא מוגן ומה הלאה.")}
</section>'''

nodes = [("01", "פותר תקלה", "חוקר עם הכלים ומגיע לפתרון", 640, 0, False),
         ("02", "שומר מה שעבד", "הופך את הפתרון ל-skill", 0, 0, False),
         ("03", "משתפר בשימוש", "מהיר יותר בפעם הבאה, ומעדכן את ה-skill", 0, 430, False),
         ("04", "מכיר אותנו", "זוכר את הצוות, המערכות והשיחות", 640, 430, True)]
node_html = '\n'.join(f'<div class="node{" hot" if hot else ""}" style="left:{x}px;top:{y}px">{p("nn", n)}{p("nt", t)}{p("nd", d)}</div>' for n, t, d, x, y, hot in nodes)
ring = '<svg class="ring" aria-label="" width="980" height="620" viewBox="0 0 980 620"><ellipse cx="490" cy="310" rx="300" ry="255" fill="none" stroke="#6B5646" stroke-width="2" stroke-dasharray="6 9"/></svg>'
tl = [("יום 1", "עובד לפי ה-skills שכתבנו"), ("תוך כדי עבודה", "מוסיף skills מתקלות שפתר"), ("לאורך זמן", "מכיר את המסלולים, השרתים והצוות")]
tl_html = '\n'.join(f'<div class="tli{" last" if n == len(tl) - 1 else ""}{rise(5 + n)}>{p("tlt", t)}{p("tld", d)}</div>' for n, (t, d) in enumerate(tl))
slides['learn'] = f'''<section id="learn" class="dark">
{head("היתרון המרכזי", "סוכן שלומד אותנו עם הזמן")}
<div class="lrn">
<div class="tl">
{p("tlh", "ככל שהזמן עובר, הוא מכיר אותנו טוב יותר")}
{tl_html}
</div>
<div class="diagram">
{ring}
{node_html}
<div class="hub"><h3>Hermes</h3>{p("hs", "לולאת למידה")}</div>
</div>
</div>
{FOOT}
{notes("זה היתרון המרכזי של Hermes. הוא פותר תקלה עם הכלים, שומר את מה שעבד כ-skill, משתפר בכל שימוש ומעדכן את ה-skill, ולאורך זמן זוכר את הצוות, המערכות והשיחות. ביום הראשון הוא עובד לפי ה-skills שכתבנו. תוך כדי עבודה הוא מוסיף skills מתקלות שפתר. לאורך זמן הוא מכיר את המסלולים, השרתים והצוות.")}
</section>'''

hats = [("01", "שירות לקוחות", "עונה בצ׳אט ומאתר את מקור התקלה, עם ראיות ושורת מסלול"),
        ("02", "איתור אנומליות", "כל שעה משווה metrics נבחרות לשבוע שעבר, ומתריע רק על חריגה חדשה"),
        ("03", "דוחות ותובנות", "סיכום בוקר ב-09:00: מה פתוח, מה נסגר ומה חוזר"),
        ("04", "טיפול בתקלות", "דוגם משימות Jira, חוקר אותן ומגיב במשימה עם ממצאי החקירה")]
cards = [f'<div class="card{rise(i)}><p class="num">{n}</p><div class="cb"><h3>{R(h)}</h3>{p("txt", d)}</div></div>' for i, (n, h, d) in enumerate(hats)]
slides['what'] = f'''<section id="what">
{head("מה המערכת עושה", "סוכן אחד, ארבעה כובעים")}
<p class="lede">{R('עונה, סורק, מדווח וחוקר. <span class="hi">בלי לשנות שום דבר ב-Production.</span>')}</p>
<div class="row fill">
{chr(10).join(rtl(cards))}
</div>
{FOOT}
{notes("ארבעה תפקידים, סוכן אחד. שירות לקוחות בצ׳אט, איתור אנומליות כל שעה על metrics נבחרות, דוח בוקר ב-09:00, ודגימת משימות Jira: הבוט חוקר אותן ומגיב במשימה עם ממצאי החקירה.")}
</section>'''

herm = [("Mattermost", "ערוצים והודעות פרטיות"), ("state.db", "היסטוריית השיחות והזיכרון"), ("Model ↔ Tools", "הלולאה שמריצה מודל וכלים"),
        ("skills · cron", "טעינת ידע ותזמון מובנה"), ("approvals · deny", "אישורים, חסימות והסתרת secrets"), ("plugins · metrics", "חיבור ל-Langfuse ומדדי בריאות")]
raf = [("SOUL.md", "זהות, כללים ולאיזה skill לפנות"), ("config.yaml", "מודל, אישורים, sessions וניטור"), ("distribution.yaml", "אילו secrets נדרשים, שמות בלבד"),
       ("skills/", "הידע של הצוות, צעד אחר צעד"), ("scripts/", "כלים לכל מקור נתונים, קריאה בלבד"), ("cron/", "אנומליות, דוח בוקר, Jira ו-git sync"),
       ("deploy/", "פריסה ל-OpenShift"), ("evals/ tests/", "בדיקות איכות לתשובות ולקוד")]
def panel(cls, title, sub, rows, i):
    body = '\n'.join(li(t, d, last=(n == len(rows) - 1)) for n, (t, d) in enumerate(rows))
    return f'<div class="panel{(" " + cls) if cls else ""}{rise(i)}>\n<div class="ph"><h3>{title}</h3>{p("sub", sub)}</div>\n{body}\n</div>'
slides['platform'] = f'''<section id="platform">
{head("על מה הוא בנוי", "Hermes היא מערכת ההפעלה, Rafiki הוא האפליקציה")}
<div class="row">
{panel("app", "Rafiki", "repo אחד ב-git · מה שאנחנו הגדרנו", raf, 1)}
{panel("", "Hermes Agent", "קוד פתוח של Nous Research · מה שמגיע מוכן", herm, 0)}
</div>
{FOOT}
{notes("לא כתבנו סוכן מאפס. Hermes נותן את התשתית: חיבור ל-Mattermost, שמירת שיחות, הלולאה של מודל וכלים, skills ו-cron, מנגנון אישורים ו-plugins. אנחנו מגדירים את הידע והכללים, והכול יושב ב-repo אחד שעובר ריוויו. הכלים ב-scripts הם קוד דטרמיניסטי שעושה קריאה בלבד, דרך noc.py.")}
</section>'''

slides['map'] = f'''<section id="map" class="mapslide">
<img src="/_blob/6c7aaf653e68c72511485adb649fc60d" alt="מפת הארכיטקטורה של Rafiki: מי מפעיל את הבוט, OpenShift עם Hermes Gateway ו-Rafiki, מקורות נתונים לקריאה בלבד, LLM, Observability, אבטחה ובקרה, מבנה הריפו, פריסה וגיבוי" style="width:1792px;height:997px;object-fit:contain">
{notes("מבט אחד על כל המערכת. מימין: מי מפעיל את הבוט, Mattermost ו-cron, ולאן חוזרת התשובה. במרכז: ה-pod ב-OpenShift עם Hermes Gateway ו-Rafiki. משמאל: מקורות הנתונים, כולם לקריאה בלבד, ה-LLM שנקרא פעם אחת בסוף, ו-Observability. למטה: שכבת האבטחה, מבנה הריפו והמסלול מ-git main דרך Jenkins ל-OpenShift, עם גיבוי חזרה ל-git.")}
</section>'''

steps = [("1", "הודעה", "משתמש כותב ב-Mattermost, בערוץ או בהודעה פרטית", False),
         ("2", "שיוך ל-session", "הודעה פרטית: session לכל משתמש. ערוץ: session משותף לצוות", False),
         ("3", "בניית הקשר", "SOUL.md, ה-skill המתאים וההיסטוריה של השיחה", False),
         ("4", "כלים, ואז LLM", "כל הכלים רצים יחד דרך noc.py, ורק בסוף DeepSeek V4 מסכם", True),
         ("5", "תשובה", "ממצא, ראיות, מסלול עם סטטוס לכל hop, והמלצה", False)]
sp = []
for i, (n, t, d, hot) in enumerate(steps):
    if i: sp.append('<p class="arr">←</p>')
    sp.append(f'<div class="step{" hot" if hot else ""}{rise(i)}><p class="sn">{n}</p>{p("st", t)}{p("sd", d)}</div>')
route = []
for i, (n, s, c) in enumerate([("ND Bezeq", "ירידה בקצב", "bad"), ("Keysight K1", "פורט 12, חשד", "warn"), ("PA/TBK", "תקין", "good"), ("Kafka", "תקין", "good")]):
    if i: route.append('<p class="arr">←</p>')
    route.append(f'<div class="rc {c}"><p class="rn">{n}</p>{p("rs", s)}</div>')
slides['flow'] = f'''<section id="flow">
{head("Hermes מבפנים", "מה קורה לשאלה, מההודעה עד התשובה")}
<div class="steps">
{chr(10).join(rtl(sp))}
</div>
<div class="lower">
<div class="answer{rise(8)}>
{p("al", "דוגמה לתשובה · להמחשה, לא נתונים אמיתיים")}
<div class="route">{''.join(rtl(route))}</div>
{p("aline", "<b>ממצא:</b> ירידה בתעבורה בחוק הקדמי מ-10:42, כבר באתר ולפני Keysight.")}
{p("aline", "<b>המלצה:</b> הבעיה ב-ND Bezeq. לפנות לצוות אופאל.")}
</div>
<div class="bands">
{p("bd", "<b>ייעול בעזרת Langfuse.</b> התחקור הראה כ-12 סבבים בין LLM לכלים בכל שאלה. עכשיו הכלים רצים קודם, וה-LLM נקרא פעם אחת.")}
{p("bd", "<b>בכל קריאה לכלי.</b> פקודה מסוכנת נעצרת לאישור, רשימת חסימות קבועה, עצירת לולאות כושלות והסתרת secrets.")}
{p("bd", "<b>מאחורי הקלעים.</b> כל תור נרשם ב-Langfuse, ו-metrics נשלחים ל-Grafana.")}
</div>
</div>
{FOOT}
{notes("חמישה שלבים. ההודעה משויכת ל-session: בהודעה פרטית לכל משתמש session משלו, בערוץ session משותף. Hermes בונה הקשר מ-SOUL.md, מה-skill המתאים ומההיסטוריה. השינוי החשוב הוא בשלב 4: התחקור ב-Langfuse הראה כ-12 סבבים של LLM וכלי בכל שאלה, ועכשיו כל הכלים רצים קודם וה-LLM נקרא פעם אחת בסוף. התשובה כוללת שורת מסלול עם סטטוס לכל hop. הדוגמה להמחשה בלבד.")}
</section>'''

def lim_rows(rows):
    return '\n'.join(f'<div class="lr{" last" if n == len(rows) - 1 else ""}">{p("x", x)}{p("n", num)}</div>' for n, (num, x) in enumerate(rows))
mem_rows = [("50KB", "תקרה לכל תוצאת כלי, עד 2,000 שורות"),
            ("50%", "בחצי context, Hermes מסכם את החלק הישן"),
            ("1 שורה", "לכל skill ב-prompt. התוכן נטען רק כשצריך"),
            ("2,200", "תווים לכל היותר בזיכרון הקבוע של Hermes"),
            ("90 יום", "ואז sessions ישנים נמחקים")]
load_rows = [("∞", "sessions במקביל. כל DM נפרד, הערוץ משותף"),
             ("1", "תשובה בכל session. הודעה חדשה עוצרת אותה"),
             ("30 ש׳", "timeout לכל קריאה למקור נתונים"),
             ("20", "ממצאים לכל היותר בריצת cron, בלי כפילויות"),
             ("5", "כשלונות זהים ברצף, והלולאה נעצרת")]
slides['runtime'] = f'''<section id="runtime">
{head("ניהול זיכרון ועומסים", "לכל שכבה יש גבול")}
<div class="lim">
<div class="limcol load{rise(1)}>
<div class="limh">{p("sub", "צ׳אט, cron וכלים")}<h3>{R("עומס")}</h3></div>
{lim_rows(load_rows)}
</div>
<div class="limcol{rise(0)}>
<div class="limh">{p("sub", "context, skills ו-sessions")}<h3>{R("זיכרון")}</h3></div>
{lim_rows(mem_rows)}
</div>
</div>
{p("bd", "<b>צוואר הבקבוק הוא ה-LLM.</b> בעומס התשובה מתעכבת, לא נופלת.")}
{FOOT}
{notes("שני צדדים. זיכרון: כל תוצאת כלי מוגבלת ל-50KB ו-2,000 שורות. כשה-context מגיע לחצי, compression מסכם את הישן ושומר את ההודעות האחרונות. skills נכנסים ל-prompt רק כאינדקס, והתוכן נטען לפי צורך. הזיכרון הקבוע של Hermes מוגבל ל-2,200 ו-1,375 תווים. sessions ישנים נמחקים אחרי 90 יום. עומס: Hermes מריץ sessions במקביל בלי תקרה. כל DM הוא session נפרד, והערוץ הוא session אחד משותף (group_sessions_per_user: false). באותו session רצה תשובה אחת, והודעה חדשה עוצרת אותה. timeout של 30 שניות לכל קריאה למקור נתונים. cron מפעיל את המודל רק כשיש חדש, עד 20 ממצאים בריצה. tool_loop_guardrails עוצר לולאה אחרי 5 כשלונות זהים. צוואר הבקבוק הוא שרת ה-LLM.")}
</section>'''

slides['security'] = f'''<section id="security">
{head("אבטחה", "מה הבוט רשאי לעשות, ומי מדבר איתו")}
{kvt([("approvals.mode: manual", "פקודה מסוכנת נעצרת עד שאדם מאשר. ב-cron היא נחסמת"),
      ("approvals.deny", "חסימה קבועה: כתיבה ל-cluster, ssh, psql, git push וכל כתיבת HTTP"),
      ("agent.disabled_toolsets", "כיבוי כלים שלא בשימוש, כמו execute_code, web ו-browser"),
      ("NOC_JIRA_ALLOW_COMMENT", "הכתיבה היחידה: תגובה ב-Jira, מאחורי מתג"),
      ("MATTERMOST_ALLOWED_USERS", "רק משתמשים שברשימה מדברים עם הבוט"),
      ("protected_instruction_files", "שינוי ב-SOUL.md תמיד דורש אישור"),
      ("Kubernetes Secret", "ה-secrets לא ב-git, רק השמות שלהם"),
      ("NetworkPolicy", "יציאה מה-pod רק ליעדים מוכרים", "מתוכנן")], extra=" dense")}
<p class="band tight{rise(1)}>{R("ההגנה יושבת בהרשאות וב-config, לא ב-prompt.")}</p>
{FOOT}
{notes("כל ההגנות הן הגדרות, לא הוראות ב-prompt. approvals.mode: manual עוצר פקודה מסוכנת עד אישור אדם; ברירת המחדל smart מאפשרת למודל עזר לאשר לבד. בריצות cron אין מי שיאשר, ולכן cron_mode: deny חוסם. רשימת ה-deny חוסמת תמיד, גם כשהאישורים כבויים. disabled_toolsets מכבה כלים שלא בשימוש: execute_code מריץ Python שרשימת החסימות לא רואה, ו-web ו-browser לא רלוונטיים ברשת סגורה. הכתיבה היחידה: תגובה ב-Jira מאחורי מתג. רק משתמשים מורשים, SOUL.md מוגן, secrets ב-Kubernetes Secret. NetworkPolicy של OpenShift מתוכנן. אחרי השדרוג ל-v0.23.6 נוסיף approvers_only.")}
</section>'''

slides['ops'] = f'''<section id="ops">
{head("תפעול", "גיבוי וניטור")}
<div class="grid2">
<div class="card blue{rise(2)}>{p("q", "ניטור · מה קרה בתשובה?")}<h3>Langfuse</h3>{p("txt", "trace לכל תור: סבבים, כלים, tokens וזמן. ה-secrets מוסתרים.")}<p class="codeline">HERMES_LANGFUSE_CAPTURE: sanitized</p></div>
<div class="card{rise(0)}>{p("q", "גיבוי · Git")}<h3>Hermes</h3>{p("txt", "SOUL, config, skills ו-scripts מגובים ב-git. ה-image נבנה מ-git.")}</div>
<div class="card blue{rise(3)}>{p("q", "ניטור · האם הבוט חי?")}<h3>Grafana</h3>{chain(["Hermes", "OTel", "Prometheus", "Grafana"])}{p("txt", "שלוש התראות: חי, מחובר ל-Mattermost, cron בזמן.")}</div>
<div class="card{rise(1)}>{p("q", "גיבוי · Artifactory")}<h3>DB</h3>{p("txt", "שיחות, מצב cron, אנומליות ו-audit מגובים ל-Artifactory.")}{p("it", "<b>קריסה:</b> מקימים מחדש מ-git ומשחזרים את ה-DB מ-Artifactory")}</div>
</div>
{p("bd", "<b>צריך את שניהם.</b> בוט שנפל לא שולח traces, ולכן Grafana בודק שהוא חי.")}
{FOOT}
{notes("גיבוי: Hermes, כלומר הקוד, ה-skills וה-config, מגובה ב-git, וה-image נבנה ממנו, כך שכל עלייה זהה למה שב-git. ה-DB מגובה ל-Artifactory באופן קבוע. אם המערכת קורסת מקימים מחדש מ-git ומשחזרים את ה-DB מ-Artifactory. ניטור: Langfuse עונה מה קרה בתשובה מסוימת, עם traces מסוננים. Grafana עונה האם הבוט חי, דרך OTLP ל-OTel Collector ול-Prometheus. בוט שנפל לא שולח traces, ולכן צריך את שניהם.")}
</section>'''

todo = [("01", "ניהול גרסאות של Hermes", "מסלול קבוע לשדרוג: Sandbox, staging, ואז פרודקשן. הבאה בתור: v0.23.6", False),
        ("02", "Sandbox", "Hermes נפרד ברשת הסגורה, בלי גישה למערכות הפרודקשן. שם הוא לומד ומשתנה בחופשיות", False),
        ("03", "האם Hermes ישנה את ה-skills שלנו?", "כרגע לא, בגלל אבטחה. אפשרות: שינוי שמחכה לאישור בערוץ, רק ממשתמשים מוגדרים", True),
        ("04", "בדיקות eval על בסיס Langfuse", "שאלות אמיתיות מה-traces כסט בדיקה, לפני ואחרי כל שינוי", False)]
def todo_card(i, n, t, d, hot, wide=False):
    tag = p("tag", "החלטה פתוחה") if hot else ""
    top = f'<div class="tdtop">{tag}{p("tdn", n)}</div>'
    desc = p("tdd", d) if d else ""
    return f'<div class="tdc{" hot" if hot else ""}{" wide" if wide else ""}{rise(i)}>{top}{p("tdt", t)}{desc}</div>'
cards_t = [todo_card(i, *x) for i, x in enumerate(todo)]
slides['next'] = f'''<section id="next" class="dark">
<div class="head"><h2>{R("מה נשאר לעשות")}</h2><div class="rulewrap"><div class="hrule"></div></div></div>
<div class="tdgrid">
{cards_t[1]}
{cards_t[0]}
{cards_t[3]}
{cards_t[2]}
</div>
{FOOT}
{notes("ארבעה דברים פתוחים. ניהול גרסאות: כל גרסה חדשה של Hermes עוברת Sandbox ו-staging ורק אז פרודקשן. הבאה בתור היא v0.23.6, שמוסיפה גם approvers_only. Sandbox: סביבת Hermes מופרדת ברשת הסגורה, בלי גישה למערכות הפרודקשן, כך שאפשר לתת לו ללמוד ולשנות את עצמו בלי סיכון. החלטה פתוחה: האם לתת ל-Hermes לשנות את ה-skills שלנו בפרודקשן. כרגע לא, בגלל אבטחה. האפשרות: כל שינוי מחכה לאישור בערוץ, ורק משתמשים מוגדרים יכולים לאשר. בדיקות eval: שאלות אמיתיות מתוך ה-traces ב-Langfuse משמשות סט בדיקה לפני ואחרי כל שינוי.")}
</section>'''

for k, v in slides.items():
    (OUT / f'{k}.html').write_text(v + '\n', encoding='utf-8')
print(len(slides))
