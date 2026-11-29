# 29/11/2026

```
2026-11-29/
├── llm-guides/          מדריכים ל-LLM (באנגלית)
│   ├── UX-FIXES.md               חוויית משתמש: ריסטרט ו-/discard, הודעות ברורות, רספונסיביות
│   ├── KIMI-3K-FALLBACK.md       מודל גיבוי kimi-3k: קונפיג, בדיקות, rollout
│   └── metric-catalog.draft.yaml קטלוג 7 המטריקות (כיוון בלבד, להשלים אחרי סימולציה)
└── visuals/             חומרים להצגה
    ├── decks/                    שתי מצגות: ארכיטקטורה (13 שקפים) וסקירה למנהלים (6)
    └── infographic/              אינפוגרפיקת ארכיטקטורה
```

## להעביר ל-LLM
| קובץ | מה לבקש |
|---|---|
| [`llm-guides/UX-FIXES.md`](llm-guides/UX-FIXES.md) | "בצע A, אחר כך B-SIM ודווח לפני שינוי, אחר כך C1" |
| [`llm-guides/KIMI-3K-FALLBACK.md`](llm-guides/KIMI-3K-FALLBACK.md) | "בצע את הבדיקות בסביבת בדיקה ודווח" |
| [`llm-guides/metric-catalog.draft.yaml`](llm-guides/metric-catalog.draft.yaml) | משמש את B5 ב-UX-FIXES |

## להצגה
| מה | קישור |
|---|---|
| מצגת ארכיטקטורה | https://claude.ai/artifact/MQ2F87PB8yiYVUapRzakKr |
| מצגת מנהלים | https://claude.ai/artifact/4D6sFENi2CDpRvXowvT1TX |
| אינפוגרפיקה | https://claude.ai/artifact/NGug8i3nkz2bZN9TVEwgPR#artboard-Infographic |

קוד המקור בתוך `visuals/`. PNG / PDF: מהמצגת או מהקנבס, Share › Export.

## קשור, מחוץ לתיקייה
- `deploy/hermes-image.env`: גרסת ה-image, `docker.io/nousresearch/hermes-agent:v0.23.5`
- מאתמול (28/11): `guides/SESSION-ISOLATION-AND-LOAD.md`, `guides/UPGRADE-TO-LATEST.md`, `guides/PRODUCTION-READINESS.md`,
  `deploy/settings-lock.yaml` + `deploy/upgrade_settings.py`
