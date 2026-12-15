# Hermes Agent: Production Readiness & Upgrade Assessment

Assessment date: 2026-12-12 · Current production: **v0.22.5** (released 2026-10-22) · Assessor: Claude (static + external evidence only)

**Bottom line: no release newer than 0.22.5 is approvable for production today.**
The only realistic target is **v1.0.2**, classified **INSUFFICIENT EVIDENCE** (score 27/100). It is 2 days old
and published with waived tests, there are open upgrade-path bugs, there are no production reports, and no
internal validation has been run. Earliest re-evaluation: **2026-12-24** (14 days), target **2027-01-09** (30 days),
after a 7-day staging soak.

What was and was not done:
- **Verified in source code** (v0.22.5 and v1.0.2 tarballs pulled from the official repo): config-key compatibility,
  approval-gate order, state.db schema versions and downgrade behaviour, container init model.
- **External evidence:** official release notes (via mirrors of the GitHub release page), open GitHub issues found by search.
- **NOT done:** a full enumeration of open Critical/High issues (the GitHub issues API was not reachable from
  this session), and any runtime test. Every runtime item below is **NOT VERIFIED**.

---

## 0. Environment as actually deployed (corrections to the assessment brief)

The brief lists some components the deployment does not use. Scored against the real deployment:

| Brief says | Actual |
|---|---|
| MCP servers and custom MCP tools | No MCP in the agent (decision Nov 2026). Tools are `noc.py` via terminal |
| Loki / ELK | ECK (Elastic). No Loki |
| Persistent memory | Built-in `MEMORY.md`/`USER.md` (one shared file), `state.db` sessions |
| Multiple agent profiles | One profile today. Specialist profiles are a future option |
| Concurrent users | Mattermost DMs + one shared channel session (`group_sessions_per_user: false`) |

If MCP is introduced later, MCP compatibility must be assessed separately.

---

## 1. Candidate overview

| Version | Date | Classification | Reason |
|---|---|---|---|
| v0.22.6, v0.22.7 | 2026-11-02, 2026-11-03 | **NO-GO** | Not patch releases: every Hermes release is cut from `main`. There are 4,064 commits between v0.22.5 and v0.22.7. The line is closed and gets no further fixes |
| v0.23.0 – v0.23.6 | 2026-11-05 → 2026-12-01 | **NO-GO** | Line closed. v1.0.0 rolls up v0.23.1–v0.23.6. Upgrading here means a second migration later |
| v1.0.0, v1.0.1 | 2026-12-08, 2026-12-10 | **NO-GO** | Superseded by v1.0.2 on the same line |
| **v1.0.2** | 2026-12-10 (published 2026-12-11) | **INSUFFICIENT EVIDENCE** | Detailed below |

Release model (verified in `apps/docs/.../stable-releases.md`, v1.0.2): every `vX.Y.Z` tag passes a "Stable Release"
CI gate. Canary builds are separate. There is no LTS line. A "patch" number does not mean a small change.

---

## 2. v1.0.2: full report

### 2.1 Official release maturity
- Officially Stable: **yes** (stable channel; Docker `nousresearch/hermes-agent:stable`).
- Technically functional: **plausible** (stable CI gate passed).
- Production-tested by others: **NOT VERIFIED.** No credible production report found.
- Production-ready for our environment: **NOT VERIFIED.**
- Published with **5 waived CI tests**, all Desktop/installer legs (Webapp paging timing, macOS/Windows install and
  update acceptance). The maintainers attribute them to test harness problems ("product path verified").
  Not in our path, but it shows the release cadence is ahead of the release's own test suite.
- Age on 2026-12-12: **2 days** (minimum 14 required).

