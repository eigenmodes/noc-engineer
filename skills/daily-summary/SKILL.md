---
name: daily-summary
description: "09:00 summary of the last 24h of anomaly scans for the team channel."
---

# Daily anomaly summary

Input: the digest from the cron script (runs, findings grouped per check and series, errors).

Write one short Mattermost message:
1. Bottom line: "quiet night" or the number of distinct problems.
2. Top problems (at most 5): check, entity, how many times, first/last seen, worst now-vs-last-week ratio. Merge rows that are clearly the same event.
3. Still active? For the top 1-2 run one `noc-tools` query to say whether it is still happening.
4. Scan health: runs with errors, checks not configured. Say it if the scan itself was blind.
5. Pending Hermes requests: one line, always, from `pending_approvals` — "בקשות ממתינות מ-Hermes: skills N · memory M". If N > 0, add "לאישור: /skills pending". If `skills_changed_not_in_git` is not empty, add one line: "שונו ב-pod ועדיין לא ב-git (יימחקו ב-restart): <names>".

Do not repeat raw JSON. No recommendations unless something is still active.
