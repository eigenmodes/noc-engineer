# רכיב 5: הסקריפטים (`skills/*/scripts/`, `scripts/`)

**מה זה:** הקוד שבאמת שולף את הנתונים.

**למה זה קריטי:** הסקריפט קובע כמה זמן בדיקה רצה, מה המודל מקבל, ואם הוא יצטרך לנחש מפתחות.

| # | בודקים | נכשל כש... | דוגמה |
|---|---|---|---|
| X1 | **גבולות בקוד, לא רק בהוראות:** `--timeout`, `--max-messages`/`--limit`, `--window`, כל אחד עם ברירת מחדל ותקרה קשיחה | אפשר להריץ את הסקריפט בלי גבול | צרכן טופיק שרץ 50 דקות |
| X2 | כשהסקריפט מגיע לגבול, הוא מחזיר תוצאה חלקית עם `truncated: true`, כמה נדגם, ואיך לצמצם | נתקע, או מחזיר תוצאה חלקית בלי להגיד | |
| X3 | פלט קבוע ומתועד (חוזה הפלט) | המודל מנחש מפתחות | `KeyError` בלולאה |
| X4 | שגיאות עם קוד, הודעה והמלצה, בלי traceback | traceback של Python בפלט | |
| X5 | העבודה הכבדה רצה בשרת: אגרגציה ב-PromQL וב-ES, דגימה, ולא סריקה מלאה | הסקריפט מושך הכל ומסנן ב-Python | |
| X6 | קריאה בלבד: אין קריאות כתיבה, והסודות מגיעים מה-env | | |
| X7 | הפלט כולל את משך הריצה ואת מספר הרשומות | אין דרך לדעת למה הבדיקה איטית | |
| X8 | יש טסט עם פלט לדוגמה, גם למקרה הגבול וגם לשגיאה | אין טסטים | |
| X9 | כל דגל שמוזכר בסקיל קיים בסקריפט (ה-lint בודק את זה) | הסקיל אומר `--since` והסקריפט לא מכיר אותו | |

**תיקון טיפוסי ל-X1 ו-X2** (צרכן טופיק):
```python
ap.add_argument("--window", default="15m")
ap.add_argument("--max-messages", type=int, default=5000)
ap.add_argument("--timeout", type=int, default=300)
args.max_messages = min(args.max_messages, 50000)   # hard cap, whatever the model asks
args.timeout = min(args.timeout, 600)
deadline = time.monotonic() + args.timeout
for n, msg in enumerate(consumer, 1):
    ...
    if n >= args.max_messages or time.monotonic() > deadline:
        truncated = True
        break
print(json.dumps({"ok": True, "data": {...}, "sampled": n, "seconds": round(time.monotonic() - t0, 1),
                  "truncated": truncated, "note": "partial: narrow --window or raise --max-messages" if truncated else None}))
```

**בדיקות:** את X1, X2, X4 ו-X8 בודקים בלי מודל, עם `pytest` על כל סקריפט. בדיקות התנהגות: `SC-01`, `SC-02`.
