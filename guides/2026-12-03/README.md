# 03/12/2026

```
2026-12-03/
└── llm-guides/
    ├── AGENT-PROTECTION.md   הגנה מלקוחות ומ-Hermes עצמו: 10 בקרות (P1–P10), בדיקה לפני/אחרי לכל אחת, 8 מקרי eval אבטחה
    ├── PERFORMANCE-TEST.md   תוכנית בדיקות ביצועים: 10 בדיקות (PT-1..PT-10), מדדים, יעדים להחלטת הבעלים, תבנית דוח
    └── CODE-REVIEW.md        קוד ריוויו לכל רכיב במערכת: קונפיג, דיפלוי, SOUL, skills, כלים, cron, ניטור, evals
```

עודכן היום גם: `guides/UPGRADE-TO-LATEST.md`, שדרוג 22.5 → 23.6 (מתוכנן, לא בוצע). כולל מה משתנה, גיבוי, staging על עותק של state.db, בדיקות, פרודקשיין ו-rollback.
`deploy/hermes-image.env` מצביע עכשיו על v0.23.6 כיעד.

סדר מומלץ:
1. AGENT-PROTECTION, החל מ-P1 (חסימת פקודות slash ללא-צוות), כי זה הפער הכי גדול.
2. PERFORMANCE-TEST, PT-1..PT-3, כדי לקבל baseline לפני סעיף 1 ב-MASTER-PLAN.
3. CODE-REVIEW: ריוויו בלבד, בלי שינויי קוד. התוצר הוא קובץ ממצאים.

להעביר ל-LLM: "קרא את `guides/2026-12-03/llm-guides/<file>`, בצע סעיף אחד, הצג לפני/אחרי, וחכה לאישור."
