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

The notes, word for word:
- **Empty metrics:** `empty is not healthy: the query matched no series. Check that the metric and its labels exist
  ... before concluding anything.`
- **Empty logs:** `no matching logs in the window. That is evidence only if the index, field names and query are
  right ...`
- **Partial:** `incomplete data: part of the source did not answer (see warnings). Say so; do not treat it as the
  full picture.`

`noc-tools/SKILL.md` gets 5 lines under the first paragraph explaining `result`, `complete` and `ok: false` (see the
patch).

## Steps

1. Compare the work repo's `skills/noc-tools/scripts/noc.py` and `noclib.py` with the patch's base. If they match,
   apply it: `git apply guides/2026-12-24/noc-tools-empty-partial/change.patch`. If they differ, which is likely,
   make the same change by hand:
   - `prom_range` and `prom_instant` take an optional `meta` dict and put `body["warnings"]` into it. The default
     stays `None`, so other callers, such as the anomaly scan, are unchanged.
   - Add a `status(found, warnings, empty_note, note)` helper. `cmd_metrics`, `cmd_metrics_at` and `cmd_logs` pass
     its fields to `out(...)`.
   - In `cmd_logs`, `timed_out` and `_shards.failed` become warnings.
2. Add the 5 lines to `noc-tools/SKILL.md`.
3. Add or adapt the 5 tests (in `tests/test_tools.py` in the patch) and run the full test suite: before, and after.
4. Commit as one change, following the owner's git rules. Push only when he says so.
5. **Stage:** ask Rafiki about a metric with a deliberately wrong label. Expected: it checks the label or says it
   got no data. It must not say "fine".

## Measuring it

Run the structure suite before and after (`guides/2026-12-24/structure-suite/`). After a few days, count in
Langfuse the `noc.py metrics` calls whose output has `"result": "empty"`. A query that keeps coming back empty
usually means a wrong metric name in a skill or knowledge file. That is a fix source that was invisible before.

**Rollback:** revert the one commit.
