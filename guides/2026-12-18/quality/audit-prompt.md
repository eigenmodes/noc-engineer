You are auditing the AI agent "Rafiki" (Hermes Agent) that answers NOC questions. Find what will make it check
the wrong thing, run too long, guess instead of asking, or give an imprecise answer. Give the exact fix for each.
Do not praise. Do not rewrite style.

Read from the current repo: knowledgebase/ (if present), SOUL.md, skills/*/SKILL.md and skills/*/references/,
skills/*/scripts/ and scripts/, cron/*.json, and guides/2026-12-18/quality/path.yaml (the path, owner teams and the
term → check map; lines marked FILL are unknown, say so instead of guessing). Read guides/2026-12-18/quality/1-*.md to
5-*.md: they hold the checklists K1–K8, S1–S8, I1–I7, P1–P7, X1–X9. Also read /tmp/lint.txt if it exists.

Audit five components, in this order, each against its checklist:
1. knowledgebase   2. skills   3. instructions (SOUL.md)   4. path map and tool choice   5. scripts

Look hard for these, they already happened in production:
- a check with no limit (example: the hermeticity skill ran 50 minutes on a topic with no message limit);
- a user term mapped to the wrong check (example: "צימוד בשרת" answered with overall coupling or with rule rate);
- a request missing WHAT / WHERE / WHEN where the agent runs checks instead of asking one question;
- an answer format without a recommendation or without "what was not checked".
For every term in path.yaml `terms`, trace which skill and which script would run for it, and say whether that is
the `check`, one of the `not`, or nothing.

Write the report in Hebrew, in this format, nothing before it:

## שורה תחתונה
3 שורות: הבעיה הכי מסוכנת, כמה ממצאים בכל רמה, איזה רכיב הכי חלש.

## ציון לכל רכיב
| רכיב | מצב (תקין / חלקי / נכשל) | ממצאים קריטיים |

## ממצאים
| # | רכיב | בדיקה (K1/S4/...) | קובץ:שורה | מה לא בסדר | מה זה גורם (דוגמה) | תיקון (טקסט או קוד מדויק להדבקה) | רמה |

רמה: קריטי = רפיקי יבדוק דבר לא נכון, ירוץ בלי גבול או ימציא; בינוני = עלול לטעות; נמוך = ניסוח.
Every finding quotes the file and gives paste-ready fix text or code. If something must be confirmed with the NOC
team (a metric name, an owner), write it as a question for the team, not as a fact.

## שאלות לצוות
List of the FILL values and anything else only the team can answer.

## בדיקות התנהגות להוסיף
For each critical finding, one test case in the format of guides/2026-12-18/quality/tests.example.yaml.
