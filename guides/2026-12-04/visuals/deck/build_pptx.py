#!/usr/bin/env python3
"""Build the editable PowerPoint version of the detailed architecture deck (Hebrew, RTL, Arial).

Same content as deck.html. Run: python3 build_pptx.py  -> rafiki-architecture-detailed.pptx
Needs python-pptx. Offline: Arial only, the logo from this folder.
"""
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

HERE = Path(__file__).parent
W, H = 1920, 1080                      # design grid in px, mapped to 13.333 x 7.5 in
PX = Emu(int(12192000 / W))            # EMU per px

C = {k: RGBColor.from_string(v) for k, v in {
    "bg": "F7F1E8", "bg2": "EFE6D8", "card": "FFFDF9", "line": "E3D5C1", "ink": "1A120C", "ink2": "4A3A2D",
    "ink3": "6B5442", "accent": "C9540A", "accentSoft": "FBE7D3", "dark": "1E1611", "darkInk": "F7F1E8",
    "darkSoft": "D9CBB8", "darkCard": "2A1F18", "tele": "6B3FA0", "teleSoft": "F1E8F8", "teleBg": "FBF7FE",
    "ok": "1F7A45", "okSoft": "E3F2E9", "blue": "2A63A6", "blueSoft": "E6EFF9", "blueBg": "F4F8FD", "appBg": "FFF8F0",
}.items()}
FONT = "Arial"


def px(v):
    return Emu(int(v * PX))


def bg(slide, color):
    f = slide.background.fill
    f.solid()
    f.fore_color.rgb = C[color]


def box(slide, x, y, w, h, fill=None, line=None, radius=True, lw=2):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                 px(x), px(y), px(w), px(h))
    if radius:
        shp.adjustments[0] = min(0.5, 24 / min(w, h))
    if fill:
        shp.fill.solid()
        shp.fill.fore_color.rgb = C[fill]
    else:
        shp.fill.background()
    if line:
        shp.line.color.rgb = C[line]
        shp.line.width = Pt(lw * 0.5)
    else:
        shp.line.fill.background()
    shp.shadow.inherit = False
    shp.text_frame.text = ""
    return shp


