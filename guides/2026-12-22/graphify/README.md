# A system map for Rafiki with graphify (22/12)

**The idea:** graphify maps the knowledge base into a graph once, the owner approves the map, and it goes into
Rafiki as a knowledge document. graphify itself goes neither into Hermes nor into the project.

| In this folder | What it is |
|---|---|
| `repo/` | The full graphify repo (Graphify-Labs/graphify, commit `2229fd5`, 2026-12-20). Apache-2.0 and MIT, see `repo/LICENSE*`, `repo/NOTICE` |
| `MAP-ONCE-PROMPT.md` | One prompt to paste into Claude Code in the work repo. It maps and returns one file |
| `system-map.template.md` | The format of the file that comes back |

## 4 steps

1. **Map, once, on the owner's machine.** In Claude Code, in the work repo, paste `MAP-ONCE-PROMPT.md`. It returns
   `system-map.draft.md`.
2. **Approve.** Go through the draft. Every relation is marked with its source: **documented** (written in a
   document, with file and line) or **inferred** (graphify guessed). An inferred relation goes in only after the
   owner approves it. Rafiki treats everything it is given as fact.
3. **Into Rafiki.** The approved file goes to `skills/noc-environment/references/system-map.md`. In
   `noc-environment`'s `SKILL.md`, add one line: "Map of components and relations: `references/system-map.md`; read
   it when you need to know what feeds what." This is the format Hermes expects for knowledge: a short skill, with
   the details loaded only when needed. No new skill.
4. **Measure in stage.** Run the same questions before and after, and compare:
   ```bash
   OUT=guides/2026-12-22/checks/out/system-map; mkdir -p $OUT      # git-ignored: traces never reach git
   python3 guides/2026-12-22/checks/lf_traces.py export --since <before> --until <before+1h> --out $OUT/before.jsonl
   python3 guides/2026-12-22/checks/lf_traces.py export --since <after> --until <after+1h> --out $OUT/after.jsonl
   python3 guides/2026-12-22/checks/lf_traces.py report $OUT/before.jsonl --out $OUT/before.md
   python3 guides/2026-12-22/checks/lf_traces.py report $OUT/after.jsonl --out $OUT/after.md
   ```
   **Good means:** fewer steps per question, fewer loops, and the same accuracy or better. If there is no
   improvement, it does not go in.

## Important

- **Content is sent to a model.** graphify parses code locally with no model, but documents, PDFs and images go to
  a model:
  - **In Claude Code:** the session's model. Make sure the knowledge base may be sent to it.
  - **Without Claude Code (`graphify extract`):** the provider is picked automatically from whichever key is set.
    **`MOONSHOT_API_KEY` (Kimi) goes to Moonshot servers in China**, so only an internal endpoint (explicit
    `--backend`) or a local Ollama.
  - **When in doubt:** `GRAPHIFY_BACKEND=none` maps code only, with no model at all.
- **`graphify-out/` never goes into git,** not here and not at work. The prompt adds it to `.gitignore`.
- **Requirements:** Python 3.11.5 or newer. On a closed network, install from the copy in this folder:
  `pip install guides/2026-12-22/graphify/repo`. Dependencies come from the internal pip mirror.
- **What not to do:**
  - Do not install graphify as a skill in Rafiki.
  - Do not give Rafiki `graph.json`.
  - Do not replace the approved terms and path (check 4).
- **The graph is only as good as the documents.** If the knowledge base does not describe the environment
  (servers, applications, path), the result is a map of Rafiki's own code only, which hardly helps it. The prompt
  checks this first and stops if needed.
- **Updates:** when the knowledge base changes, run again (`--update` parses only changed files) and approve the
  differences.
