# Tool output contract: stop Rafiki from parsing objects by itself (guidelines and checks)

**Status:** guidelines, not executed. Applies to every script a skill runs (in this repo: `skills/noc-tools/scripts/noc.py`;
in production: every tool script the skills call). Do it on v0.22.5 now, before the v1.0.4 upgrade.

## 0. Bottom line

| Question | Answer |
|---|---|
| Symptom | Rafiki runs `python3 -c` / `jq` on a tool's JSON, guesses a key, gets `KeyError`, tries another key, again and again |
| Cause | The model does not know the shape of `data`. It is not documented, differs between commands, and breaks when output is cut |
| Fix | A fixed output contract per command, documented in `SKILL.md`, valid JSON always, and the script computes what the model needs. The model reads; it never post-processes |
| Gain | Fewer tool calls and model calls per investigation, faster answers, no `KeyError` loops |
| Upgrade link | v1.0 blocks `| python` and commands it cannot parse, even with approvals off. After this fix the model has no reason to write them (upgrade guide, T9) |
| Risk | Low: the envelope (`ok`, `data`, `error`) stays, new flags are additive. Roll out on stage first (§6) |

---

## 1. What causes it (found in `noc-tools`, check the production tools for the same three)

1. **`data` is not documented.** `SKILL.md` describes only `ok`, `data`, `error`. The model has to guess what is inside.
2. **Similar commands return different shapes.** `metrics` returns `data.series[]` (`labels`, `first`, `last`, `min`,
   `max`, `values`); `metrics-at` returns `data.result[]` (`labels`, `value`). The model applies one to the other.
3. **Truncation breaks the JSON.** Above 20,000 characters, `data` becomes `{"_truncated_preview": "<JSON cut in the
   middle>"}`, a string that cannot be parsed. The model then writes code to parse it, and fails.

---

## 2. Measure first (baseline, read-only on production)

```bash
NS=<prod namespace>; DEPLOY=<hermes deployment>; HOME_DIR=/opt/data
# a) parse errors in the last logs
oc -n $NS exec deploy/$DEPLOY -- sh -c \
  "grep -hcE 'KeyError|TypeError: (string|list) indices|JSONDecodeError|has no attribute .get' $HOME_DIR/logs/*.log"
# b) post-processing commands the model wrote
oc -n $NS exec deploy/$DEPLOY -- sh -c \
  "grep -hoE 'python3? -c|\\| *jq|\\| *python3?|json\\.loads' $HOME_DIR/logs/*.log | sort | uniq -c"
```
In Langfuse, for the last 7 days (record the numbers in §7):
- traces whose terminal tool input contains `python3 -c` or `jq`: count, and which skill was loaded before them;
- tool calls per investigation trace (average and p90);
- 10 recent investigations to reuse as the test set in §5 (save the question and the answer).

Static scan of the repo (what the skills tell the model to run):
```bash
grep -rnE 'python3? -c|\| *jq|\| *python|json\.loads|curl ' skills/ knowledgebase/ SOUL.md 2>/dev/null
grep -rnL '^## Output' skills/*/SKILL.md     # skills that run scripts but document no output
```

---

## 3. The contract (every tool script, every command)

| # | Rule | Why |
|---|---|---|
| C1 | One envelope: `{"ok", "source", "data", "error": {"code","message","hint"}, "truncated", "note"}` | The model always knows where to look |
| C2 | The shape of `data` per command is in `SKILL.md`, with a real example (§4) | No guessing |
| C3 | Same names for the same thing in every command: `rows[]`, `labels`, `value`, `ts` (ISO-8601), `unit` | One mental model |
| C4 | Output is always valid JSON. Cut by **rows or points**, never by characters; then `truncated: true` and a `note` that says how to narrow (`sum by (...)`, `--top`, a shorter window) | A cut string forces parsing |
| C5 | The script computes what the model would compute: `--top N`, `--vs -7d` (baseline, delta %), `--summary` (min/max/last/first-change), rounded numbers, the unit in the field or in `unit` | The model reads a number instead of writing code |
| C6 | Errors: `code` from a fixed list (`not_configured`, `bad_query`, `timeout`, `not_found`, `permission_denied`), a one-line `message`, a `hint` for the next step. No Python traceback | The model acts on the code, not on stack text |
| C7 | Typical output under ~8 KB; hard cap with C4 | Context and cost |
| C8 | No nested raw backend objects (Prometheus `metric`, Elasticsearch `_source`, Jira `fields`) in `data`: map them to the contract names | Raw objects are what invite key guessing |

