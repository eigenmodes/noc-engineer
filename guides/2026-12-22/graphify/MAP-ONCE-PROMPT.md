# One-time mapping prompt (paste into Claude Code, in the WORK repo)

Paste everything below the line. It maps the project once and returns one file. It changes nothing in Rafiki.

---

Map this project once with graphify and give me one file, `system-map.draft.md`. Read-only for the project: do not
change SOUL.md, skills, config or scripts; the only files you may add are `.graphifyignore` and the `.gitignore`
line in step 4. Report in Hebrew.

1. **Check the input first.** List where the knowledge base describes the environment itself (servers, applications,
   clusters, the investigation path, rule/configuration flow). If it describes only Rafiki's own code and skills,
   stop and tell me; do not map.
2. **Model.** Ask me which model may read the knowledge base before any document is sent anywhere. Never use
   `MOONSHOT_API_KEY` (Kimi on Moonshot servers). If I have not answered, run code-only (`GRAPHIFY_BACKEND=none`).
3. **Install** graphify if missing: `pip install guides/2026-12-22/graphify/repo` (copy of Graphify-Labs/graphify,
   2229fd5; needs Python 3.11.5+), or `uv tool install graphifyy` if the network allows. Then `graphify install`
   (user level). Not `--project`: it writes a `CLAUDE.md` into the repo, and Hermes loads a `CLAUDE.md` from the
   agent's working directory into the bot.
4. **Scope.** Create `.graphifyignore` so only the knowledge base, `skills/`, `SOUL.md` and `scripts/` are read
   (exclude `guides/`, `tests/`, `deploy/`, `graphify-out/`, any trace exports). Add `graphify-out/` to `.gitignore`.
5. **Run once:** `/graphify . --wiki --no-viz`.
6. **Write `system-map.draft.md`** from `graphify-out/GRAPH_REPORT.md` and `graphify-out/wiki/`, exactly in the
   format of `guides/2026-12-22/graphify/system-map.template.md`:
   - Only components a NOC engineer investigates (servers, applications, clusters, data stores, the rule and
     configuration system). Leave out code internals (functions, classes).
   - Every relation has its source: `EXTRACTED` → "documented" with file and line; `INFERRED` → "inferred, to approve".
   - For each component, which Rafiki skill or `noc.py` command checks it. If none: "no tool" (that is a finding).
   - Contradictions between documents and components with no description go to "Open".
   - At most about 200 lines. No hostnames, IPs, tokens or customer names beyond what the knowledge base already holds.
7. **Return** `system-map.draft.md` as a file and stop. Do not put it into `skills/` and do not commit anything:
   I approve first. Tell me in 5 lines: how many components, how many relations (documented / inferred), what has
   no tool, and what is open.
