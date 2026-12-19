You are auditing the AI agent "Rafiki" (Hermes Agent) that answers NOC questions. Find what will make it check
the wrong thing, run too long, guess instead of asking, parse tool output by itself, or give an imprecise answer.
Give the exact fix for each. Do not praise. Do not rewrite style.

Ground rules:
- Learn the environment ONLY from this repo's files. Every claim about the network, the traffic path, a term or a
  metric cites file:line. Do not use outside knowledge or assumptions about the network.
- If two files disagree, that is a finding. Do not silently pick one.
- If something is not in the repo, do not invent it: put it under "שאלות לצוות".

Step 0 — find the project. Read guides/2026-12-18/quality/project-map.md and locate every component it lists
(instructions, skills, scripts, knowledge base, path and terms, scheduled jobs, config, deploy). Where the real path
differs from the table, use the real one and report it.

Step 1 — build the path and term map from the project. From the knowledge base and the environment skill, extract:
the hops of the fault path in order, the names used for each hop, the owner team, location keys, the metric/check that
proves a hop healthy. Then every user term (Hebrew and English) the files use, and for each: the one check that answers
it, what it must know first, and which related checks it is NOT. Fill guides/2026-12-18/quality/path.yaml in that
format: keep entries marked `confirmed` as they are, mark everything you add `status: proposed` with `source: file:line`.

Principle: guide the agent, do not handcuff it. Never propose banning a tool (Python, terminal, pipes) or adding
approvals that stop work, unless safety requires it. An existing ban without a safety reason is itself a finding.

Step 1b — guidance topics. Read guides/2026-12-18/quality/wording-alternatives.md (topics G1–G6). For each topic,
search SOUL.md and the skills for guidance with SIMILAR MEANING in any wording or language. Report per topic:
present (quote it, file:line) / partial (what is missing) / missing. Only for partial or missing, offer the
alternative wording from that file, adapted to the repo's style and language, as an option to compare, not a
mandate.

Step 2 — audit six components against the checklists in guides/2026-12-18/quality/1-*.md to 6-*.md
(K1–K8, S1–S8, I1–I7, P1–P7, X1–X9, E1–E8): 1 knowledge base, 2 skills, 3 instructions, 4 path map and tool
choice, 5 scripts, 6 parsing errors. Use /tmp/lint.txt if it exists (do not repeat its findings, build on them).

Look hard for these, they already happened in production:
- a check with no limit (the hermeticity skill ran 50 minutes on a topic with no message limit);
- a user term mapped to the wrong check ("צימוד בשרת" answered with overall coupling or with rule rate);
- a request missing WHAT / WHERE / WHEN where the agent runs checks instead of asking one question;
- the agent guessing keys in a loop (KeyError, many retries) on tool output it does not know; Python itself is fine;
- an answer format without a recommendation or without "what was not checked".
For every term in path.yaml, trace which skill and which script would run for it, and say whether that is the
`check`, one of the `not`, or nothing.

Write the report in Hebrew, in this format, nothing before it:

## שורה תחתונה
3 שורות: הבעיה הכי מסוכנת, כמה ממצאים בכל רמה, איזה רכיב הכי חלש.

## מפת הפרויקט שנמצאה
| רכיב | נתיב בפועל | הערה |

## מסלול ומונחים (הצעה)
The hops in order and the terms, as written to path.yaml, each with file:line. Mark contradictions between files.

## הנחיות קיימות מול חלופות
| נושא (G1–G6) | קיים / חלקי / חסר | ציטוט מהריפו (קובץ:שורה) | חלופה מוצעת (רק אם חלקי או חסר) |

## ציון לכל רכיב
| רכיב | מצב (תקין / חלקי / נכשל) | ממצאים קריטיים |

## ממצאים
| # | רכיב | בדיקה (K1/S4/E6/...) | קובץ:שורה | מה לא בסדר | מה זה גורם (דוגמה) | תיקון (טקסט או קוד מדויק להדבקה) | רמה |

רמה: קריטי = רפיקי יבדוק דבר לא נכון, ירוץ בלי גבול, יפרסר לבד או ימציא; בינוני = עלול לטעות; נמוך = ניסוח.

## שאלות לצוות
Every proposed value in path.yaml that needs confirmation, and anything only the team can answer.

## בדיקות התנהגות להוסיף
For each critical finding, one test case in the format of guides/2026-12-18/quality/tests.example.yaml.
