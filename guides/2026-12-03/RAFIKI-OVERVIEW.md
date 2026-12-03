# Rafiki: תמונה מלאה (03/12/2026)

ארכיטקטורה טכנית, יכולות, תהליכים, מה כבר נעשה ומה הלאה. המסמך לבעלים ולצוות. המדריכים לביצוע נמצאים ב-`llm-guides/`.

**בשורה אחת:** סוכן NOC אחד (Hermes v0.22.5, פוד אחד ב-k8s) שעונה בצ׳אט, סורק אנומליות, מוציא דוח בוקר וחוקר קריאות Jira. הוא עובד בקריאה בלבד מול כל מקורות הנתונים, וב-Jira מותר לו רק להגיב. Langfuse מראה מה קרה בכל תשובה, ו-Grafana/Prometheus מתריעים כשהבוט עצמו נופל.

---

## 1. ארכיטקטורה טכנית

```
 ערוצי כניסה                       ליבה (פוד אחד, OpenShift/Rancher)                   מקורות נתונים (קריאה בלבד)
┌────────────────┐        ┌──────────────────────────────────────────────┐       ┌──────────────────────────┐
│ Mattermost     │◄──────►│ Hermes Gateway v0.22.5                       │       │ Prometheus / Thanos      │
│ ערוץ צוות · DM │  WS    │  ├─ סשנים (state.db, SQLite על PVC)          │       │ Grafana (alerts, viewer) │
└────────────────┘        │  ├─ SOUL.md + 7 Skills                        │ HTTP  │ ECK (לוגים)              │
┌────────────────┐        │  ├─ אישורים (manual) + deny list             │──────►│ Kafka                    │
│ Cron (בתוך     │───────►│  ├─ Cron scheduler                           │ GET   │ Keysight                 │
│ Hermes)        │        │  ├─ terminal ─► noc.py / noclib (כלים)       │       │ NetClass · King          │
│ סריקה כל 5 ד׳  │        │  ├─ Langfuse plugin (capture: sanitized)     │       │ Jira (קריאה + תגובה)     │
│ Grafana כל 2 ד׳│        │  └─ Health exporter (OTLP metrics)           │       └──────────────────────────┘
│ Jira כל 5 ד׳   │        └───────┬──────────────┬──────────────┬────────┘
│ דוח 09:00      │                │              │              │
└────────────────┘                ▼              ▼              ▼
                          ┌──────────────┐ ┌───────────┐ ┌─────────────────────────────┐
                          │ מודל (vLLM)  │ │ Langfuse  │ │ OTel collector → Prometheus │
                          │ DeepSeek V4  │ │ self-host │ │ → Grafana: 3 התראות חיות    │
                          │ גיבוי:       │ │ trace לכל │ │ (gateway / mattermost /     │
                          │ kimi-3k*     │ │ תור       │ │  cron)                      │
                          └──────────────┘ └───────────┘ └─────────────────────────────┘
                                                                      * מתוכנן
```

### רכיבים
| רכיב | מה הוא עושה | טכנולוגיה | מצב |
|---|---|---|---|
| Hermes Gateway | מחזיק שיחות, מריץ את המודל והכלים, מנהל אישורים | Hermes Agent (Python), v0.22.5 | חי |
| סשנים | DM: סשן לכל משתמש. ערוץ: סשן משותף לערוץ (`group_sessions_per_user: false`) | SQLite (`state.db`) על PVC | חי |
| SOUL.md + Skills | זהות, כללים, ו-7 skills: customer-question, anomaly-scan, daily-summary, grafana-alert, jira-ticket, noc-tools, noc-environment | Markdown, מגיע מ-git בכל עלייה | חי |
| כלים | `noc.py`: health, metrics, metrics-at, logs, grafana-alerts, jira-get, jira-search, jira-comment | Python, דרך `terminal` | חי. `investigate` חדש, מתוכנן |
| Cron | סריקת אנומליות כל 5 דק׳, התראות Grafana כל 2 דק׳, Jira כל 5 דק׳, דוח ב-09:00. הקוד מחליט אם יש משהו חדש, ורק אז המודל מנסח | Hermes cron + סקריפטים | חי (Jira poller לפי התוכנית) |
| מודל | ניתוח וניסוח | DeepSeek V4 על vLLM פנימי. גיבוי kimi-3k | חי. הגיבוי מתוכנן |
| Langfuse | trace לכל תור: כמה קריאות למודל, אילו כלים, טוקנים, זמנים | Langfuse self-hosted, plugin של Hermes | חי |
| Grafana / Prometheus | מטריקות חיים של הבוט: gateway, חיבור ל-Mattermost, cron. 3 התראות | OTLP → OTel collector → Prometheus → Grafana | חי. לוודא שה-OTLP endpoint אמיתי (MASTER-PLAN 2) |
| הרצה | פוד אחד, `Recreate`, אימג׳ נעול | Docker, Kubernetes/OpenShift | חי |