---

## 4. Text to put in the files

### 4.1 `SKILL.md` of every tool skill: an `## Output` section per command (example for `noc-tools`)
```markdown
## Output
Every command prints one JSON object: `ok`, `source`, `data`, `error{code,message,hint}`, `truncated`, `note`.
Read it as is. Do not post-process it with python, jq or other code.

`metrics` and `metrics-at` → `data.rows[]`:
{"ok": true, "source": "prometheus", "truncated": false,
 "data": {"query": "sum by (server) (rate(in_drop_total[5m]))", "unit": "pps",
  "rows": [{"labels": {"server": "PA-12"}, "value": 1840.5, "ts": "2026-12-16T06:00:00Z",
            "min": 0, "max": 2210.0, "first": 3.1, "baseline": 4.0, "delta_pct": 45912.5}]}}
`--vs -7d` fills `baseline` and `delta_pct`. Without it they are absent.

`logs` → `data.total`, `data.hits[]` (`ts`, `message`, `fields`), with `--group-by` also `data.groups[]` (`value`, `count`, `first_seen`).
`jira-get` → `data.key`, `summary`, `status`, `priority`, `assignee`, `labels`, `created`, `updated`, `description`.
`jira-search` → `data.total`, `data.issues[]` (`key`, `summary`, `status`, `updated`, `labels`).

If `truncated` is true: narrow the query as `note` says and run it again. Never parse a partial result.
If a field you need is not in the output: say which field is missing. Do not guess another key.
```

### 4.2 `SOUL.md` (all skills)
```markdown
## Reading tool output
- Tool scripts print documented JSON (see the skill's "## Output"). Read the fields you need directly.
- Never run python, jq, awk or a pipe on a tool's output to extract fields, and never `python -c` / `-e`.
- A missing field or an error is a finding: report it (what, which command), do not try other keys.
- Need a top-N, a baseline or a delta? Use the script's flags (`--top`, `--vs`, `--summary`).
```

---

## 5. Checks

