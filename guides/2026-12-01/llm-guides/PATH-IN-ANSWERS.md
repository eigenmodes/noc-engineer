# Every answer is tied to the traffic path (for the implementing LLM)

**Owner (01/12):** answers must show WHERE ON THE PATH the problem is. Today they do not.

## 1. The path (direction only: confirm with the owner and the code before you use it)
The draft order of hops, with the catalog metric that watches each hop:

| # | Hop | Location fields | Metric(s) |
|---|---|---|---|
| 0 | Upstream of Keysight (front servers / שרתים קדמיים) | as far as visible | none of ours; inferred when Keysight lines show no or low traffic and our hops are normal |
| 1 | Provider line → Keysight | provider · Keysight device · line/port | Keysight (lines / active ports) |
| 2 | Server ingress | server · interface/NIC · port · queue | In rate, In drop |
| 3 | Processing | server · core | Core utilisation |
| 4 | Rule | rule (id + name) | Rule rate |
| 5 | Coupling (דבק) | server (no rule) | Devek |
| 6 | Write to Kafka | server · topic | Kafka write rate |

Step 0: show this table to the owner with what the code really has (from the simulation in UX-FIXES B-SIM).
Get the confirmed order and fields, and store it in the code, next to the metric catalog (`noc.yaml path:`).
Never hard-code it in a prompt.

## 2. Answer format: the path comes first
Every investigation answer (chat, Jira comment, critical anomaly) starts with the path line, then the details:
```
מסלול: ספקית X → Keysight K1 קו 12 ✅ → שרת A eth2 פורט 3 ❌ → חוק 47 ⚪ → דבק ⚪ → Kafka topic Y ⚪
הבעיה: אובדן נתונים בכניסה לשרת A, eth2 פורט 3, מ-10:35 (42% במקום <1%)
ראיה: <קישור>
```
Status per hop:
- ✅ checked and normal;
- ❌ the abnormal hop;
- ⚠ degraded;
- ⚪ not checked or not relevant (say why if it matters);
- ❓ no data.
Downstream hops of a broken hop are usually affected; mark them "⚪ מושפע" (affected), so they are not counted as separate problems.
The status words must be readable without the icons (see SOUL: no meaning by symbol alone). Write "תקין" / "תקלה" next to
icons where the client strips them.

### 2b. A problem before Keysight (e.g. front servers): point to team Opal
If the evidence points upstream of Keysight, the bot says so plainly. For example: Keysight lines are down or low on
traffic, while everything from Keysight onward is normal (or empty only because nothing arrives). The problem is then
outside our path. The bot recommends consulting **team Opal (אופאל)**:
```
מסלול: לפני Keysight ❓ → Keysight K1 קו 12 ⚠ (אין תעבורה נכנסת) → שרת A ⚪ מושפע → … 
הבעיה: התעבורה לא מגיעה ל-Keysight. התקלה כנראה לפני Keysight (שרתים קדמיים)
המלצה: להתייעץ עם צוות אופאל, ולצרף את הגרף של קו 12 מ-10:35
```
- It says "כנראה" (probably): this is an inference, because we have no metrics before Keysight. It gives the evidence:
  the Keysight line drop and the onset time.
- In Jira, the recommendation names team Opal. Routing to the team stays a human action (comment-only).
- Keep "upstream → Opal" in the hop→team map in code (`noc.yaml routing`), not in the prompt. Confirm the team name and
  its contact channel with the owner.

## 3. How to build it (the code decides, the model phrases)
- `noc.py investigate` returns **one status per hop**, in path order: hop, location, status, value vs baseline, evidence
  link. The model only phrases it.
- The anomaly scanner tags each event with its hop. The daily summary groups events by hop.
- A Jira comment includes the path line too. The context record (`INV-…`) stores the per-hop statuses, so a follow-up
  starts from them.
- If the location of a hop is unknown, show the hop as ❓ with "מיקום לא ידוע עדיין" and the next check. Never skip it silently.

## 4. Evals
- Add `expect_path: {broken_hop: <#>, location: [...]}` to the cases. Score: the path line exists, the right hop is marked
  broken, and the location matches.
- Add a check to the runner: an answer to an investigation question with no `מסלול:` line fails.

## 5. Done when
- The owner approved the path order and fields.
- 10 real questions: each answer starts with a correct path line.
- The evals path score is reported per skill.