### 2.2 Major changes vs 0.22.5 that touch our hats
| Change | Relevance | Evidence |
|---|---|---|
| Skill index shows a configurable share of each skill description (`skills.index_desc_limit`, 60–1024). **In 0.22.5 it is hard-coded to 57 characters + "..."** | High: skill routing for customer service and incident handling | Code: `agent/skill_utils.py` both versions |
| Fallback: a dead primary hands over immediately; a short throttle benches a key for 30 s instead of 1 h | High: DeepSeek overload + GLM/MiniMax/Kimi fallback | Release notes v1.0.0 (#156848, #165136, #163439) |
| Clarify: a message sent while a clarify is pending runs at once; default wait 90 s (was 3600 s) | Medium: chat UX | Release notes (#150916); default verified in code |
| Cron runs spanning a gateway restart deliver once; locked ledgers no longer skip jobs | Medium: hourly anomaly scan, 09:00 report, Jira poller | Release notes (#161780, #162116, #158541) |
| Terminal foreground commands are no longer cut at 420 s | Medium: long `noc.py` queries | Release notes (#137243) |
| Idle sessions can compact in the background (`compression.idle_compact_after_seconds`) | Low–medium: the shared channel session grows | Release notes; key verified in code (default 0) |
| `/yolo` admin-only by default | Low: already enforced with `allow_admin_from` | Release notes (#163453); code `gateway/slash_commands.py` |
| Docker: no volume fill after an image upgrade, no data-volume rescan on each `PUID` restart | Medium: PVC-backed upgrades | Release notes (#148532, #161733, #165405) |

### 2.3 Breaking changes and behaviour differences (relevant subset)
| Item | Impact on us |
|---|---|
| **Approval floor extended, and a command whose hardline scan cannot finish is human-only, even with `approvals.mode: off`** (verified: `approval/gate.py`). With no human it is blocked | **Risk:** long or complex shell commands in investigations may start failing |
| Unattended turns cannot merge, release, write to the Git host API or push to main when `<ctx>_mode` is `deny` | None today (`cron_mode: approve`). Applies if it goes back to `deny` |
| Subagents have no step cap unless `delegation.max_iterations` is set | None today (`delegation` disabled). Set it if delegation is ever enabled |
| `/reload-mcp` → `/reload mcp`, `/reload-skills` → `/reload skills` | Runbooks and scripts that call them |
| Webhook signature v2 required for generic senders | None (no webhook platform) |
| Memory providers ByteRover/RetainDB moved to plugins | None (built-in memory) |
| New container service `profile-gateways`: per-profile gateways are restored from the data volume at boot | None with one profile. Review before adding profiles |
| `clarify_timeout` default 3600 → 90 | Our explicit 120 still applies |

**Config compatibility (verified):** every key in `guides/2026-12-09/config-v0.22.5.yaml` exists with the same meaning
in v1.0.2. The unknown-key set is identical to v0.22.5, where those keys are read outside `DEFAULT_CONFIG`.

### 2.4 Open Critical/High issues and regressions
Found by web search on 2026-12-12. **A full list was NOT obtained** (GitHub API unreachable from this session).

| Issue | Version | Applies to us? |
|---|---|---|
| [#167107](https://github.com/NousResearch/hermes-agent/issues/167107): after `hermes update --no-gateway-restart` **0.22.5 → 1.0.0**, the running gateway serves turns on stale code (opened about 2026-12-10) | Source install, in-place update | **No**, if we upgrade by image swap + pod restart. **Yes** if anyone runs `hermes update` inside the pod |
| [#168533](https://github.com/NousResearch/hermes-agent/issues/168533) + [#168534](https://github.com/NousResearch/hermes-agent/issues/168534): `hermes update` hot-loads new plugins into the stale gateway; a platform loses its adapter (0.23.6 → 1.0.2; reconcile order unchanged in v1.0.2) | In-place update | Same as above. Mattermost is a plugin platform in v1.0.2 (`plugins/platforms/mattermost`) |
| [#168385](https://github.com/NousResearch/hermes-agent/issues/168385): Linux desktop in-app update 1.0.0 → 1.0.2 leaves the gateway in a 203/EXEC boot loop | Desktop app | No |
| [#166840](https://github.com/NousResearch/hermes-agent/issues/166840): `hermes update` leaves the gateway dead on Windows; messages dropped during drain | Windows | No |
| [#168649](https://github.com/NousResearch/hermes-agent/issues/168649): secondary Desktop window fails after a gateway restart (v1.0.0, reproduced on v1.0.2) | Desktop | No |
| [#167657](https://github.com/NousResearch/hermes-agent/issues/167657): `gateway run --replace` refuses to take over an auto-started gateway | Windows / Desktop | No |

Pattern: the open bugs cluster in the **upgrade and gateway-restart path**. Our path, a new image in a fresh pod,
avoids the in-place updater. It is still **NOT VERIFIED** by any report.
No Mattermost-, cron- or state.db-specific v1.0.x regression was found (absence of evidence, not evidence).

### 2.5 Gateway and MCP compatibility
- Gateway: same Mattermost adapter family (now loaded as a platform plugin), same config keys. Runtime **NOT VERIFIED.**
- MCP: not used. N/A.

### 2.6 Memory and session compatibility
- `state.db` schema **32 (v0.22.5) → 35 (v1.0.2)**, migrated automatically on first open (verified: `SCHEMA_VERSION`).
- **Downgrade is unsupported** (verified, v0.22.5 `hermes_state_common.py`). An older Hermes "never refuses a newer
  schema", and a trigger message states: *"state.db was upgraded by a newer Hermes … Downgrading is unsupported."*
  ⇒ Switching the image back to 0.22.5 is **not** a rollback.
- `MEMORY.md`/`USER.md`: plain files, no format change found. NOT VERIFIED at runtime.

### 2.7 OpenShift compatibility (static)
- Same container model in both versions (verified): `USER root` + s6-overlay init (UID remap, chown) that drops to
  the `hermes` user, `HERMES_HOME=/opt/data`, `VOLUME /opt/data`, the same entrypoint. Whatever SCC runs 0.22.5
  today (it needs root at init) should run v1.0.2. **NOT VERIFIED.**
- New: an s6 `profile-gateways` service (nested unprivileged supervisor). It is extra processes, idle with one profile.
- Probes, CPU/memory, leaks, graceful shutdown under OpenShift: **NOT VERIFIED.** Release notes claim
  "restarts once idle" and "restarts no longer kill live work". Check that `terminationGracePeriodSeconds` covers it.
- Manifest changes required: none identified. Recommended: pin the image by digest; keep `HERMES_WRITE_SAFE_ROOT`.

### 2.8 Real-world production evidence
None credible found. Public material is release-note mirrors, tutorials and bug reports. **0 points.**

### 2.9 Upgrade risks (ranked)
1. **One-way DB migration**: rollback needs a data restore (2.6).
2. **New command blocking under `mode: off`**: investigations may fail on complex commands (2.3).
3. **Release too fresh**: 2 days old, waived tests, active patch cadence (two patches in 3 days).
4. **Mattermost now a plugin platform**: open reconcile bugs exist on the in-place update path (2.4).
5. Default changes we do not set explicitly (clarify 90 s, skill index width, prompt-cache TTL `auto`).

---

## 3. Recommended migration procedure (when the gates open)

Staging (isolated OpenShift namespace):
1. Snapshot the production PVC (CSI VolumeSnapshot or `tar` of `/opt/data` with the pod scaled to 0). Restore it into staging.
2. Staging config = production config, plus: separate Mattermost bot and test channel, cron delivery to the test
   channel, Jira poller off (or a test project), same read-only credentials, `skills.index_desc_limit: 300`.
3. Deploy v1.0.2 **by digest**. Never run `hermes update` inside a pod (issues #167107, #168533/4).
4. Check the logs for the schema migration 32 → 35 and any migration error.
5. Run the test suite (section 5), then the 7-day soak.

Production:
1. Maintenance window. Announce it in the team channel.
2. Scale the Deployment to 0: no concurrent writers to `state.db`.
3. Back up the **whole `/opt/data`** (not only `state.db`: also `state.db-wal/-shm`, `cron/`, `skills/`, `memories/`,
   `pending/`, `sessions/`) to Artifactory. Record the current image digest and the Git tag of the config.
4. Deploy the v1.0.2 digest. Scale to 1. Smoke tests 5.1–5.3. Watch Langfuse and the logs for 24 h.

## 4. Rollback procedure

Switching the image back is **not** enough (2.6).
1. Scale to 0.
2. Restore the **full `/opt/data` backup** taken in production step 3 (PVC restore from snapshot, or wipe and untar).
3. Deploy the recorded 0.22.5 digest and the matching config tag. Scale to 1.
4. Verify: `/whoami`, one known session resumes, cron jobs listed, skills count equals `main`.
5. **Data loss accepted:** sessions, memory writes and cron output created after the upgrade are gone. Export what
   matters before restoring (Langfuse keeps traces independently).
6. The rollback itself must be rehearsed in staging (test 5.8) before production approval.

## 5. Production validation test suite (targets for staging)

| # | Test | Target | How (our environment) | Result |
|---|---|---|---|---|
| 5.1 | Gateway requests | 100 without unexplained failure | scripted DMs to the staging bot (real past questions), check replies + Langfuse errors | NOT RUN |
| 5.2 | Tool execution (`noc.py`, no MCP) | 50 expected executions succeed | the same 100 questions; count tool calls that end in error or block | NOT RUN |
| 5.3 | Memory persistence | no loss after restart | write a marker via memory, restart the pod, read it back | NOT RUN |
| 5.4 | Cron | 20 runs, none lost or duplicated | anomaly job on `*/15` in staging for 5 h; compare runs in `cron/output` to deliveries | NOT RUN |
| 5.5 | Session recovery | 50 sessions resume correctly | 50 DM sessions, restart, continue each one; check context | NOT RUN |
| 5.6 | Concurrency | 5 simultaneous independent requests | 5 users at once (4 DMs + 1 channel); no cross-talk, no interrupt | NOT RUN |
| 5.7 | OpenShift restarts | 10 restarts, no state loss | `oc rollout restart` ×10 under light load; DB integrity check after each | NOT RUN |
| 5.8 | Rollback | restore to 0.22.5 works | full section 4 in staging | NOT RUN |
| 5.9 | Command blocking under `mode: off` (ours) | 0 unexpected blocks | grep the logs for blocked or scan-incomplete commands during 5.1/5.2 | NOT RUN |
| 5.10 | Skill routing (ours) | ≥ baseline on 10 questions | compare the skill loaded per question, v0.22.5 vs v1.0.2, in Langfuse | NOT RUN |

Baseline: run 5.1, 5.2, 5.4 and 5.10 once on 0.22.5 in staging first, so the results can be compared.

## 6. Production readiness score: v1.0.2

| Category | Weight | Score | Basis |
|---|---|---|---|
| Release maturity | 15 | 4 | stable gate passed, upgrade notes documented; **age 2 days (fail)**, waived tests |
| Bug and regression analysis | 20 | 6 | open bugs found are mostly outside our path; **full Critical/High list NOT VERIFIED** |
| Core functionality | 25 | 7 | config, approval and skill semantics verified **statically only**; no runtime test |
| OpenShift compatibility | 15 | 6 | container model unchanged (verified); probes, resources, shutdown **NOT VERIFIED** |
| Upgrade and rollback | 15 | 4 | one-way migration identified, procedure written; **rollback not rehearsed** |
| Real-world production evidence | 10 | 0 | none found |
| **Total** | **100** | **27** | below 80 |

Mandatory gates:
| Gate | Status |
|---|---|
| Available ≥ 14 days | **FAIL** (2 days) |
| No open Critical/High issue affecting our environment | NOT VERIFIED |
| Config compatibility | PASS (static) |
| 7-day staging soak passed | NOT DONE |
| Rollback rehearsed with data restore | NOT DONE |

## 7. Final decision

**v1.0.2: INSUFFICIENT EVIDENCE.** Not approvable for production. Recommended now: deploy it to **staging only**,
run the baseline and the test suite, and start the soak, so the evidence exists by the 14–30-day mark.

Earliest re-evaluation: 2026-12-24. If a newer v1.0.x appears, it replaces v1.0.2 as the candidate and its own age clock starts.

---

## Sources

| Source | Date | Quality |
|---|---|---|
| Official source tarballs v0.22.5, v1.0.2 (`git archive` of tags, github.com/NousResearch/hermes-agent) | tags 2026-10-22, 2026-12-10 | **High** (primary, verified in code) |
| v1.0.0 release notes, mirrored: https://newreleases.io/project/github/NousResearch/hermes-agent/release/v1.0.0 | retrieved 2026-12-11 | High (verbatim mirror of the official notes) |
| v1.0.1/v1.0.2 notes and waived tests: https://releasebot.io/updates/nousresearch/hermes-agent | retrieved 2026-12-12 | Medium–high (mirror) |
| v1.0.2 release entry: https://github.com/NousResearch/hermes-agent/releases | published 2026-12-11 | High |
| Issues #167107, #168533, #168534, #168385, #166840, #168649, #167657 (links in 2.4) | 2026-12-09 → 2026-12-12 | High for existence; severity not labelled in what was visible |
| Release-date coverage: https://forest.watch.impress.co.jp/docs/news/2163214.html | 2026-12-09 | Medium (press) |

Correction to earlier chat advice: the "gateway refuses to start after reboot (stale PID)" fix is listed in the
**v1.0.0** notes. It is not a v1.0.0 regression fixed in v1.0.1. Preferring v1.0.2 over v1.0.0 still holds (newest fixes on the line).
