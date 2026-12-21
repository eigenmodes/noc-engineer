# Plugins for Rafiki: adding and writing them (22/12)

Checked against the Hermes v0.22.5 code (`hermes_cli/subcommands/plugins.py`, `hermes_cli/plugins.py`,
`hermes_cli/plugins_manifest.py`).

| Folder | What is in it |
|---|---|
| `rafiki/` | Our five plugins and their README (what each does, variables, order of enabling) |
| `external/` | Empty in git. The build copies plugins from the internal work repo here |

## How a plugin reaches the pod

1. **Build:** `rafiki/` and `external/` go into the image at `/opt/noc-engineer/plugins` (`deploy/Dockerfile`).
2. **Enable:** `start.sh` copies to `$HERMES_HOME/plugins` and enables **only** the names in `RAFIKI_PLUGINS`
   (`deploy/k8s.yaml`).
3. **Disable:** remove the name from the list and restart. `start.sh` disables and deletes only what it copied
   itself (listed in `plugins/.from-image`). Langfuse and plugins installed by hand are never touched.

---

## 1. A plugin from the internal work repo

**Rule:** code from the internal repo never goes into this git repo, because this repo is public.
`external/.gitignore` ignores everything copied there.

### Recommended: at build time

A CI step, before `docker build`:

```bash
PLUGINS_REPO=https://git.internal/<group>/hermes-plugins.git
PLUGINS_SHA=<full commit, 40 characters>        # pinned version; change only on purpose
git clone --filter=blob:none --no-checkout "$PLUGINS_REPO" /tmp/hp
git -C /tmp/hp checkout "$PLUGINS_SHA"
cp -r /tmp/hp/<plugin-a> guides/2026-12-22/plugins/external/
docker build -f deploy/Dockerfile --build-arg HERMES_IMAGE=... -t ... .
```

Then in `deploy/k8s.yaml`:

```yaml
- {name: RAFIKI_PLUGINS, value: "rafiki-quality <plugin-a>"}
```

**Why at build time:**
- The pod needs no git access and no token.
- Every version is pinned to an image tag.
- Rollback is the previous tag.

**Three things to check:**
- **Name:** the folder name equals `name` in `plugin.yaml`, and does not clash with `rafiki-*` or `langfuse`.
- **Dependencies:** if `plugin.yaml` has `python_dependencies`, Hermes does not install them. Add them to the pip
  line in `deploy/Dockerfile`, like Langfuse.
- **Code:** read the code before enabling it. A plugin runs inside the agent with all its permissions.

### Alternative: direct install, to try it in stage

```bash
hermes plugins install "https://git.internal/<group>/hermes-plugins.git#<plugin-a>" \
  --ref <full commit> --yes-deps --enable
```

- `#<plugin-a>` is a subfolder inside the repo. `git@...` and `ssh://` also work.
- **Token:** never put a token in the URL. Use an SSH key or a credential helper from a Secret.
- **Management:** `start.sh` does not manage a plugin installed this way. It stays until
  `hermes plugins remove <name>`. Update: `hermes plugins update <name>`.

### Official catalog plugin (like Langfuse)

`hermes plugins install <name>` needs internet. On a closed network, install from an internal mirror of
`hermes-official-plugins`: `<mirror>.git#<name>`. That is how `LANGFUSE_PLUGIN_SOURCE` in `start.sh` works.

---

## 2. Writing a plugin

One folder with two files:

```
<name>/
├── plugin.yaml
└── __init__.py
```

**`plugin.yaml`**

```yaml
name: team-example            # same as the folder name
version: "1.0.0"
description: One sentence, what it does and why
provides_hooks:
  - post_tool_call
# requires_env: [SOME_KEY]    # only if it must have it
```

**`__init__.py`**

```python
import logging
import os

log = logging.getLogger("team-example")
LIMIT = int(os.environ.get("TEAM_EXAMPLE_LIMIT", "10"))   # settings from env, with a default


def register(ctx):
    def after_tool(tool_name=None, result=None, **kw):   # Hermes calls with keyword args
        try:
            ...                                           # the work itself
        except Exception:
            log.exception("team-example failed")         # never break a turn
        return None

    ctx.register_hook("post_tool_call", after_tool)
```

**What a plugin can register:**
- **Hook:** `ctx.register_hook`.
- **Tool:** `ctx.register_tool`.
- **`/` command:** `ctx.register_command`.
- **Skill:** `ctx.register_skill`.

**The hooks we use** (all exist in v0.22.5; the full list is `VALID_HOOKS`):

| Hook | When | For |
|---|---|---|
| `pre_tool_call` | Before a tool | Blocking, only for a safety reason: return `{"action": "block", "message": ...}` |
| `post_tool_call` | After a tool | Measuring and logging |
| `transform_tool_result` | Before the model sees the result | Adding or trimming something in the result |
| `pre_llm_call` | Before a model call | A context line: return `{"context": "..."}` |
| `on_session_end` | End of a conversation | Summary |

**Our rules:**
1. **Guide, do not cage.** Block only when there is a safety reason.
2. **Never break a turn.** Everything inside `try`/`except`, and return `None`.
3. **Settings from env with defaults.** Secrets only from a Secret.
4. **Data goes to `$HERMES_HOME/<name>/`.** Never customer data in git.
5. **Fast.** A hook runs on every call, so no network calls without a timeout.
6. **One plugin, one purpose.**
7. **Test.** Add a test with a fake `ctx`, as in `tests/test_plugins.py`.

**Where a new plugin goes:**
- **General, no hostnames or secrets:** `rafiki/<name>/` here.
- **Specific to work:** the internal repo. It comes in through `external/`.

---

## 3. Before enabling in production

1. `python3 -m pytest tests/test_plugins.py`.
2. `hermes plugins validate <path>` in a Hermes image, not in the production pod.
3. Stage first. Then production, one plugin at a time.
4. No warnings about the plugin in `agent.log`.
5. **Rollback:** remove the name from `RAFIKI_PLUGINS` and restart.
