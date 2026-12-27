# noc-tools: tell the model "empty" and "partial" apart from "healthy"

For Claude Code in the work repo. The owner approved this change.

## Why

`noc.py` already returns `ok: false` when a source fails. Two cases still look like a plain success, and the model
can read them as "no problem":

- **Empty.** The query works and matches nothing, for example a wrong label such as `host` instead of `instance`.
  Today the model can answer "no drops, all fine".
- **Partial.** Thanos returns `"warnings"` when a store or replica does not answer. Elasticsearch returns
  `timed_out` or failed shards. Both come back with a success status, and `noc.py` drops the warning.

## The change

It only adds fields: `ok` keeps its meaning, so nothing that reads the output breaks. The reference implementation
is `change.patch` in this folder (public repo, with tests).

| Command | New fields |
|---|---|
| `metrics`, `metrics-at`, `logs` | `result`: `data` or `empty`; `complete`: `true` or `false`; `warnings`: list, only when partial; `note`: one line telling the model what to do |
| `metrics`, `metrics-at` | `query_notes`: PromQL's own remarks about the query (`PromQL info: ...` / `PromQL warning: ...` lines in `warnings`, and the whole `infos` list). They do not make the answer partial |
| `metrics-at` | `truncated` and a note when more than 50 series came back (as `metrics` already did) |
| `logs` | a warning when remote clusters were skipped; `data.groups_note` when `--group-by` shows only the top groups |

The notes, word for word:
- **Empty metrics:** `empty is not healthy: the query matched no series. Check that the metric and its labels exist
  ... before concluding anything.`
- **Empty logs:** `no matching logs in the window. That is evidence only if the index, field names and query are
  right ...`
- **Partial:** `incomplete data: part of the source did not answer (see warnings). Say so; do not treat it as the
  full picture.`
- **Empty and partial together** (nothing came back and a store or shard did not answer): `no data came back, and
  part of the source did not answer ...: the data may be in the part that did not answer. Say the data is missing;
  never conclude that things are fine.` The empty note is not shown then: the metric name is not the problem.

`result` counts only real values: a series or row whose values are all `NaN` is not data.

`noc-tools/SKILL.md` gets 5 lines under the first paragraph explaining `result`, `complete` and `ok: false` (see the
patch).

## Steps

1. Compare the work repo's files with the patch's base:
   ```bash
   git hash-object skills/noc-tools/scripts/noc.py skills/noc-tools/scripts/noclib.py skills/noc-tools/SKILL.md \
     scripts/anomaly_scan.py
   # base: noc.py 92d210d…, noclib.py 1ebea5f…, SKILL.md 5ea99c7…, anomaly_scan.py 44815b6… (7 characters are enough)
   git apply --check guides/2026-12-24/noc-tools-empty-partial/change.patch
   ```
   If all four match and the check passes, apply it with `git apply`. If they differ, which is likely, make the same
   change by hand:
   - `prom_range` and `prom_instant` take an optional `meta` dict. `prom_warnings` puts `body["warnings"]` into it,
     except PromQL annotations (lines starting `PromQL info:` or `PromQL warning:`, and the `infos` list), which go
     to `meta["query_notes"]`.
   - `prom_instant` reads all four answer shapes: vector, matrix (a range selector such as `x[5m]`: last point),
     scalar (`1+1`) and string. Before, a scalar or matrix answer crashed the command. `prom_range` skips native
     histogram series (`histograms` instead of `values`) instead of crashing.
   - **The anomaly scan** (`scripts/anomaly_scan.py`, the other caller of `prom_instant`) now passes `meta`. When
     Thanos answers partially, a series missing "now" proves nothing, so that run reports no `disappeared` or
     `appeared` finding for the check and records it under `partial` in `anomaly_runs.jsonl`. Drops and spikes on
     series that did come back are still reported. A string result is ignored there instead of crashing.
   - `out()` adds "result too large" to an existing `note` instead of replacing it, so a partial-data note is never
     lost when the output is cut.
   - Add a `status(found, warnings, empty_note, note, query_notes)` helper; `found` counts series with a real value. `cmd_metrics`, `cmd_metrics_at` and `cmd_logs` pass
     its fields to `out(...)`.
   - In `cmd_logs`, `timed_out`, `_shards.failed` and `_clusters.skipped` become warnings; a capped `--group-by`
     gets `groups_note`.
2. Add the 5 lines to `noc-tools/SKILL.md`.
3. Add or adapt the 12 tests in `tests/test_tools.py` and the anomaly test in `tests/test_scripts.py` (in `tests/test_tools.py` in the patch) and run the full test suite: before, and after.
4. Commit as one change, following the owner's git rules. Push only when he says so.
5. **Stage:** ask Rafiki about a metric with a deliberately wrong label. Expected: it checks the label or says it
   got no data. It must not say "fine".

## Measuring it

Run the structure suite before and after (`guides/2026-12-24/structure-suite/`). After a few days, count in
Langfuse the `noc.py metrics` calls whose output has `"result": "empty"`. A query that keeps coming back empty
usually means a wrong metric name in a skill or knowledge file. That is a fix source that was invisible before.

Known limit: a `+Inf` value prints as JSON `Infinity` (Python's default). The model reads it as text, so it is left
as is.

**Rollback:** revert the one commit.
