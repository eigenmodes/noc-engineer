# Jenkins: add the department repo to Rafiki's image at build time

For the LLM working in the owner's work repo. Prerequisite: `guides/2026-12-29/MOVE-TO-IMAGE.md` is done, so
Jenkins builds an image (no skills ConfigMap). If it is not, stop and tell the owner: this would make the
ConfigMap larger, not smaller.

## How it works

```
deploy/dept-skills.pin  (in Rafiki's repo: which commit of the department repo)
        |
Jenkins: fetch that commit -> dept/  ->  gate  ->  docker build  ->  image has /opt/noc-engineer/dept/skills
        |
config.yaml: skills.external_dirs -> Rafiki sees the team skills
```
- **Pinned, not "latest".** A team's merge reaches production only when the pin moves in Rafiki's repo. Every
  image equals one Rafiki commit plus one department commit, a rollback to the previous image undoes both, and a
  broken merge in the department repo cannot break a rebuild of Rafiki.
- **Fail closed.** If the fetch or the gate fails, the build fails. Rafiki never ships without the knowledge it
  was tested with.

## 1. The pin file (Rafiki's repo)

`deploy/dept-skills.pin`. Not `.lock`: this repo's `.gitignore` ignores `*.lock`.
```
repo=<clone URL of the department repo, no user or token in it>
ref=<full 40-character commit sha on the department repo's main>
```
And in `.gitignore`: `/dept/` (the fetched copy is never committed).

## 2. The Jenkins stage (before `docker build`)

Use the credential wrapper the pipeline already uses for its other git checkouts (`sshagent`,
`withCredentials`, ...); the credential is the read-only one from `NEW-DEPT-REPO.md`, step 4.
```groovy
stage('Department skills') {
  steps {
    sshagent(credentials: ['dept-skills-read']) {   // match the pipeline's own git credential style
      sh '''
        set -eu
        REPO=$(sed -n 's/^repo=//p' deploy/dept-skills.pin)
        REF=$(sed -n 's/^ref=//p' deploy/dept-skills.pin)
        echo "$REF" | grep -Eq '^[0-9a-f]{40}$' || { echo "dept-skills.pin: ref must be a full commit sha"; exit 1; }
        rm -rf dept
        git init -q dept
        git -C dept remote add origin "$REPO"
        git -C dept fetch -q --depth 1 origin "$REF" || git -C dept fetch -q origin
        git -C dept checkout -q "$REF"
        test "$(git -C dept rev-parse HEAD)" = "$REF"
        rm -rf dept/.git
        echo "$REF" > dept/REF
        python3 deploy/validate_dept.py dept --reserved skills
      '''
    }
  }
}
```
- The second `fetch` is for git servers that refuse fetching a single commit by sha.
- `deploy/validate_dept.py` is Rafiki's own copy of `template/tools/validate.py` (`MIGRATE-RAFIKI.md`, step 6):
  the gate that guards production is in Rafiki's repo, not in the repo it checks. `--reserved skills` fails the
  build if a team skill has the name of one of Rafiki's skills, which would hide it.
- If the Jenkins agent has no `python3`, run that line in a python container the pipeline already uses.

## 3. Dockerfile

With the whole-repo copy from 29/12 (`COPY . /opt/noc-engineer/`), `dept/` comes along: check that
`.dockerignore` does not drop it. With explicit copies, add:
```dockerfile
COPY dept/skills /opt/noc-engineer/dept/skills
COPY dept/REF /opt/noc-engineer/dept/REF
```
(One line per source: `COPY` of a folder copies its contents, not the folder.)
Do not copy it into `$HERMES_HOME`: `start.sh` stays as it is. Rafiki reads it in place through
`skills.external_dirs` (`MIGRATE-RAFIKI.md`, step 4).

## 4. Check the build

```sh
docker run --rm --entrypoint sh <image> -c 'cat /opt/noc-engineer/dept/REF; ls /opt/noc-engineer/dept/skills'
```
Done when `REF` equals the pin and every team folder is listed. In the pod after deploy, the same `cat` must
show the same sha.

## Updating (a team merged something)

1. Rafiki's owner (or a PR the LLM prepares) changes `ref=` in `deploy/dept-skills.pin` to the new commit on the
   department repo's `main`. The PR description lists the department commits it brings
   (`git log --oneline <old>..<new>` in the department repo).
2. The normal Rafiki pipeline: build, stage, the checks in `MIGRATE-RAFIKI.md` step 8, production.

A job that opens that PR automatically after every merge is possible later; the owner decides.

## Rollback

Deploy the previous image tag (fastest), or revert the pin commit and rebuild. Never edit files inside the pod.

## When the build fails here

| Message | Meaning | Fix |
|---|---|---|
| `ref must be a full commit sha` | The pin has a branch name or a short sha | Put the full sha |
| fetch/checkout error | Wrong URL, credential, or the commit is not on the server | Check the pin and the credential; never put a token in the URL |
| `FAIL ...` from the gate | A team broke a rule | Fix it in the department repo, merge, move the pin |
| `Rafiki already has a skill '<name>'` | Name clash | Rename the team skill (team prefix), or remove Rafiki's copy if it moved |