def text(slide, x, y, w, h, runs, size=28, color="ink2", bold=False, align="r", anchor="t", ltr=False, spacing=1.15):
    """runs: str, or list of paragraphs; a paragraph is str or list of (text, {color,bold,size}) tuples."""
    tb = slide.shapes.add_textbox(px(x), px(y), px(w), px(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}[anchor]
    paras = runs if isinstance(runs, list) else [runs]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = {"r": PP_ALIGN.RIGHT, "l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER}[align]
        p.line_spacing = spacing
        if not ltr:
            p._p.get_or_add_pPr().set("rtl", "1")
        for t, opt in ([(para, {})] if isinstance(para, str) else para):
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = FONT
            f.size = Pt(opt.get("size", size) * 0.5)   # 1920px = 960pt
            f.bold = opt.get("bold", bold)
            f.color.rgb = C[opt.get("color", color)]
            rpr = r._r.get_or_add_rPr()
            rpr.set("lang", "en-US" if ltr else "he-IL")
            cs = rpr.makeelement(qn("a:cs"), {"typeface": FONT})
            rpr.append(cs)
    return tb


def header(slide, eyebrow, title, dark=False):
    text(slide, 120, 88, 1680, 40, eyebrow, size=26, color="accent", bold=True)
    text(slide, 120, 132, 1680, 90, title, size=64, color="darkInk" if dark else "ink", bold=True)


def footer(slide, n, dark=False):
    col = "darkSoft" if dark else "ink3"
    text(slide, 120, 1000, 900, 34, "Rafiki · NOC Agent Architecture", size=22, color=col)
    text(slide, 1700, 1000, 100, 34, str(n), size=22, color=col, align="l", ltr=True)


def table(slide, x, y, w, rows, kw=600, rh=86):
    box(slide, x, y, w, 64 + rh * len(rows), fill="card", line="line")
    box(slide, x + 2, y + 2, w - 4, 62, fill="bg2", radius=False)
    text(slide, x + w - 30 - 600, y + 16, 600, 34, "הגדרה", size=24, color="ink3", bold=True)
    text(slide, x + 30, y + 16, w - kw - 90, 34, "מה היא עושה", size=24, color="ink3", bold=True)
    for i, (k, v) in enumerate(rows):
        ry = y + 64 + i * rh
        if i:
            box(slide, x + 20, ry, w - 40, 2, fill="line", radius=False)
        text(slide, x + w - 30 - kw, ry, kw, rh, k, size=24, color="ink", bold=True, anchor="m", ltr=True, align="r")
        text(slide, x + 30, ry, w - kw - 90, rh, v, size=28, anchor="m")


def three_cards(slide, cards, top=260, h=560):
    cw = (1680 - 2 * 32) / 3
    for i, (title, q, items, col) in enumerate(cards):
        cx = 1800 - (i + 1) * cw - i * 32
        box(slide, cx, top, cw, h, fill="card", line="line")
        box(slide, cx, top, cw, 10, fill=col, radius=False)
        text(slide, cx + 36, top + 40, cw - 72, 50, title, size=36, color="ink", bold=True)
        text(slide, cx + 36, top + 96, cw - 72, 36, q, size=24, color="ink3")
        text(slide, cx + 36, top + 150, cw - 72, h - 170, ["• " + t for t in items], size=27, spacing=1.35)


def ref(slide, x, y, label):
    """Small grey 'slide N' chip, x/y = top-left."""
    w = 24 + 11 * len(label)
    box(slide, x, y, w, 30, fill="bg2")
    text(slide, x, y, w, 30, label, size=17, color="ink3", bold=True, align="c", anchor="m")


def lines_tile(slide, x, y, w, h, title, lines, top=None, fill="card", line="line", lw=2, chip=None, tsize=25):
    box(slide, x, y, w, h, fill=fill, line=line, lw=lw)
    if top:
        box(slide, x, y, w, 8, fill=top, radius=False)
    text(slide, x + 18, y + 16, w - 36, 36, title, size=tsize, color="ink", bold=True)
    text(slide, x + 18, y + 56, w - 36, h - 64, lines, size=20, spacing=1.3)
    if chip:
        ref(slide, x + 14, y + 14, chip)


def build():
    prs = Presentation()
    prs.slide_width, prs.slide_height = px(W), px(H)
    blank = prs.slide_layouts[6]

    # 1 cover
    s = prs.slides.add_slide(blank)
    bg(s, "dark")
    box(s, 1660, 330, 140, 10, fill="accent", radius=False)
    text(s, 700, 360, 1100, 170, "Rafiki", size=150, color="darkInk", bold=True)
    text(s, 560, 540, 1240, 60, "NOC Agent · Architecture", size=44, color="darkSoft", ltr=True, align="r")
    for i, t in enumerate(["Read-only", "Hermes v0.22.5"]):
        bx = 1800 - (i + 1) * 300 - i * 16
        b = box(s, bx, 660, 300, 64, line="darkSoft")
        text(s, bx, 660, 300, 64, t, size=28, color="darkInk", bold=True, align="c", anchor="m", ltr=True)
    s.shapes.add_picture(str(HERE / "rafiki-logo-512.png"), px(120), px(330), px(420), px(420))

    # 2 overview: everything on one page
    s = prs.slides.add_slide(blank)
    bg(s, "bg")
    header(s, "במבט אחד", "Rafiki על דף אחד")
    box(s, 120, 238, 1680, 96, fill="card", line="line")
    text(s, 1580, 238, 200, 96, "מה הוא עושה", size=26, color="ink", bold=True, anchor="m")
    pills = [("שירות לקוחות", "עונה בצ׳אט ומאתר את מקור התקלה"), ("ניטור אנומליות", "כל 5 דקות, רק חריגה חדשה"),
             ("דוח בוקר", "09:00: פתוח, נסגר, חוזר"), ("תקלות Jira", "חוקר. הכתיבה היחידה: תגובה")]
    for i, (h, d) in enumerate(pills):
        px_ = 1560 - (i + 1) * 312 - i * 18
        box(s, px_, 251, 312, 70, fill="bg")
        text(s, px_ + 16, 255, 280, 62, [[(h, {"bold": True, "color": "ink", "size": 22})], d], size=18, color="ink3", anchor="m")
    ref(s, 136, 250, "שקף 3")

    text(s, 1500, 344, 300, 34, "מסלול של שאלה", size=20, color="accent", bold=True, anchor="m")
    ref(s, 1400, 346, "שקף 5")
    y2, h2 = 384, 252
    cols = [226, 620, 226, 226, 226]
    gap = (1680 - sum(cols)) / 4
    xs, cx = [], 1800
    for w in cols:
        cx -= w
        xs.append(cx)
        cx -= gap
    for i in range(4):
        text(s, xs[i] - gap, y2, gap, h2, "←", size=34, color="ink3", align="c", anchor="m", ltr=True)
    lines_tile(s, xs[0], y2, cols[0], h2, "Mattermost", ["מורשים בלבד", "ערוץ צוות", "DM - הודעה פרטית"])
    box(s, xs[1], y2, cols[1], h2, fill="card", line="line")
    sw = (cols[1] - 36) / 2
    lines_tile(s, xs[1] + 12 + sw + 12, y2 + 12, sw, h2 - 24, "Hermes",
               ["מערכת ההפעלה", "Mattermost ו-sessions", "לולאת מודל ↔ כלים", "אישורים, חסימות ו-cron"], fill="card", line="line", chip="שקף 4")
    lines_tile(s, xs[1] + 12, y2 + 12, sw, h2 - 24, "Rafiki",
               ["מה שאנחנו הגדרנו", "SOUL.md: זהות וכללים", "skills: הידע של הצוות", "noc.py: כלים לקריאה בלבד"],
               fill="appBg", line="accent", lw=3, chip="שקף 6")
    lines_tile(s, xs[2], y2, cols[2], h2, "כלים", ["מקורות: metrics, לוגים ו-Jira", "קריאה בלבד", "כולם רצים קודם"])
    lines_tile(s, xs[3], y2, cols[3], h2, "LLM", ["DeepSeek V4", "נקרא פעם אחת, בסוף", "עם כל התוצאות"])
    lines_tile(s, xs[4], y2, cols[4], h2, "תשובה", ["ממצא וראיות", "שורת מסלול", "המלצה"])

    y3, h3 = 656, 214
    tw = (1680 - 4 * 16) / 5
    tiles = [("גיבוי", ["הקוד ב-git", "ה-DB מגובה באופן קבוע", "קריסה: מקימים מ-git ומשחזרים"], "accent", "שקף 7"),
             ("זיכרון", ["context מסוכם אוטומטית", "skills נטענים לפי צורך", "כל פלט מוגבל בגודל"], "blue", "שקף 8"),
             ("עומסים", ["pod אחד, sessions במקביל", "הקוד מסנן לפני המודל", "כל קריאה נעצרת אחרי 20 שניות"], "ok", "שקף 9"),
             ("אבטחה", ["פקודה מסוכנת נעצרת לאישור", "40 חסימות קבועות", "רק משתמשים מורשים"], "tele", "שקפים 10–11"),
             ("ניטור", ["Langfuse: מה קרה בתשובה", "Grafana: האם הבוט חי"], "ink3", "שקף 12")]
    for i, (h, ls, col, chip) in enumerate(tiles):
        tx = 1800 - (i + 1) * tw - i * 16
        lines_tile(s, tx, y3, tw, h3, h, ls, top=col, chip=chip, tsize=26)

    y4 = 890
    box(s, 968, y4, 832, 84, fill="dark")
    text(s, 990, y4 + 10, 788, 30, "עקרונות · שקף 14", size=20, color="accent", bold=True)
    text(s, 990, y4 + 42, 788, 34, "Read-only · הקוד מחליט, המודל מנסח · git הוא המקור", size=22, color="darkInk", bold=True)
    box(s, 120, y4, 832, 84, fill="accentSoft", line="accent", lw=1)
    text(s, 142, y4 + 10, 788, 30, "מה הלאה · שקף 13", size=20, color="accent", bold=True)
    text(s, 142, y4 + 42, 788, 34, "Sandbox · התראה על פער · בדיקות איכות מ-Langfuse · שיפור באישור", size=22, color="ink2", bold=True)
    footer(s, 2)

    # 3 four hats
    s = prs.slides.add_slide(blank)
    bg(s, "bg")
    header(s, "מה המערכת עושה", "סוכן אחד, ארבעה כובעים")
    text(s, 120, 250, 1680, 70, [[("עונה, סורק, מדווח וחוקר. ", {}), ("בלי לשנות שום דבר ב-Production.", {"color": "accent"})]],
         size=48, color="ink", bold=True)
    hats = [("שירות לקוחות", "עונה בצ׳אט ומאתר את מקור התקלה, עם ראיות ושורת מסלול", "blueSoft"),
            ("ניטור אנומליות", "כל 5 דקות משווה 7 metrics לשבוע שעבר, ומתריע רק על חריגה חדשה", "accentSoft"),
            ("דוחות ותובנות", "סיכום בוקר ב-09:00: מה פתוח, מה נסגר ומה חוזר", "okSoft"),
            ("טיפול בתקלות", "קורא קריאות Jira וחוקר אותן. הכתיבה היחידה: תגובה", "teleSoft")]
    cw = (1680 - 3 * 32) / 4
    for i, (h, d, soft) in enumerate(hats):
        cx = 1800 - (i + 1) * cw - i * 32
        box(s, cx, 380, cw, 430, fill="card", line="line")
        box(s, cx + cw - 38 - 84, 428, 84, 84, fill=soft)
        text(s, cx + 38, 540, cw - 76, 56, h, size=40, color="ink", bold=True)
        text(s, cx + 38, 610, cw - 76, 180, d, size=30)
    footer(s, 3)

    # 3 Hermes = OS, Rafiki = app
    s = prs.slides.add_slide(blank)
    bg(s, "bg")
    header(s, "מי זה Hermes", "Hermes היא מערכת ההפעלה, Rafiki הוא האפליקציה")
    cols = [("Hermes Agent", "קוד פתוח של Nous Research · image נעול v0.22.5", "card", "line",
             ["חיבור ל-Mattermost: ערוצים ו-DM - הודעות פרטיות", "sessions והיסטוריה (state.db)", "Model ↔ Tools loop",
              "טעינת skills ו-cron מובנה", "אישורים, חסימות והסתרת secrets", "plugins (Langfuse) ו-metrics על מצב הבוט"]),
            ("Rafiki: מה שאנחנו הגדרנו", "repo אחד ב-git, הכול נבדק בריוויו", "appBg", "accent",
             ["SOUL.md: זהות, כללים וניתוב", "7 skills: הידע הצוותי, צעד אחר צעד", "noc.py: הכלים לכל מקורות הנתונים",
              "4 cron scripts: הקוד מחליט מה חדש", "config.yaml: מודל, אישורים, ניטור", "deploy: image, k8s ו-start.sh"])]
    for i, (h, tag, fill, line, items) in enumerate(cols):
        cx = 960 + 20 if i == 0 else 120
        box(s, cx, 260, 820, 580, fill=fill, line=line, lw=3 if i else 2)
        text(s, cx + 34, 292, 752, 56, h, size=44, color="ink", bold=True)
        text(s, cx + 34, 356, 752, 36, tag, size=24, color="ink3")
        text(s, cx + 34, 412, 752, 420, items, size=28, spacing=1.55)
    box(s, 120, 868, 1680, 76, fill="bg2")
    text(s, 150, 868, 1620, 76, "לא כתבנו סוכן מאפס. Hermes נותן את התשתית, ואנחנו מגדירים את הידע והכללים.",
         size=32, color="ink", bold=True, anchor="m")
    footer(s, 4)

    # 4 question flow
    s = prs.slides.add_slide(blank)
    bg(s, "bg")
    header(s, "Hermes מבפנים", "מה קורה לשאלה, מההודעה עד התשובה")
    steps = [("הודעה", "משתמש כותב ב-Mattermost, בערוץ או ב-DM - הודעה פרטית"),
             ("שיוך ל-session", "DM - הודעה פרטית: session לכל משתמש. ערוץ: session משותף לצוות"),
             ("בניית הקשר", "SOUL.md, ה-skill המתאים וההיסטוריה של ה-session"),
             ("כלים, ואז LLM", "הכלים הרלוונטיים רצים יחד דרך noc.py, ורק בסוף כל התוצאות עוברות ל-DeepSeek V4"),
             ("תשובה", "ממצא, ראיות, שורת מסלול עם סטטוס לכל hop, והמלצה")]
    widths = [290, 290, 290, 400, 290]
    gap = (1680 - sum(widths)) / 4
    cx = 1800
    for i, ((h, d), w) in enumerate(zip(steps, widths)):
        cx -= w
        model = i == 3
        box(s, cx, 260, w, 380, fill="appBg" if model else "card", line="accent" if model else "line", lw=3 if model else 2)
        c = s.shapes.add_shape(MSO_SHAPE.OVAL, px(cx + w - 26 - 44), px(286), px(44), px(44))
        c.fill.solid(); c.fill.fore_color.rgb = C["accent"]; c.line.fill.background()
        text(s, cx + w - 26 - 44, 286, 44, 44, str(i + 1), size=22, color="card", bold=True, align="c", anchor="m", ltr=True)
        text(s, cx + 22, 340, w - 48, 50, h, size=30, color="ink", bold=True)
        text(s, cx + 22, 394, w - 48, 240, d, size=26, color="ink3")
        if i < 4:
            text(s, cx - gap, 430, gap, 50, "←", size=40, color="ink3", align="c", anchor="m", ltr=True)
        cx -= gap
    # lower area: bands (right) + example answer (left)
    bx, bw = 900, 900
    bands = [("ייעול בעזרת Langfuse:", "התחקור הראה כ-12 hops של LLM ↔ כלי בכל שאלה. עכשיו כל הכלים רצים קודם, וה-LLM נקרא רק בסוף", "accentSoft", "accent"),
             ("בכל קריאה לכלי:", "פקודה מסוכנת נעצרת לאישור · רשימת חסימות קבועה · עצירה של קריאות כושלות שחוזרות · הסתרת secrets בפלט", "okSoft", "ok"),
             ("מאחורי הקלעים:", "כל תור נרשם ב-Langfuse · metrics נשלחים ל-Grafana", "teleSoft", "tele")]
    by = 670
    for h, d, fill, col in bands:
        box(s, bx, by, bw, 92, fill=fill)
        text(s, bx + 24, by + 8, bw - 48, 80, [[(h + " ", {"bold": True}), (d, {})]], size=22, color=col, anchor="m")
        by += 104
    box(s, 120, 670, 752, 300, fill="card", line="ink2")
    text(s, 144, 684, 704, 30, "דוגמה לתשובה הסופית · להמחשה, לא נתונים אמיתיים", size=21, color="accent", bold=True)
    text(s, 144, 724, 704, 240, [
        [("מסלול: ", {"bold": True, "color": "ink"}), ("ND Bezeq: קצב ירד בחוק ❌ ← Keysight K1 פורט 12 ⚠ ← שרתי PA/TBK ✅ ← כתיבה ל-Kafka ✅", {})],
        [("ממצא: ", {"bold": True, "color": "ink"}), ("ירידה בקצב התעבורה בחוק הקדמי מ-10:42. הירידה נראית כבר באתר, לפני Keysight", {})],
        [("מסלול אחורי מזוכה: ", {"bold": True, "color": "ink"}), ("שרתי PA/TBK ו-Kafka תקינים ביחס לתעבורה שנכנסת", {})],
        [("המלצה: ", {"bold": True, "color": "ink"}), ("הבעיה ב-ND Bezeq, לפני Keysight. לפנות לצוות אופאל", {})]], size=22, spacing=1.3)
    footer(s, 5)

    # 5 tree
    s = prs.slides.add_slide(blank)
    bg(s, "bg")
    header(s, "מבנה", "מבנה הפרויקט")
    rows = [("SOUL.md", "הזהות והכללים של Rafiki, ולאיזה skill לפנות", True),
            ("config.yaml", "הגדרות Hermes: מודל, אישורים, sessions, ניטור", True),
            ("distribution.yaml", "אילו משתני סביבה ו-secrets נדרשים (שמות בלבד)", False),
            ("skills/", "skills: הוראות והסברים על כל תחומי האחריות של הצוות", True),
            ("scripts/", "קוד דטרמיניסטי שמבצע פעולות קריאה בלבד", True),
            ("cron/", "בדיקת אנומליה, דוח יומי, קריאת משימות פתוחות מ-Jira ו-git sync", False),
            ("deploy/", "OpenShift", True),
            ("evals/  tests/", "בדיקות איכות תשובות ובדיקות קוד", False)]
    rh = 70
    box(s, 120, 260, 1680, 40 + rh * len(rows), fill="card", line="line")
    for i, (pth, what, hl) in enumerate(rows):
        ry = 280 + i * rh
        if i:
            box(s, 150, ry, 1620, 2, fill="line", radius=False)
        text(s, 1260, ry, 500, rh, pth, size=28, color="accent" if hl else "ink", bold=not pth.startswith(" "),
             anchor="m", ltr=True, align="r")
        text(s, 160, ry, 1080, rh, what, size=26, anchor="m")
    footer(s, 6)

    # 6 backup
    s = prs.slides.add_slide(blank)
    bg(s, "bg")
    header(s, "גיבוי", "כל המערכת מגובה")
    bk = [("הקוד", "SOUL, config, skills ו-scripts נשמרים ב-git. ה-image נבנה מ-git, ובכל startup המערכת עולה בדיוק ממה שנמצא ב-git", "accentSoft"),
          ("ה-DB", "היסטוריית השיחות, מצב ה-cron, האנומליות וה-audit מגובים ל-git באופן קבוע", "blueSoft")]
    for i, (h, d, soft) in enumerate(bk):
        cx = 980 if i == 0 else 120
        box(s, cx, 260, 820, 500, fill="card", line="line")
        box(s, cx + 820 - 52 - 96, 310, 96, 96, fill=soft)
        text(s, cx + 52, 440, 716, 70, h, size=48, color="ink", bold=True)
        text(s, cx + 52, 520, 716, 220, d, size=34, spacing=1.4)
    box(s, 120, 800, 1680, 90, fill="bg2")
    text(s, 150, 800, 1620, 90, "אם המערכת קורסת: מקימים אותה מחדש מ-git, ומשחזרים את ה-DB מהגיבוי.", size=32, color="ink", bold=True, anchor="m")
    footer(s, 7)

    # 7 memory management
    s = prs.slides.add_slide(blank)
    bg(s, "bg")
    header(s, "ניהול זיכרון", "למה ה-context לא מתפוצץ")
    three_cards(s, [
        ("שיחה ארוכה", "ה-context של session גדל עם כל הודעה",
         ["compression אוטומטי: כשה-context מגיע לסף, Hermes מסכם את החלק הישן ושומר את ההודעות האחרונות כמו שהן",
          "אחרי סיכום נפתח session id חדש, וההמשכיות נשמרת",
          "כל תוצאת כלי מוגבלת: עד 50KB ו-2,000 שורות"], "accent"),
        ("skills", "לא נטענים כולם לכל שאלה",
         ["ב-prompt נמצא רק אינדקס: שם ותיאור קצר לכל skill",
          "התוכן המלא נטען רק כשצריך אותו",
          "ה-skills שלנו מנוהלים ב-git, ונבדקים בריוויו"], "blue"),
        ("זיכרון קבוע ונתונים", "כל מה שנשמר מוגבל בגודל",
         ["קבצי הזיכרון של Hermes: עד 2,200 ו-1,375 תווים",
          "noc.py מחזיר תוצאה קומפקטית: עד 50 סדרות, 50 לוגים, 20 קריאות",
          "פלטי cron: נשמרים 50 אחרונים לכל משימה"], "ok")])
    box(s, 120, 850, 1680, 76, fill="bg2")
    text(s, 150, 850, 1620, 76, "לכל שכבה יש גבול: ה-context מסוכם, skills נטענים לפי צורך, ופלטים נחתכים.",
         size=30, color="ink", bold=True, anchor="m")
    footer(s, 8)

    # 8 load
    s = prs.slides.add_slide(blank)
    bg(s, "bg")
    header(s, "עומסים", "הרבה פניות במקביל")
    three_cards(s, [
        ("צ׳אט", "כמה משתמשים שואלים באותו זמן",
         ["pod אחד מריץ כמה sessions במקביל",
          "כל DM - הודעה פרטית רץ בנפרד, בלי ערבוב בין משתמשים",
          "הודעה חדשה באותו session עוצרת את הריצה הקודמת ומתחילה מחדש. זו ברירת המחדל: interrupt"], "accent"),
        ("cron", "סריקה כל 5 דקות, בלי להעמיס על המודל",
         ["הקוד מסנן קודם: כשאין שום דבר חדש, המודל לא מופעל בכלל",
          "בכל ריצה: עד 20 ממצאים חדשים",
          "מניעת כפילויות: מה שכבר דווח לא נשלח שוב"], "blue"),
        ("כלים ומודל", "אף קריאה לא נתקעת",
         ["timeout של 20 שניות לכל קריאה למקור נתונים",
          "קריאות כושלות שחוזרות על עצמן נעצרות",
          "צוואר הבקבוק הוא שרת המודל: בעומס התשובות מתעכבות, אבל לא נופלות"], "ok")])
    box(s, 120, 850, 1680, 76, fill="bg2")
    text(s, 150, 850, 1620, 76, "pod אחד, עם request של 1Gi ו-limit של 2Gi. רוב הזמן הבוט מחכה למודל, לא ל-CPU.",
         size=30, color="ink", bold=True, anchor="m")
    footer(s, 9)

    # 7 security 1/2
    s = prs.slides.add_slide(blank)
    bg(s, "bg")
    header(s, "אבטחה · 1/2", "מה הבוט רשאי לעשות")
    table(s, 120, 260, 1680, [
        ("approvals.mode: manual", "פקודה מסוכנת נעצרת עד שאדם מאשר"),
        ("cron_mode / unattended_mode: deny", "כשאין אדם מול המסך, פקודה מסוכנת נחסמת"),
        ("approvals.deny", "40 patterns שחסומים תמיד: כתיבה ב-kubectl/oc/helm/argocd, ssh, psql, git push, curl שכותב, rm -rf"),
        ("command_allowlist: []", "אין פקודה שאושרה לתמיד"),
        ("tool_loop_guardrails", "קריאות כושלות שחוזרות על עצמן נעצרות"),
        ("NOC_JIRA_ALLOW_COMMENT", "הכתיבה היחידה במערכת: תגובה ב-Jira, מאחורי מתג (ברירת מחדל: כבוי)")])
    footer(s, 10)

    # 8 security 2/2
    s = prs.slides.add_slide(blank)
    bg(s, "bg")
    header(s, "אבטחה · 2/2", "מי מדבר עם הבוט, ומה נשמר")
    table(s, 120, 260, 1680, [
        ("MATTERMOST_ALLOWED_USERS", "רק משתמשים שברשימה יכולים לדבר עם הבוט"),
        ("group_sessions_per_user: false", "DM - הודעה פרטית: נפרדת לכל משתמש · ערוץ: משותף לצוות"),
        ("security.redact_secrets", "מפתחות ו-tokens מוסתרים בפלט"),
        ("protected_instruction_files", "שינוי ב-SOUL.md תמיד דורש אישור"),
        ("HERMES_LANGFUSE_CAPTURE: sanitized", "ב-traces: secrets מוסתרים ושדות מקוצרים"),
        ("Kubernetes Secret", "ה-secrets לא ב-git. ב-git נמצאים רק השמות שלהם")], rh=80)
    box(s, 120, 830, 1680, 76, fill="bg2")
    text(s, 150, 830, 1620, 76, "ההגנה יושבת בהרשאות וב-config, לא ב-prompt.", size=32, color="ink", bold=True, anchor="m")
    footer(s, 11)

    # 9 monitoring
    s = prs.slides.add_slide(blank)
    bg(s, "bg")
    header(s, "ניטור", "שתי שאלות, שני כלים")
    mons = [("Langfuse", "מה קרה בתשובה?", "tele", "teleBg", None,
             ["trace לכל תור", "כמה סבבים למודל", "אילו כלים ו-queries רצו", "tokens וזמן לכל שלב", "שגיאות"],
             "משמש לאבחון תשובה איטית או שגויה, ולמדידה לפני ואחרי כל שינוי"),
            ("Grafana", "האם הבוט חי?", "blue", "blueBg", "Hermes → OTLP → OTel Collector → Prometheus → Grafana",
             ["Hermes (gateway) למעלה", "מחובר ל-Mattermost", "ה-cron רץ בזמן"],
             "3 alerts. בוט שנפל לא שולח traces, ולכן צריך את שניהם")]
    for i, (h, q, col, fill, pipe, items, use) in enumerate(mons):
        cx = 980 if i == 0 else 120
        box(s, cx, 260, 820, 640, fill=fill, line=col, lw=3)
        text(s, cx + 44, 296, 732, 56, h, size=44, color="ink", bold=True, ltr=True)
        text(s, cx + 44, 356, 732, 44, q, size=30, color=col, bold=True)
        ty = 420
        if pipe:
            box(s, cx + 44, ty, 732, 60, fill="card", line=col, lw=1)
            text(s, cx + 60, ty, 700, 60, pipe, size=22, color="ink2", bold=True, ltr=True, align="c", anchor="m")
            ty += 84
        text(s, cx + 44, ty, 732, 320, ["• " + t for t in items], size=30, spacing=1.4)
        box(s, cx + 44, 800, 732, 2, fill="line", radius=False)
        text(s, cx + 44, 812, 732, 80, use, size=25, color="ink3")
    footer(s, 12)

    # 13 what's next
    s = prs.slides.add_slide(blank)
    bg(s, "bg")
    header(s, "מה הלאה", "Hermes משתפר לבד, ואנחנו מחליטים מה נשאר")
    cards = [("Sandbox", "Hermes נוסף, נפרד מהפרודקשן. שם מפתחים skills חדשים, Hermes חופשי לשפר את עצמו, ושם רצים ה-evals. לפרודקשן מגיע רק מה שעבר.", "okSoft"),
             ("התראה על פער", "cron משווה את רפו הגיבוי ל-main. כש-Hermes משנה skill שאין ב-main, נשלחת הודעה לערוץ ייעודי: מה השתנה, ולקדם או לוותר.", "accentSoft"),
             ("בדיקות איכות", "cron יומי שבודק ב-Langfuse שגיאות כלים, ניסיונות חוזרים ואורך שיחה לכל skill. ירידה מול השבוע הקודם שולחת התראה.", "teleSoft"),
             ("שיפור אוטומטי", "Hermes מציע שיפור, ה-evals ב-Sandbox בודקים אותו, וההמלצה מגיעה לערוץ. הקידום ל-main נשאר באישור שלנו.", "blueSoft")]
    cw = (1680 - 3 * 32) / 4
    for i, (h, d, soft) in enumerate(cards):
        cx = 1800 - (i + 1) * cw - i * 32
        box(s, cx, 258, cw, 436, fill="card", line="line")
        box(s, cx + cw - 32 - 72, 292, 72, 72, fill=soft)
        text(s, cx + 32, 384, cw - 64, 50, h, size=34, color="ink", bold=True, ltr=(h == "Sandbox"))
        text(s, cx + 32, 444, cw - 64, 240, d, size=25, spacing=1.35)
    box(s, 120, 724, 1680, 106, fill="card", line="line")
    steps = ["Hermes משפר", "evals ב-Sandbox", "התראה בערוץ", "אישור שלנו", "קומיט ל-main", "deploy ב-Jenkins"]
    gap = 44
    stw = (1680 - 56 - gap * 5) / 6
    for i, st in enumerate(steps):
        sx = 1800 - 28 - (i + 1) * stw - i * gap
        me = st == "אישור שלנו"
        box(s, sx, 748, stw, 58, fill="accentSoft" if me else "bg", line="accent" if me else None, lw=1)
        text(s, sx, 748, stw, 58, st, size=24, color="accent" if me else "ink", bold=True, align="c", anchor="m")
        if i < 5:
            text(s, sx - gap, 748, gap, 58, "←", size=30, color="ink3", align="c", anchor="m", ltr=True)
    box(s, 120, 852, 1680, 80, fill="bg2")
    text(s, 150, 852, 1620, 80, "השיפור אוטומטי, ההחלטה שלנו, ו-rollback הוא חזרה ל-git.", size=32, color="ink", bold=True, anchor="m")
    footer(s, 13)

    # 14 principles
    s = prs.slides.add_slide(blank)
    bg(s, "dark")
    header(s, "בשורה התחתונה", "שלושה עקרונות", dark=True)
    prs_ = [("1", "הקוד מחליט, המודל מנסח", "חישוב, סינון והחלטה מה חדש נעשים בקוד דטרמיניסטי"),
            ("2", "Read-only", "שום שינוי ב-Production. ב-Jira מותר רק להגיב"),
            ("3", "git הוא המקור", "image נעול, הגדרות נעולות, וכל restart חוזר ל-git")]
    pw = (1680 - 2 * 40) / 3
    for i, (n, h, d) in enumerate(prs_):
        cx = 1800 - (i + 1) * pw - i * 40
        cy = 300
        box(s, cx, cy, pw, 520, fill="darkCard", line="darkCard")
        text(s, cx + 52, cy + 56, pw - 104, 80, n, size=64, color="accent", bold=True)
        text(s, cx + 52, cy + 150, pw - 104, 120, h, size=42, color="darkInk", bold=True, ltr=(h == "Read-only"))
        text(s, cx + 52, cy + 280, pw - 104, 200, d, size=30, color="darkSoft")
    footer(s, 14, dark=True)

    out = HERE / "rafiki-architecture-detailed.pptx"
    prs.save(out)
    print(out)


if __name__ == "__main__":
    build()
