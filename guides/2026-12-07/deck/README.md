# Rafiki · NOC Agent Architecture: המצגת העדכנית (10 שקפים)

מחליפה את המצגת מ-2026-12-04 (`guides/2026-12-04/visuals/deck`).

```
deck/
├── rafiki-noc-agent-architecture.pdf    להצגה ברשת הסגורה. טקסט וקטורי, עברית RTL נבדקה
├── rafiki-noc-agent-architecture.pptx   שקף = תמונה מלאה + הערות דובר (לא ניתן לעריכה)
├── rafiki-noc-agent-architecture.html   קובץ אחד, עובד בלי רשת: חצים מעבר בין שקפים (שמאל = הבא), P הדפסה ל-PDF
└── source/
    ├── project/          המקור של המצגת ב-Claude Slides: deck.json, deck.css, slides/*.html
    ├── assets/           הלוגו ומפת הארכיטקטורה (חתוכה מ-rafiki-architecture-he.png)
    └── build/
        ├── gen.py        מייצר את slides/*.html. כל הטקסט כאן
        ├── export.py     מייצר PDF ו-PPTX לתיקייה export/
        └── export_html.py  מייצר את קובץ ה-HTML (תמונות מוטמעות, ניווט, הדפסה)
```

**גופנים:** המצגת מעוצבת ב-Frank Ruhl Libre, Heebo ו-JetBrains Mono. הקבצים כאן נוצרו בלי אינטרנט, עם FreeSerif ו-Liberation Sans. לגרסה עם הגופנים המקוריים, או ל-PPTX שניתן לעריכה, מייצאים מהמצגת ב-Claude.

**RTL:** כלי המצגות מסדר משמאל לימין ומתעלם מ-`direction`. לכן ב-gen.py שורות נכתבות בסדר הפוך, טקסט עברי עטוף בתווי RLE/PDF, וכל הטקסט מיושר לימין ב-CSS.

**עדכון:** עורכים את gen.py, מריצים `python3 build/gen.py` ואז `python3 build/export.py` ו-`python3 build/export_html.py` (צריך playwright ו-python-pptx).

**HTML:** בלי רשת הדפדפן משתמש בגופנים שקיימים במחשב (Arial, David, Times New Roman), כולם תומכים בעברית. עם רשת נטענים הגופנים המקוריים.
