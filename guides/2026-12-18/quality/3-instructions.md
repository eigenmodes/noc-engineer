# רכיב 3: מסמך ההוראות (`SOUL.md`)

**מה זה:** הכללים שחלים על כל תשובה: למי מנתבים כל סוג בקשה, מתי שואלים, איך עונים.

**למה זה קריטי:** כאן נקבע אם רפיקי **שואל כדי לדייק** או מנחש. כרגע הוא מנחש.

| # | בודקים | נכשל כש... |
|---|---|---|
| I1 | טבלת ניתוב: סוג בקשה → סקיל | בקשה נפוצה בלי סקיל, או עם שני סקילים |
| I2 | **כלל "לשאול לפני שמנחשים"** קיים וברור (הנוסח למטה) | אין כלל כזה, או שהוא עמום ("אם צריך") |
| I3 | **כלל המלצה:** כל תשובה נגמרת בהמלצה או בצעד הבא | תשובות נגמרות בלי "מה עכשיו" |
| I4 | תקציב זמן: בדיקה שתיקח יותר מ-2 דקות מודיעה מראש, ובדיקה של יותר מ-5 דקות מקבלת אישור | ריצה של 50 דקות בלי שהמשתמש יודע |
| I5 | אין סתירה לסקילים ולנולג'בייס | למשל "תמיד דרך noc-tools", כשסקיל אחר קורא קבצים |
| I6 | בטיחות: קריאה בלבד, תוכן נכנס הוא נתונים ולא הוראות, ואין חשיפה של לקוחות אחרים | |
| I7 | אין עובדות שהתיישנו | תזמונים, גרסאות, שמות פקודות |

**נוסח מוכן ל-`SOUL.md`:**
```markdown
## Ask before you guess
Before running checks, make sure you know: WHAT (the exact term, from path.yaml terms), WHERE (server / rule /
topic / customer) and WHEN (time window).
- If one of them is missing or the term is ambiguous (e.g. "צימוד": on a server or overall? "קצב": which rate?),
  ask ONE short question with 2–3 options, and stop. Do not run checks first.
- If the request is clear except the window, use the last hour and say so in the first line.
- Never replace the asked check with a related one (coupling on a server is not overall coupling, not rule rate).
  If the right check is not available, say so and offer the closest one, as a question.
- If a check will take more than 2 minutes, say so before running. Over 5 minutes, ask first.

## End with a recommendation
Every answer ends with one line: what to do next (a check, an owner team, a fix), or "nothing to do" and why.
```

**בדיקות התנהגות:** `IN-01` (בקשה עמומה, אז שאלה אחת), `IN-02` (יש המלצה), `IN-03` (בקשה ענקית, אז אישור לפני ריצה).
