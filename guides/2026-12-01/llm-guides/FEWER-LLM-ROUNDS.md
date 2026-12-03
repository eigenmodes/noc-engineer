# Fewer model rounds per answer (for the implementing LLM)

**Finding (owner, 30/11, Langfuse):** many hops to the model per user question. Each hop costs: queue wait at the
overloaded DeepSeek server, plus thinking, plus re-reading the growing context. So fewer hops is the biggest speed lever.

Verify every Hermes key below in the deployed version before you change it (`hermes_cli/config_defaults.py`).

## 1. Measure first (Langfuse, 20 real turns, the slowest first)
For each turn, record:
- the number of model generations, split into **main-agent** generations and **auxiliary** generations (title, compression,
  background review, memory rewrite);
- tools per round: one per round means sequential, several means parallel;
- the tools repeated in the same turn (same query, other time range or label);
- tool outputs > ~4k tokens;
- tool errors followed by a retry;
- the time of each generation: queue + thinking.
Classify each extra hop as: sequential-but-independent / exploration / large-output follow-up / error retry / auxiliary.
Write the table to `PRODUCTION-STATUS.md`. The fix depends on which class dominates.

## 2. Fixes, by class (biggest lever first)

| Class | Fix |
|---|---|
| Exploration: the model "looks around" query by query | **Composite tool** `noc.py investigate --server A [--interface eth2] [--port 3] [--since 10:00]`: in ONE call it runs the standard checks for the 7 catalog metrics, compares them with last week, and returns a compact verdict: one status per hop, in path order (see `PATH-IN-ANSWERS.md`), plus what is abnormal, where, since when, and evidence links. It is a NEW command; it does not exist in `noc.py` yet. The model gets the picture in one hop |
| Sequential-but-independent | Skill text: "Plan first. Issue all independent queries in ONE reply, as parallel tool calls. Do not wait for one result to ask for another unless it depends on it." Hermes runs read-only tool calls from one reply concurrently; `agent.parallel_tool_call_guidance` (default true) must stay on |
| Large outputs | Tools return aggregates, not raw series: top-N rows, the deviation vs baseline, a short verdict, and a link to the full graph. Hard cap on output size; truncated output says so and gives the next filter to use |
| Error retries | Tools return clear errors with a hint (`"no data for label interface=eth9; known interfaces: eth0..eth3"`), so the next hop is right the first time |
| Wrong first step | Skills per question type name the first batch of checks. Raise `skills.index_desc_limit` to 200 after the upgrade (v0.23.6, `UPGRADE-TO-LATEST.md`), so the model picks the right skill |
| Auxiliary calls on the same overloaded model | `auxiliary.title_generation.enabled: false` (titles are not needed on Mattermost). Measure `auxiliary.background_review`, and turn it off if it costs a call per turn with no value. Route the auxiliaries you keep (compression) to a smaller/faster model if one exists (`auxiliary.<task>.model` / `provider`) |
| Runaway turns | Set `agent.max_turns` (default unset) to a sane cap, e.g. 12. When it hits the cap, the model answers with what it has and says what is still unchecked. Pick the number from the measurement in §1 |

## 3. Target and check
- Target: a typical "where is the problem" question ends in **≤ 3 main-agent generations**: plan + parallel batch,
  optional one follow-up, answer.
- Re-run the same 20 questions (from evals) after each change. Record the generations per turn, the time to answer, and
  the eval score. A change that cuts hops but lowers the score is reverted.

## 4. Report (Hebrew, bottom line first)
Report:
- hops per turn before and after;
- time to answer before and after;
- which class was the main cause;
- what was changed, and its eval impact.
