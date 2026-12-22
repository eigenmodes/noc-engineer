# תיקיית 22/12: איך מפעילים כל תיקייה

**שפה:** כל הקבצים בתיקייה באנגלית, חוץ מהקובץ הזה. הדוחות שחוזרים אליך תמיד בעברית.

**לפני הכול, בריפו של העבודה:** הבדיקות ו-graphify רצים על הריפו של העבודה, כי שם נמצאים ה-SOUL, הסקילים והנולג'בייס האמיתיים. מעתיקים לשם פעם אחת:
- `guides/2026-12-22/`
- `guides/2026-12-21/a2a/` (בדיקה 1)
- `guides/2026-12-18/quality/` (מסלול ומונחים)
- `guides/HERMES-STRUCTURE.md` ו-`guides/HERMES-REFERENCE-v0.22.5.md` (בדיקה 8)
- `.claude/skills/` (לאותו מקום שם)

בדיקה שחסר לה קובץ מסומנת "נחסם", ולא מנחשת.

| תיקייה | מי משתמש | איך מפעילים | מה חוזר |
|---|---|---|---|
| `checks/` | Claude Code עם גישה לסביבה | אומרים לו את המשפט בסעיף 1 | קובץ ממצאים לכל בדיקה ודוח סופי |
| `plugins/` | הדיפלוי | שם הפלאגין ב-`RAFIKI_PLUGINS` ודיפלוי | הפלאגין פעיל בפוד |
| `presentations/` | אתה, דרך Claude Code | אומרים מה לשנות בשקף | HTML מעודכן |
| `skills/` | Claude Code | לא מפעילים, נטען לבד | |
| `graphify/` | Claude Code, פעם אחת | מדביקים הנחיה אחת | `system-map.draft.md` לאישור |
| `mini-config.yaml` | אתה | ממזגים ל-`config.yaml` | מה רואים ב-Mattermost בזמן שרפיקי עובד |

---

## 1. `checks/`: 9 הבדיקות

**איפה:** Claude Code בריפו של העבודה. הוא צריך גישה ל-`oc` (קריאה בלבד) ול-Langfuse:

```bash
export LANGFUSE_URL=... LANGFUSE_PUBLIC_KEY=... LANGFUSE_SECRET_KEY=...
```

**מה אומרים לו:**

> Run the checks in guides/2026-12-22/checks/README.md. Checks: 1-9 (or: 4 and 8). Report in Hebrew.

**מה חוזר:**
- **קובץ לכל בדיקה:** `guides/2026-12-22/checks/out/<תאריך>/check-<N>-*.md`.
- **דוח סופי:** `final-report.md` באותה תיקייה, עם השאלות אליך.
- **שינויים:** כלום לא משתנה עד שאתה מאשר, וגם אז פריט אחד בכל פעם.

**טרייסים בלבד, בלי Claude Code:**

```bash
python3 guides/2026-12-22/checks/lf_traces.py export
python3 guides/2026-12-22/checks/lf_traces.py report guides/2026-12-22/checks/out/<תאריך>/traces.jsonl
```

## 2. `plugins/`: פלאגינים

- **`rafiki/`:** ששת הפלאגינים שלנו, כולל `rafiki-ack` (👀 כשרפיקי לוקח הודעה, ✅ או ❌ בסוף). הם כבר באימג', ואף אחד לא פעיל עד שמפעילים אותו:
  ```yaml
  # deploy/k8s.yaml
  - {name: RAFIKI_PLUGINS, value: "rafiki-quality"}
  ```
  אחרי זה דיפלוי. **כיבוי:** מוחקים את השם ועושים ריסטארט. הסבר מלא על כל פלאגין: `plugins/rafiki/README.md`.
- **`external/`:** פלאגינים מהריפו הפנימי. שלב ה-CI מעתיק אותם לכאן לפני ה-build, והפקודה המלאה נמצאת ב-`plugins/README.md`. אחרי זה מוסיפים את השם ל-`RAFIKI_PLUGINS`.
- **פלאגין חדש:** `plugins/README.md`, חלק 2.

## 3. `presentations/`: עדכון המצגות

**דרך Claude Code**, ב**ריפו הזה** (המצגות יושבות כאן):

> במצגת המנהלים, שקף 3: 140 שאלות ביום

הסקיל `update-rafiki-decks` נטען לבד. הוא משנה את `source/slides.py`, בונה מחדש ובודק.

**לבד:**

```bash
cd guides/2026-12-19/presentations-v2/source
python3 build.py exec --html-only        # או customer, או בלי שם לשתיהן
```

**מספרים אמיתיים וצילומי מסך:** רק בעותק שבריפו של העבודה, כי הריפו הזה ציבורי.

## 4. `skills/`: סקילים ל-Claude Code

לא מפעילים. Claude Code טוען אותם לבד מ-`.claude/skills/` כשפותחים את הריפו, והעותק כאן נועד לבדיקות.

- **`hermes-agent-skill-authoring`:** הפורמט הרשמי של הרמס לסקיל. בדיקה 9 משווה אליו, ו-Claude Code משתמש בו כשכותבים או משנים סקיל של רפיקי.
- **`update-rafiki-decks`:** עדכון המצגות (סעיף 3).

**בריפו של העבודה:** מעתיקים את שתי התיקיות ל-`.claude/skills/` שם.

## 5. `graphify/`: מפת מערכת, פעם אחת

1. ב-Claude Code, בריפו של העבודה, מדביקים את כל התוכן של `graphify/MAP-ONCE-PROMPT.md`.
2. הוא ישאל איזה מודל מותר לקרוא את הנולג'בייס. בלי תשובה הוא ממפה רק קוד.
3. חוזר `system-map.draft.md`. עוברים עליו ומאשרים כל קשר שמסומן "inferred, to approve".
4. הקובץ המאושר נכנס ל-`skills/noc-environment/references/system-map.md`, ואז בודקים ב-stage לפני ואחרי. הפקודות ב-`graphify/README.md`.
