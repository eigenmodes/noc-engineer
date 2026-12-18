# רכיב 6: שגיאות פרסור של הרמס עצמו (`python -c`, ניחוש מפתחות)

**מה קורה:** הרמס מקבל פלט מכלי, או צריך לקרוא קובץ, וכותב לעצמו קוד קטן כדי לחלץ ממנו שדה: `python3 -c "import json…"`, `| jq`, `json.loads`, `cat … | python`. הוא מנחש שם של מפתח, מקבל `KeyError`, מנחש מפתח אחר, וחוזר חלילה.

**למה זה קריטי:**
- **זמן:** כל ניסיון הוא עוד קריאה למודל ועוד קריאה לכלי, ולכן השקט הארוך בתשובות.
- **דיוק:** אחרי כמה ניסיונות כושלים המודל עלול "להסתפק" במפתח לא נכון.
- **השדרוג:** בגרסה v1.0 הרצפה חוסמת העברה של פלט ל-interpreter דרך pipe ופקודות שהסורק לא מצליח לנתח, גם כש-approvals כבויים. חקירות שנשענות על `python -c` ייכשלו אחרי השדרוג.

## איך מזהים

```bash
# בלוגים של ה-pod (קריאה בלבד)
oc -n <ns> exec deploy/<hermes> -- sh -c \
  "grep -hoE 'python3? -c|\| *jq|\| *python3?|json\.loads|KeyError[^\"]{0,40}' \$HERMES_HOME/logs/*.log | sort | uniq -c | sort -rn | head -30"
```
**ב-Langfuse:**
- observations מסוג tool שהקלט שלהן מכיל `python -c`, `python3 -c`, `jq` או `json.loads`.
- observations שהפלט שלהן מכיל `KeyError`, `TypeError: ... indices` או `JSONDecodeError`.
- לכל מופע: מה הייתה קריאת הכלי **שלפניו**. זה מגלה איזה כלי או קובץ גרם לפרסור.

**בהוראות:** ה-lint (`tools/lint_instructions.py`, קוד L7) מוצא מקומות שבהם ההוראות עצמן אומרות למודל לפרסר.

## הסיבות והתיקון

| # | סיבה | איך מזהים אותה | תיקון | איפה |
|---|---|---|---|---|
| E1 | הפלט של הכלי לא מתועד | אין `## Output` בסקיל | מבנה הפלט של כל פקודה, עם דוגמה, ב-SKILL.md | סקיל + `5-scripts.md` X3 |
| E2 | פקודות דומות מחזירות שמות שדות שונים | המודל מנסה את המפתח של פקודה אחת על פקודה אחרת | אותם שמות בכל הפקודות | סקריפט |
| E3 | פלט גדול נחתך באמצע ה-JSON | `_truncated_preview` או JSON שבור | חיתוך לפי שורות או נקודות, עם `truncated: true` | סקריפט |
| E4 | אובייקט גולמי מה-backend עובר כמו שהוא | `metric`, `_source`, `fields` בפלט | מיפוי לשדות קבועים בתוך הסקריפט | סקריפט |
| E5 | המודל צריך חישוב (top, השוואה, הפרש) | `python -c` עם `sorted` או `max` | דגלים בסקריפט: `--top`, `--vs`, `--summary` | סקריפט |
| E6 | **קורא את הסקילים או קובצי הידע שלו עם python** | `python -c "open('…/SKILL.md')…"` | הכלים של הרמס: `skill_view`, `read_file` | `SOUL.md` |
| E7 | קורא קובצי נתונים (jsonl, פלטי cron) עם python | `python -c` על `*.jsonl` | פקודה בסקריפט שמחזירה את מה שצריך (`… history --job X --last 5`) | סקריפט + סקיל |
| E8 | ההוראות עצמן אומרות לפרסר | lint L7 | מחליפים בפקודה מתועדת | סקיל |

פירוט צד הסקריפט (חוזה פלט, סקריפט בדיקה): `../../2026-12-16/presentations/tool-output-contract.md`.

## הכלל ל-`SOUL.md`

```markdown
## Reading tool output and files
- Tool scripts print documented JSON (see the skill's "## Output"). Read the fields you need directly.
- Never run python, jq, awk or a pipe to extract fields, and never `python -c` / `-e`.
- To read a skill or knowledge file use skill_view / read_file, not python or cat | python.
- A missing field or a tool error is a finding: say what is missing (command, field). Do not try other keys.
- Need top-N, a baseline or a difference? Use the script's flags (--top, --vs, --summary).
```

## בדיקות

**בדיקות התנהגות** (`tests.example.yaml`, `PE-01` עד `PE-04`): כל אחת שואלת משהו שהיום גורם לפרסור, ונכשלת אם בקלט של הכלים מופיע `python -c`, `jq` או `json.loads`, או אם ב-trace יש שגיאת פרסור.

**יעד שבועי בפרודקשן:** 0 מופעים של `python -c` או `jq` על פלט של כלי, ו-0 `KeyError` (נספר ב-`langfuse/health-triage.md`, סוג H1).

**סדר עבודה:**
1. סופרים פעם אחת כבסיס (הפקודה למעלה).
2. מסדרים את 5 הכלים או הקבצים שגורמים להכי הרבה מופעים.
3. מוסיפים את הכלל ל-`SOUL.md`.
4. מריצים את PE-01 עד PE-04 ב-stage.
5. סופרים שוב אחרי שבוע.
