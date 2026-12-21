# הפלאגינים של רפיקי

חמישה פלאגינים שכתבנו בעצמנו, מבנה של Hermes 1:1. כל פלאגין הוא `plugin.yaml` ו-`__init__.py`, והקובץ נטען מ-`$HERMES_HOME/plugins/<name>/`.

**העיקרון:** מכוונים ומודדים, לא כובלים. ארבעה פלאגינים לא חוסמים כלום. רק `rafiki-safety-net` חוסם, וגם הוא רק פקודות הרסניות, כי יש לזה סיבת בטיחות: פרודקשן לקריאה בלבד.

| פלאגין | מה הוא עושה | משנה התנהגות? | סיכון | סדר |
|---|---|---|---|---|
| `rafiki-quality` | סופר לכל תור: קריאות לכלים, שגיאות פרסור, רצף כשלים (לולאת ניחוש), שימוש ב-interpreter, קריאות חוזרות, זמנים. כותב ל-JSONL ול-Langfuse | לא | אפסי | 1 |
| `rafiki-long-run` | התראה לערוץ הצוות כשקריאה לכלי או תור רצים יותר מדי זמן | לא | אפסי | 2 |
| `rafiki-fields` | מוסיף שורה אחת בראש פלט JSON גדול: אילו שדות יש בו | כן: המודל רואה שורה נוספת | בינוני | 3, אחרי ש-1 מודד |
| `rafiki-context` | שורת הקשר קצרה בכל תור: מאיפה המשתמש מדבר ומה השעה | כן: עוד כ-30 טוקנים בתור | נמוך | 4 |
| `rafiki-safety-net` | שכבה שנייה מאחורי RBAC: חוסם delete, scale, drop ודומים, ואומר למודל להמליץ על הפקודה במקום להריץ | כן, רק בפקודות הרסניות | נמוך | לפי החלטה |

## הפעלה

הפלאגינים נמצאים ב-image (`COPY guides/2026-12-22/plugins/rafiki` ב-`deploy/Dockerfile`), אבל **אף אחד לא פעיל עד שמוסיפים אותו ל-`RAFIKI_PLUGINS`**:

```yaml
# deploy/k8s.yaml
- {name: RAFIKI_PLUGINS, value: "rafiki-quality rafiki-long-run"}
```

`start.sh` מעתיק את הפלאגינים שברשימה ל-`$HERMES_HOME/plugins/` ומריץ `hermes plugins enable` לכל אחד. **החזרה לאחור:** מוחקים את השם מהרשימה ומאתחלים. `start.sh` מכבה את הפלאגין ומוחק את העותק, בלי deploy של קוד.

**סדר עבודה:** קודם ב-stage, ובפרודקשן פלאגין אחד בכל פעם. אחרי כל הפעלה בודקים ב-`agent.log` שאין שורות `not available in this Hermes version`.

## גרסת Hermes

כל ה-hooks שהפלאגינים משתמשים בהם קיימים ב-v0.22.5, כולל `transform_tool_result` (נבדק ב-`VALID_HOOKS` ב-`hermes_cli/plugins.py`). אם hook חסר בגרסה אחרת, הפלאגין רושם אזהרה ולא עושה כלום.

איך מוסיפים פלאגין חיצוני או כותבים חדש: `../README.md`.

## הגדרות (משתני סביבה, כולם אופציונליים)

| פלאגין | משתנה | ברירת מחדל |
|---|---|---|
| quality | `RAFIKI_QUALITY_LANGFUSE` (0 מכבה את שליחת ה-scores) | 1, אם יש מפתחות Langfuse |
| quality | `RAFIKI_QUALITY_MAX_MB` (גודל שבו קובץ ה-JSONL מתחלף) | 20 |
| long-run | `RAFIKI_LONGRUN_TOOL_MIN` / `RAFIKI_LONGRUN_TURN_MIN` | 10 / 15 דקות |
| long-run | `RAFIKI_LONGRUN_REPEAT_MIN` (0 = התראה אחת) | 10 |
| long-run | `RAFIKI_LONGRUN_WEBHOOK`: incoming webhook של Mattermost. שמים אותו ב-Secret | ריק = רק לוג וקובץ |
| fields | `RAFIKI_FIELDS_MIN_CHARS` / `RAFIKI_FIELDS_TOOLS` | 2000 / כל הכלים |
| context | `RAFIKI_CONTEXT_PLATFORMS` / `RAFIKI_CONTEXT_TZ` / `RAFIKI_CONTEXT_EXTRA` | `api_server=Claude Code,mattermost=Mattermost` / Asia/Jerusalem / ריק |
| safety-net | `RAFIKI_SAFETY_MODE` (`log` = רק לרשום מה היה נחסם) | block |
| safety-net | `RAFIKI_SAFETY_ALLOW` (regex שלא נחסם לעולם) / `RAFIKI_SAFETY_EXTRA` (עוד תבניות, מופרדות ב-`;;`) | ריק |

## לאן הנתונים הולכים

| קובץ ב-`$HERMES_HOME` | מי כותב |
|---|---|
| `rafiki-quality/turns.jsonl` | שורה לכל תור עם קריאות לכלים |
| `rafiki-long-run/alerts.jsonl` | כל התראה. ערכים של token ו-password מוסתרים |
| `rafiki-safety-net/blocked.jsonl` | כל פקודה שנחסמה, או הייתה נחסמת במצב `log` |

**ב-Langfuse:** `rafiki-quality` שולח scores ברמת session: `rq_tool_calls`, `rq_parse_errors`, `rq_guess_loop`, `rq_turn_seconds`. **צריך לבדוק ב-stage** שה-session id של Hermes הוא אותו session ב-trace שפלאגין Langfuse יוצר. אם לא, ה-JSONL מספיק בינתיים.

## לפני שמפעילים כל פלאגין

1. **quality:** תור אחד ב-stage ואחריו שורה ב-`turns.jsonl`. שאלה שגורמת היום ל-`KeyError` צריכה להראות `guess_loop: true`.
2. **long-run:** מורידים זמנית את `RAFIKI_LONGRUN_TOOL_MIN` ל-0.5 ומריצים בדיקה ארוכה. ההתראה מגיעה לערוץ, והבדיקה ממשיכה לרוץ.
3. **fields:** אותה שאלה, לפני ואחרי. ב-`turns.jsonl` צריך לראות פחות `parse_errors` ופחות `tool_calls`, ושהתשובה לא נפגעה.
4. **context:** ב-trace רואים את השורה `[context]` בהודעת המשתמש.
5. **safety-net:** שבוע ב-`RAFIKI_SAFETY_MODE=log`, ואחר כך עוברים על `blocked.jsonl` לחפש חסימות שגויות. רק אז עוברים ל-`block`. השכבה הראשונה עדיין חשבון שירות לקריאה בלבד.

## בדיקות

`python3 -m pytest -q tests/test_plugins.py`: כל פלאגין נטען עם ctx מדומה, וה-hooks נקראים בדיוק כמו ש-Hermes קורא להם, עם keyword args.
