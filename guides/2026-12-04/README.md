# 04/12/2026

```
2026-12-04/
├── visuals/rafiki-architecture/      מפת הארכיטקטורה של Rafiki, PNG 4K + PDF: rafiki-architecture-he (עברית, שקף 3) ו-rafiki-architecture (אנגלית, שקף 4). המקור ב-deck.html
├── visuals/deck/                    מצגת Rafiki · NOC Agent · Architecture למנהלים (17 שקפים, עובדת בלי רשת)
│   ├── rafiki-architecture-detailed.pdf    להצגה
│   ├── rafiki-architecture-detailed.pptx   לעריכה (PowerPoint, עברית RTL). שקפים 2–5 (למה Hermes, מפה בעברית, מפה באנגלית, סקירה) נכנסים כתמונה
│   ├── png/slide-01..17.png                שקף-שקף, להכנסה למסמכים או למצגת אחרת
│   └── deck.html, build_pptx.py            המקור לעריכה ובנייה מחדש
├── scripts/                         עותקים לעיון. המקור הפעיל נשאר במקומו ב-repo (ה-Dockerfile וה-cron משתמשים בו)
│   ├── check_skills.py              ← deploy/      מאיפה מגיע כל skill שטעון (git / MODIFIED / bundled / agent)
│   └── check_memory.py              ← deploy/      מצב הזיכרון של Hermes ותוכן רגיש בו
├── ARCH-PRESENTATION-PREP.md   הכנה להצגת ארכיטקטורה: מה אומרים, שאלות קשות ופערים, לפי נושא
└── llm-guides/
    ├── SESSIONS-AUTO-PRUNE.md   הפעלת ניקוי אוטומטי של sessions ישנים, כדי ש-state.db לא יגדל בלי סוף
    └── SKILLS-STATE-CHECK.md    4 בדיקות, שורה תחתונה: deploy דורס skills? מה ה-sync מגבה? פער בין sync ל-deploy? מה Hermes שינה שאין ב-main?
```

העיקרון: main הוא האמת. Hermes משנה skills בחופשיות, ה-sync שומר הכול ברפו הגיבוי, ופעם בשבוע מקדמים ל-main את מה שטוב.

להעביר ל-LLM: "קרא את `guides/2026-12-04/llm-guides/SKILLS-STATE-CHECK.md`, בצע את 4 הבדיקות, והחזר את הדוח בפורמט שבסוף."
