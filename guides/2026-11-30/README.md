# 30/11/2026

```
2026-11-30/
├── ARCHITECTURE-LITE.md      מבנה + טכנולוגיות בעמוד אחד
├── ARCHITECTURE.md           מסמך ארכיטקטורה (עותק; המקור בשורש הריפו)
├── MASTER-PLAN.md            ★ הקובץ היחיד לביצוע: 6 הסעיפים שלך, לפני/אחרי ואישור שלך בכל סעיף
└── llm-guides/              פירוט לסעיפים 1, 4–6
    ├── JIRA-INTEGRATION.md   Jira: poller פעיל ישר, תגובות בלבד (נאכף בקוד), המשכיות הקשר לפי INV ומספר סשן, סוגי בדיקות
    └── FEWER-LLM-ROUNDS.md   פחות הופים למודל: מדידה ב-Langfuse, כלי investigate מרוכז, קריאות מקבילות, פלט קומפקטי
```

## להעביר ל-LLM
| קובץ | מה לבקש |
|---|---|
| [`MASTER-PLAN.md`](MASTER-PLAN.md) | "קרא ובצע סעיף 1 בלבד (מדידה ב-Langfuse קודם), דווח וחכה לאישור" |
| [`llm-guides/FEWER-LLM-ROUNDS.md`](llm-guides/FEWER-LLM-ROUNDS.md) | "בצע §1 (מדידה) ודווח לפני שינוי; אחר כך §2 לפי מה שנמדד" |
| [`llm-guides/JIRA-INTEGRATION.md`](llm-guides/JIRA-INTEGRATION.md) | "קרא, בצע §0 (בדיקת ה-skill הקיים) ודבר איתי לפני שינויים; אחרי אישור: §1→§3, בדיקות §4, דיווח §5" |

תלוי ב: `guides/review/JIRA-POLLER.md` (תוצאות החקירה), ושאלה לאדמין של Jira: הרשאות למשתמש הבוט (תגובה בלבד) ותמיכה ב-issue properties.
