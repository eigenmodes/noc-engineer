# 2026-12-05

```
2026-12-05/
├── llm-guides/
│   ├── MIGRATION-v0.22.5-to-v0.23.6.md   קובץ מיגרציה מלא לשדרוג: גיבוי, staging, cutover, הגדרות חדשות (approvers, approvers_only, unauthorized_dm_behavior), rollback
│   └── API-WRITE-SAFETY.md        בדיקה (קריאה בלבד): מה עוצר היום create/delete דרך הבוט מול Bishop, Gambit, NetClass, Jira. 5 בדיקות ודוח בעברית
└── examples/
    └── approvals-bishop.yaml      דוגמת approvals.deny ל-Bishop: חוסם גישה ישירה ופעולות כתיבה, הקריאה רק דרך noc.py לנתיבי read
```

להעביר ל-LLM: "קרא את `guides/2026-12-05/llm-guides/API-WRITE-SAFETY.md`, בצע את הבדיקות והחזר את הדוח בפורמט שבסוף. אל תשנה כלום."

לשדרוג: "קרא את `guides/2026-12-05/llm-guides/MIGRATION-v0.22.5-to-v0.23.6.md`. בצע רק את סעיפים 2–3 (קריאה בלבד) והחזר דוח. אל תתחיל staging בלי אישור שלי."
