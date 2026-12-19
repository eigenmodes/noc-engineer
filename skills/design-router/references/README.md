# Design source catalog

The canonical registry is `sources.yaml`; routing decisions are in `routing.yaml`.

To fetch the listed upstream repositories into one local folder for inspection:

```bash
bash skills/design-router/scripts/fetch_sources.sh
```

By default this creates `skills/design-router/upstream/`. The fetched repositories are intentionally not included in this commit. Review each license, dependencies, security posture, and compatibility before deciding whether to vendor, pin, or install a source.

Do not load all sources for every request. Use `SKILL.md` and `routing.yaml` to select the smallest relevant subset.