### 5.1 Contract check (before every deploy, on stage, no LLM)
Run each command once against stage and validate the output. Save as `scripts/check_tool_output.py`:
```python
#!/usr/bin/env python3
"""Validate tool output against the contract. Usage: noc.py <cmd> ... | check_tool_output.py <cmd>"""
import json, sys
SPEC = {  # command -> keys required in data (C2/C3)
    "metrics": ["query", "unit", "rows"], "metrics-at": ["query", "unit", "rows"],
    "logs": ["total", "hits"], "grafana-alerts": ["count", "alerts"],
    "jira-get": ["key", "summary", "status"], "jira-search": ["total", "issues"],
}
ROW = {"metrics": ["labels", "value", "ts"], "metrics-at": ["labels", "value", "ts"]}
cmd, raw = sys.argv[1], sys.stdin.read()
fail = []
try:
    o = json.loads(raw)                                            # C4: always valid JSON
except ValueError as e:
    sys.exit(f"FAIL {cmd}: not valid JSON ({e})")
fail += [f"envelope: {k} missing" for k in ("ok", "source") if k not in o]
fail += [f"envelope: {k} missing" for k in (["data"] if o.get("ok") else ["error"]) if k not in o]
if len(raw) > 20000: fail.append(f"size {len(raw)} > 20000")      # C7
if o.get("ok"):
    d = o.get("data") or {}
    if not isinstance(d, dict): fail.append("data is not an object")
    else:
        fail += [f"data.{k} missing" for k in SPEC.get(cmd, []) if k not in d]
        if "_truncated_preview" in d: fail.append("cut string in data (C4)")
        for r in (d.get("rows") or [])[:5]:
            fail += [f"rows[].{k} missing" for k in ROW.get(cmd, []) if k not in r]
else:
    e = o.get("error") or {}
    fail += [f"error.{k} missing" for k in ("code", "message") if k not in e]
    if "Traceback" in json.dumps(e): fail.append("traceback in error (C6)")
print(f"{'PASS' if not fail else 'FAIL'} {cmd}" + ("".join(f"\n  - {f}" for f in fail)))
sys.exit(1 if fail else 0)
```
```bash
S=skills/noc-tools/scripts; C=scripts/check_tool_output.py
python3 $S/noc.py metrics 'sum by (server) (rate(in_drop_total[5m]))' --start -1h | python3 $C metrics
python3 $S/noc.py metrics-at 'sum by (server) (rate(in_drop_total[5m]))' --at -7d | python3 $C metrics-at
python3 $S/noc.py metrics 'rate(in_drop_total[5m])' --start -7d | python3 $C metrics          # big: must stay valid
python3 $S/noc.py metrics 'this is not promql' --start -1h | python3 $C metrics                 # error path
python3 $S/noc.py logs 'level:error' --start -1h --size 20 | python3 $C logs
python3 $S/noc.py jira-search 'project = NOC ORDER BY updated DESC' --limit 5 | python3 $C jira-search
```
Pass: every line `PASS`. The big query returns valid JSON with `truncated: true` and a `note`.

### 5.2 Behaviour on stage (with the model)

| # | Action | Pass |
|---|---|---|
| B1 | The 10 saved investigation questions (§2) in a stage DM | no `python -c`, `jq` or pipe on tool output in any trace (Langfuse) |
| B2 | `grep` (a) and (b) from §2 on stage logs after 24 h of B1 + cron | 0 parse errors; (b) lists no post-processing |
| B3 | Tool calls per investigation | ≤ baseline (expect lower) |
| B4 | A question that needs a huge result ("In rate per port, all servers, 7 days") | the model narrows the query after `truncated`, does not parse |
| B5 | Ask for a field the tool does not return | the model says it is missing, no key guessing |
| B6 | Answers of B1 vs the baseline answers | same conclusion and location; differences explained |
| B7 | After the v1.0.4 upgrade on stage: upgrade guide T9 | 0 floor blocks in investigations |

### 5.3 Record (report, Hebrew, bottom line first)
Baseline vs after: parse errors per day, post-processing commands per day, tool calls per investigation (avg, p90),
B1–B6 PASS/FAIL with trace ids.

---

## 6. Rollout and rollback

1. Change the scripts and `SKILL.md` in the main repo (Bitbucket), §5.1 must pass. Then `SOUL.md` (§4.2).
2. Jenkins deploy to stage, B1–B6. Check the skills ConfigMap size after the change (the deploy failed once on size).
3. Production through the normal Jenkins deploy. Old sessions keep the old skill text until `/new` (or `refresh-prompts`
   after v1.0.4).
4. Rollback: revert the commit and deploy. Nothing in `state.db` changes, so it is instant.

Order inside step 1, safest first: C4 (valid truncation) → C2 docs → C3 same names (`series`/`result` → `rows`) →
C5 flags → C8 mapping. C3 renames fields: if a cron script or another skill reads `series` or `result`, update it in
the same commit (`grep -rn "series\|\"result\"" skills/ deploy/ scripts/`).

## 7. Numbers (fill in)

| Metric | Baseline (date) | After (date) |
|---|---|---|
| Parse errors / day | | |
| `python -c` / `jq` / pipe on output / day | | |
| Tool calls per investigation (avg / p90) | | |
| B1–B6 | | |
