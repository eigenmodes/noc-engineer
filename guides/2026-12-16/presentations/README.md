# Rafiki: מצגות (16/12)

כל המצגות המעודכנות (עם Claude Code), בשלושה פורמטים, בתיקייה אחת. אלה עותקים. המקורות נשארו במקומם: `../../2026-12-09/` ו-`../../2026-12-12/`.

| תיקייה | מצגת | שקפים | PDF | PPTX | HTML (offline) |
|---|---|---|---|---|---|
| `customer/` | לקוחות | 12 | `rafiki-customers.pdf` | `rafiki-customers.pptx` | `rafiki-customers.html` |
| `exec/` | הנהלה | 12 | `rafiki-exec.pdf` | `rafiki-exec.pptx` | `rafiki-exec.html` |
| `customer-premium/` | לקוחות, עיצוב כהה | 13 | `rafiki-customers-premium.pdf` | `rafiki-customers-premium.pptx` | `rafiki-customers-premium.html` |
| `exec-premium/` | הנהלה, עיצוב כהה | 13 | `rafiki-exec-premium.pdf` | `rafiki-exec-premium.pptx` | `rafiki-exec-premium.html` |

## מדריכים בתיקייה

| קובץ | מה זה |
|---|---|
| `claude-code-access.md` | גישה לרפיקי מ-Claude Code (`claude --model rafiki`), כולל שמירת דוחות HTML כקובץ במחשב של המהנדס |
| `hermes-upgrade-v1.0.4.md` | מדריך שדרוג הרמס מ-v0.22.5 ל-v1.0.4 וההתאמות לרפיקי |
| `config-v1.0.4.yaml` | ה-config לגרסת היעד |
| `tool-output-contract.md` | הנחיות ובדיקות: למה רפיקי מפרסר אובייקטים בעצמו ומנחש מפתחות, חוזה פלט לכלים, נוסח ל-SKILL.md ול-SOUL.md, סקריפט בדיקה ובדיקות ב-stage |

## מה כדאי לדעת על כל פורמט

- **PDF ו-HTML של `customer/` ו-`exec/`**: אותם קבצים כמו ב-12-09. ה-HTML הוא המצגת עצמה, עם טקסט אמיתי. חיצים למעבר, P להדפסה.
- **PPTX**: שקף אחד לכל עמוד, כתמונה במסך מלא. נוח להצגה ולשליחה, אבל אי אפשר לערוך בו את הטקסט.
- **Premium (PDF, PPTX, HTML)**: צולמו מהגרסה החיה, שקף אחרי שקף, ב-1920x1080. ה-PPTX כולל את הערות הדובר. ה-HTML נפתח בלי אינטרנט: חיצים או לחיצה למעבר, F למסך מלא, P להדפסה.
- **גופנים ב-Premium**: בסביבה שבה צולמו השקפים אין את Frank Ruhl Libre ו-Heebo, ולכן הכותרות והטקסט מוצגים בגופן חלופי. לגרסה עם הגופנים המקוריים, ולקובץ PPTX עם טקסט שאפשר לערוך, יש לייצא מהדף של המצגת:
  - לקוחות: https://claude.ai/artifact/MtbdapirCTKQnGKPAetj9N
  - הנהלה: https://claude.ai/artifact/HZWMJCmZLfDFeqEjbTApN7

## Canva

העיצובים ב-Canva עודכנו עם Claude Code, אבל הקבצים מהם לא כאן: לא ניתן היה להוריד אותם מהסביבה הזו. לייצוא: פותחים את העיצוב ובוחרים Share › Download.
- לקוחות: https://www.canva.com/d/aqPrBrOt5quAD5C (שקף 4 עודכן ב-16/12 למפה החדשה, עם Claude Code ו-Langfuse Health)
- הנהלה: https://www.canva.com/d/Baf9NImOQxDhWJm

## גרסאות ישנות (`older/`)

מצגות ארכיטקטורה מלפני מצגות הלקוחות וההנהלה. הן לא עודכנו עם Claude Code.

| תיקייה | מקור | פורמטים |
|---|---|---|
| `older/2026-12-07-architecture/` | `../../2026-12-07/deck/` | PDF, PPTX, HTML |
| `older/2026-12-04-architecture-detailed/` | `../../2026-12-04/visuals/deck/` | PDF, PPTX, HTML |

יש עוד שתי טיוטות מ-29/11 (`../../2026-11-29/visuals/decks/architecture` ו-`executive`). הן קיימות רק כקובצי מקור, בלי PDF או PPTX, ולכן לא הועתקו. מסמך היכולות ב-`assets/capability-doc` הוא מסמך ולא מצגת.

## בנייה מחדש

`tools/make_outputs.py` בונה את ה-PDF, ה-PPTX וה-HTML מתמונות השקפים (1920x1080). המצגות של 12-09 נבנות עם `../../2026-12-09/customer-deck/source/build.py`.