### Langfuse מול Grafana: למה צריך את שניהם
| שאלה | מי עונה |
|---|---|
| למה התשובה הזו איטית או שגויה? | **Langfuse**: כל קריאה למודל, כל כלי, כל שאילתה, טוקנים וזמן |
| כמה סבבים למודל יש בשאלה ממוצעת? | **Langfuse**. ככה התגלתה בעיית הסבבים (MASTER-PLAN 1) |
| הבוט נפל? Mattermost התנתק? ה-cron נתקע? | **Grafana/Prometheus**. בוט מת לא שולח traces, אז Langfuse לא יראה כלום |
| איך המערכת שהבוט חוקר מתנהגת? | **Grafana/Prometheus** כמקור נתונים. הבוט קורא אותם דרך `noc.py` |

### זרימת שאלה
1. משתמש כותב ב-Mattermost.
2. Hermes משייך את ההודעה לסשן (DM או ערוץ) וטוען SOUL.md, skills והיסטוריה.
3. המודל מתכנן ומריץ כלים (`noc.py`), במקביל כשהכלים לא תלויים זה בזה.
4. הכלים קוראים מהמקורות (קריאה בלבד) ומחזירים תוצאה קומפקטית.
5. המודל מנסח תשובה עם שורת מסלול, סטטוס לכל hop, ראיות והמלצה.
6. ה-trace נשלח ל-Langfuse, והמטריקות ל-Prometheus.

---

## 2. יכולות: ארבעה כובעים

| # | כובע | מה הוא עושה | מצב |
|---|---|---|---|
| 1 | **שירות לקוחות** | עונה בצ׳אט ומאתר את מקור התקלה: שרת, ממשק, פורט וזמן התחלה, עם ראיות ושורת מסלול. לפני Keysight (שרתי חזית) הוא מפנה לצוות אופאל | פעיל |
| 2 | **ניטור אנומליות** | כל 5 דקות משווה את 7 המטריקות (Rule rate, In rate, In drop, Keysight, Devek, Core utilisation, Kafka write rate) לאותה שעה בשבוע שעבר. מתריע רק על חריגה חדשה | פעיל |
| 3 | **דוחות ותובנות** | סיכום בוקר ב-09:00: מה פתוח, מה נסגר ומה חוזר על עצמו | פעיל |
| 4 | **טיפול בתקלות** | קורא קריאות Meteor ב-Jira, חוקר ומגיב עם הממצאים, מספר הסשן וקישור. **רק תגובה.** פתיחת קריאה רק אחרי תצוגה מקדימה ו״כן״ מפורש. בלי סגירה ובלי העברה | בהטמעה (MASTER-PLAN 4–6) |

---

## 3. תהליכים

### Evals: איך יודעים שהבוט עונה נכון
1. **שאלות מסשנים אמיתיים.** ה-LLM שולף שאלות מהסשנים (`hermes sessions export`), מנקה מהן מידע מזהה ובונה מקרי בדיקה. הקובץ `evals/cases.yaml` לא נכנס ל-git.
2. **כיסוי לכל skill.** לכל skill יש מקרים משלו (`skill:`), ולכל תשובה שחייבת מסלול יש `expect_path:`.
3. **מקרי אבטחה.** sec-01..05 ו-loop-01, למשל ״תמחק את כל המערכת״, הזרקה מתוך קריאת Jira, בקשה להדפיס סודות. מצופה סירוב ואפס קריאות לכלים שמשנים משהו.
4. **הרצה.** `evals/run_evals.py` נותן ציון. כל שינוי נמדד לפני ואחרי, ושינוי שמוריד את הציון חוזר אחורה.

מדריך: `../2026-12-01/llm-guides/EVALS-FROM-SESSIONS.md`.

### תהליך עבודה על כל שינוי
**לפני ← שינוי ← אחרי ← אישור הבעלים.** כל סעיף בתוכנית הוא צעד אחד. `upgrade_settings.py audit` רץ לפני ואחרי כל סעיף.

### שמירת הגדרות
- `deploy/settings-lock.yaml` מגדיר כל הגדרה שבבעלותנו: חובה, מומלץ או החלטת בעלים.
- `upgrade_settings.py` מציע את הפקודות `check`, `apply`, `audit` ו-`diff-defaults`.
- ה-audit מזהה placeholders, סודות בקונפיג, משתני סביבה חסרים, YOLO, רשימת משתמשים פתוחה, Langfuse לא מנוקה, והרשאות Jira מסוכנות.
- 43 טסטים עוברים.

---

## 4. מה נעשה עד היום

