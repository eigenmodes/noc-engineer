# 04/12/2026

```
2026-12-04/
├── visuals/deck/                    מצגת Rafiki · NOC Agent · Architecture למנהלים (13 שקפים, עובדת בלי רשת)
│   ├── rafiki-architecture-detailed.pdf    להצגה
│   ├── rafiki-architecture-detailed.pptx   לעריכה (PowerPoint, עברית RTL)
│   ├── png/slide-01..13.png                שקף-שקף, להכנסה למסמכים או למצגת אחרת
│   └── deck.html, build_pptx.py            המקור לעריכה ובנייה מחדש
├── scripts/                         עותקים לעיון. המקור הפעיל נשאר במקומו ב-repo (ה-Dockerfile וה-cron משתמשים בו)
│   ├── check_skills.py              ← deploy/      מאיפה מגיע כל skill שטעון (git / MODIFIED / bundled / agent)
│   ├── check_memory.py              ← deploy/      מצב הזיכרון של Hermes ותוכן רגיש בו
│   ├── skill_approvals_watch.py     ← scripts/     מזהה בקשות שינוי skill חדשות ומכין את העובדות להודעה בערוץ האישורים, כל דקה
│   ├── skill-approvals.json         ← cron/        הגדרת ה-cron של ה-watcher
│   └── promote_approved_skills.py   ← deploy/      ג'וב Jenkins: commit ל-main לכל שינוי skill שאישרת
├── ARCH-PRESENTATION-PREP.md   הכנה להצגת ארכיטקטורה: מה אומרים, שאלות קשות ופערים, לפי נושא
└── llm-guides/
    ├── BACKUP-AND-RECOVERY.md   גיבוי ושחזור: מה ב-git, מה בגיבוי מחוץ ל-git, בדיקת ה-sync הקיים, runbook לקריסה, תרגול שחזור
    ├── SESSIONS-AUTO-PRUNE.md   הפעלת ניקוי אוטומטי של sessions ישנים, כדי ש-state.db לא יגדל בלי סוף
    └── SKILLS-MANAGEMENT.md     מדריך אינטראקטיבי, צעד צעד: מערכת שמגנה על עצמה (שמירת פרויקט ו-DB, ריסטרט נקי, אישור רק שלך, ערוץ אישורים, PR ל-git, דוח בוקר)
```

העיקרון: git מחזיק את כל מה שצריך כדי לבנות את המערכת מחדש. השיחות והמצב נשמרים בגיבוי, או ב-repo פרטי נפרד (אפשרות 3: ענף לכל יום בשבוע ב-force push, כך שהגודל לא גדל), והסודות ב-vault.

סדר:
1. שלב 2, בדיקת ה-sync הקיים. קריאה בלבד, התוצר הוא `backup/SYNC-AUDIT.md`.
2. שלב 3, השלמת מה שחסר ב-git.
3. שלב 4, גיבוי לילי.
4. שלב 6, תרגול שחזור ב-staging.
5. §7, תיקון כפילויות ב-Jira.

להעביר ל-LLM: "קרא את `guides/2026-12-04/llm-guides/BACKUP-AND-RECOVERY.md`, בצע שלב 2 בלבד, הצג את הטבלה, וחכה לאישור."
