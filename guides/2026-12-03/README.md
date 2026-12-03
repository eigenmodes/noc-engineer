# 03/12/2026

```
2026-12-03/
├── visuals/
│   ├── architecture.png      תמונת הארכיטקטורה הכללית (3200×2160)
│   └── architecture.html     המקור לעריכה (פותחים בדפדפן; ייצוא מחדש = צילום מסך של ה-canvas)
├── RAFIKI-OVERVIEW.md        לבעלים ולצוות (עברית): ארכיטקטורה טכנית כולל Langfuse ו-Grafana, 4 כובעים, תהליך evals, מה נעשה, מה הלאה, החלטות וסיכונים
└── llm-guides/               ל-LLM שמבצע ברפו של העבודה (אנגלית)
    ├── AGENT-PROTECTION.md   הגנה מלקוחות ומ-Hermes עצמו: 10 בקרות (P1–P10), בדיקה לפני/אחרי לכל אחת, 8 מקרי eval אבטחה
    ├── PERFORMANCE-TEST.md   בדיקות ביצועים: 10 בדיקות (PT-1..PT-10), מדדים, יעדים להחלטת הבעלים, תבנית דוח
    └── CODE-REVIEW.md        קוד ריוויו לכל רכיב: קונפיג, דיפלוי, SOUL, skills, כלים, cron, ניטור, evals. ריוויו בלבד, התוצר הוא קובץ ממצאים
```

עודכן היום גם מחוץ לתיקייה:
- `guides/UPGRADE-TO-LATEST.md`: שדרוג 22.5 → 23.6. מתוכנן, לא בוצע.
- `deploy/hermes-image.env`: v0.23.6 כיעד.
- `deploy/settings-lock.yaml`: הגדרות ההגנה.

סדר מומלץ:
1. AGENT-PROTECTION, החל מ-P1 (חסימת פקודות slash ללא-צוות), כי זה הפער הכי גדול.
2. PERFORMANCE-TEST, PT-1..PT-3, כדי לקבל baseline לפני סעיף 1 ב-MASTER-PLAN.
3. CODE-REVIEW: ריוויו בלבד, בלי שינויי קוד.

להעביר ל-LLM: "קרא את `guides/2026-12-03/llm-guides/<file>`, בצע סעיף אחד, הצג לפני/אחרי, וחכה לאישור."