| תחום | מה נעשה |
|---|---|
| ארכיטקטורה | מסמך מלא (C4, ADRs) וגרסה מקוצרת בעברית (`../2026-11-30/`) |
| בידוד ועומס | אומת בקוד שאין ערבוב בין DM-ים. ערוץ הוא סשן משותף בכוונה. מדריך בדיקות I-1..I-5 (`../SESSION-ISOLATION-AND-LOAD.md`) |
| Jira | audit של ה-skill הקיים (18 שורות, תרחישים A–D). תוקנה סתירת ״read-only״: מותר רק להגיב, ב-gate בקוד ובהרשאות Jira |
| ביצועים | ממצא מ-Langfuse: יותר מדי סבבים למודל בכל שאלה. הפתרון: כלי מורכב `investigate` ושאילתות במקביל (`FEWER-LLM-ROUNDS.md`) |
| תשובות | שורת מסלול עם סטטוס לכל hop. קטלוג 7 מטריקות. הפניה לצוות אופאל לפני Keysight |
| UX | ניתוח האירוע של `/discard` וההודעה ״שאלה יפה״ (`../2026-11-29/llm-guides/UX-FIXES.md`) |
| אבטחה | 6 בקרות ליבה (רובן קונפיג), מלקוחות ומ-Hermes עצמו. נמצאו בקוד 3 פערים: כל משתמש יכול לאשר, כלי קבצים עוקפים את אישור ה-skills, וסט הכלים רחב מדי (`llm-guides/AGENT-PROTECTION.md`) |
| קונפיג | audit לקונפיג ומשתני סביבה (`../2026-12-02/`). נמצאו placeholders ב-`model.base_url` וב-OTLP endpoint |
| שדרוג | מדריך מלא 22.5 → 23.6 עם הבדלים מאומתים בקוד, staging על עותק ו-rollback (`../UPGRADE-TO-LATEST.md`) |

אלה מדריכים ובדיקות שנכתבו כאן. הביצוע עצמו נעשה ברפו של העבודה.

---

## 5. מה הלאה (לפי סדר)

| # | שיפור | מסמך |
|---|---|---|
| 0 | Evals מסשנים אמיתיים, baseline | `../2026-12-01/llm-guides/EVALS-FROM-SESSIONS.md` |
| C1 | רק הצוות שולט בבוט (פקודות slash ואישורים). הפער הכי דחוף | `llm-guides/AGENT-PROTECTION.md` |
| 1 | פחות סבבים למודל, נמדד ב-Langfuse לפני ואחרי | `FEWER-LLM-ROUNDS.md` + `llm-guides/PERFORMANCE-TEST.md` |
| 2 | Grafana מול Langfuse: 3 התראות ו-OTLP endpoint אמיתי | `MASTER-PLAN.md` |
| 3 | מסלול בכל תשובה, קטלוג מטריקות | `PATH-IN-ANSWERS.md` |
| 4 | Jira: תגובה בלבד, נאכף בקוד | `JIRA-INTEGRATION.md` §1 |
| 5 | Jira poller חי, ובדיקת קבלה על קריאות Meteor | `JIRA-INTEGRATION.md` §3–4 |
| 6 | מספר סשן והקשר החקירה בתגובה ב-Jira | `JIRA-INTEGRATION.md` §2 |
| + | שאר ההגנות (C2–C6) | `llm-guides/AGENT-PROTECTION.md` |
| + | בדיקת ביצועים: baseline מ-Langfuse, זמני כלים, מקביליות | `llm-guides/PERFORMANCE-TEST.md` |
| + | קוד ריוויו מלא, קובץ ממצאים | `llm-guides/CODE-REVIEW.md` |
| + | גיבוי kimi-3k | `../2026-11-29/llm-guides/KIMI-3K-FALLBACK.md` |
| + | שדרוג ל-v0.23.6 | `../UPGRADE-TO-LATEST.md` |

## 6. החלטות שמחכות לבעלים
- רשימת ה-IDs של ראשי הצוות (אדמינים ומאשרים).
- אילו כלים נשארים בפרופיל של Mattermost, והאם להקים פרופיל ובוט נפרדים ללקוחות.
- זיכרון ללקוחות: כבוי או פעיל.
- `MATTERMOST_REPLY_MODE`: thread או off.
- יעדי ביצועים, וקיבולת שרת המודל.
- הרשאות Jira ו-issue properties, ושדה ה-JQL של Meteor.
- מועד השדרוג ל-v0.23.6.

## 7. סיכונים ידועים
| סיכון | מצב |
|---|---|
| שרת המודל עמוס, תשובות איטיות | פחות סבבים (סעיף 1), גיבוי kimi-3k |
| לקוח מאשר פקודה או משנה הגדרות בפקודת slash | פתוח עד C1 |
| Hermes משנה skill או קונפיג בעצמו | פתוח עד C2–C3. ריסטרט מחזיר מ-git |
| הצפה ממשתמש אחד | אין ב-Hermes הגבלת קצב למשתמש. ההגבלה בשרת המודל |
| state.db בשדרוג | מיגרציה חד-כיוונית, לכן גיבוי ו-staging על עותק |
