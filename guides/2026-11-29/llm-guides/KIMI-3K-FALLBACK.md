# Fallback model: kimi-3k (for the implementing LLM)

Owner decision (29/11): when DeepSeek V4 fails or is overloaded, Hermes switches to **kimi-3k**.
How fallback works in Hermes (verified v0.22.5, unchanged in v0.23.5): `../../review/PERFORMANCE.md` §3.8.
- **Triggers:** 429 and 500/502/503 after retries, and invalid responses; 401/403/404 switch immediately.
- **Scope:** one turn only. The next user message starts on DeepSeek again.
- **Reasoning:** resolved again for the fallback model.
- **Prompt cache:** the first fallback request has no prompt cache for the conversation, so it is slower.

## Config (`config.yaml`)
Fill in the endpoint. Keep the model id exactly as the endpoint lists it.
```yaml
fallback_providers:
  - provider: custom
    model: kimi-3k                     # verify: curl -s http://<kimi-endpoint>/v1/models | grep kimi-3k
    base_url: http://<kimi-endpoint>/v1
    key_env: BACKUP_LLM_KEY            # Secret hermes-noc-env; if the same gateway serves both models, it may be the same key

agent:
  api_max_retries: 1                   # fail over to kimi-3k fast when DeepSeek is overloaded (503/429)
  reasoning_overrides:
    "kimi-3k": medium                  # start here; measure on the evals, adjust
```
Before enabling it, check the following:
- **Tool calling.** Run `e2e_check.py` (`model.tool_calling`) with `model.default: kimi-3k` in a test pod. If tools do not work,
  kimi-3k cannot investigate; it may only answer from context. Do not enable it as the fallback.
- **Thinking control.** DeepSeek's `chat_template_kwargs` (thinking on, effort) is specific to DeepSeek's chat template.
  Confirm that it is NOT sent to kimi-3k: the `custom` fallback entry has no `extra_body`, unless one is added. Check in a
  Langfuse trace, or in the endpoint log, that the kimi-3k request has no DeepSeek-only fields. Find out from the model
  team how thinking is turned on or off for kimi-3k on their server, if at all.
- **Context window.** The long shared channel session must fit. If kimi-3k has a smaller context window than DeepSeek V4,
  set `model.context_length` correctly for the fallback, or expect compaction on switch. Verify that the key exists in the
  deployed version before you use it.
- **Same load?** If kimi-3k runs on the SAME overloaded GPU pool as DeepSeek, failover does not help at peak hours.
  Ask the model team.
- **Quality.** Run `evals/run_evals.py` against kimi-3k once and record the score next to DeepSeek's. The team should
  know what a fallback answer looks like.
- **Visibility.** The reply carries the fallback notice, and Langfuse shows `kimi-3k` on that turn. Add an alert if
  fallback turns exceed X% per hour: that means the primary is sick.

## Rollout
1. Test pod: run the checklist above, `e2e_check.py`, and the evals on kimi-3k.
2. Add the config, put `BACKUP_LLM_KEY` in the Secret, and redeploy. `start.sh` replaces `config.yaml` from the repo,
   so the change must be in git, not only made with `hermes fallback add`.
3. Verify in the test pod. Point the primary `base_url` at a dead address and ask a question. The answer must come from kimi-3k,
   with the fallback notice, and the Langfuse trace must show `kimi-3k`. Then restore the primary; the next message goes to DeepSeek.
4. `python3 deploy/upgrade_settings.py check` → `fallback_providers` shows as OK.

## Report to the owner
Report: does kimi-3k call tools (yes or no); does it run on separate GPUs (yes or no); its eval score next to DeepSeek's;
how long a switch takes in the test.
