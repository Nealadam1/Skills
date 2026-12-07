---
name: jenkins
description: Jenkins REST recipes for driving existing jobs. Covers triggering and following builds (with a helper script that keeps console output out of context), finding the build for a commit, failed stages, failed tests and parameters, rebuilds, pending approval gates and aborts. Use whenever a deploy, rollback or diagnosis touches Jenkins.
---

# jenkins

You drive jobs that already exist. You never change job configuration,
credentials, agents, plugins or shared libraries. See SOUL.md.

## Auth and URLs

Env: `JENKINS_URL`, `JENKINS_USER`, `JENKINS_TOKEN` (a personal API token).
Requests authenticated with an API token need no CSRF crumb.

```bash
jk() { curl -sS --fail-with-body -u "$JENKINS_USER:$JENKINS_TOKEN" "$@"; }
```

- Folders nest as `/job/a/job/b`. Take job URLs from `deploy-map.yaml`.
- Multibranch: look up the branch job, don't hand-encode it. A branch
  `feature/x` becomes `.../job/feature%252Fx`.
  ```bash
  jk "$MB/api/json?tree=jobs[displayName,url]" | jq -r --arg b "$BRANCH" '.jobs[] | select(.displayName==$b) | .url'
  ```
  If a pushed branch has no job yet, start a branch scan with
  `jk -X POST "$MB/build"`, then look it up again.

## Trigger and follow: use the script

```bash
scripts/jenkins-build.sh "$JOB_URL" ENV=staging IMAGE_TAG=3f9c2a1   # trigger (params optional)
scripts/jenkins-build.sh --follow "$BUILD_URL"                     # attach to a running build
```

It prints `queued:`, `waiting: <reason>` (whenever the reason changes),
`started:`, `log: <file>`, a heartbeat each minute, then `result:`. On
anything but SUCCESS it also prints the last 80 lines. Exit codes: 0
SUCCESS, 2 UNSTABLE, 1 anything else. The full console stays in the log
file, so `grep` it instead of reading it all.

If you see `waiting: There are no nodes with label ...`, or the same
`waiting:` line for more than 10 minutes, that's an agent capacity problem
for DevOps. Report it. Don't cancel and retrigger.

## Recipes

```bash
# Build for a commit. Quickest: the url in the Bitbucket commit status. Otherwise:
jk "$JOB/api/json?tree=builds[number,url,result,building,actions[lastBuiltRevision[SHA1]]]{0,30}" \
  | jq -r --arg s "$SHA" '.builds[] | select(any(.actions[]?; .lastBuiltRevision.SHA1? // "" | startswith($s))) | [.number,.result,.url] | @tsv'
# Fallback: grep the console for "Checking out Revision <sha>"

# Who is building right now (to avoid racing someone else's deploy)
jk "$JOB/api/json?tree=builds[number,url,building,actions[causes[userId,shortDescription]]]{0,10}" \
  | jq -r '.builds[] | select(.building) | [.number, ([.actions[]?.causes[]?.shortDescription] | join("; ")), .url] | @tsv'

# Stages and the first failed one (Pipeline Stage View API; if it returns 404, grep the log instead)
jk "$BUILD/wfapi/describe" | jq -r '.stages[] | [.name, .status, (.durationMillis/1000|floor|tostring)+"s"] | @tsv'

# Failed tests
jk "$BUILD/testReport/api/json?tree=failCount,suites[cases[className,name,status,errorDetails]]" \
  | jq -r '.suites[].cases[] | select(.status=="FAILED" or .status=="REGRESSION") | "\(.className).\(.name): \(.errorDetails // "" | .[0:200])"'

# Parameters of a build (to rebuild it, or to find the previous deploy's tag)
jk "$BUILD/api/json?tree=actions[parameters[name,value]]" | jq -r '.actions[]?.parameters[]? | "\(.name)=\(.value)"'

# Pending approval gates (input steps)
jk "$BUILD/wfapi/pendingInputActions" | jq -r '.[] | [.id, .message] | @tsv'
```

## Reading a failed console log

Look for the **first** error, not the last line. The tail is usually `post`
steps and cleanup.

```bash
grep -nE 'ERROR|FAILURE|FAILED|Exception|exit code [1-9]|error:|fatal:|denied|timed out' "$LOG" | head -20
```

Quote the lines that matter and redact anything that looks like a secret.
Jenkins masks credentials it knows about as `****`, but other values can
still leak.

## Actions with side effects

| Action | Command | Allowed when |
|---|---|---|
| Rebuild with the same params | Read the params, then `scripts/jenkins-build.sh "$JOB" K=V ...` | Transient failure (one retry), or the developer asks |
| Approve an input gate | `jk -X POST "$BUILD/input/$ID/proceedEmpty"` | The developer is the named approver **and** explicitly says approve. For gates with parameters, give them `$BUILD/input/` instead |
| Reject an input gate | `jk -X POST "$BUILD/input/$ID/abort"` | The developer says so |
| Abort a build | `jk -X POST "$BUILD/stop"` | You or the developer started it (check `causes[].userId`). Someone else's build needs an explicit yes |

Never rerun a build to get past a failing test or quality gate. That's a
finding for `diagnose-deploy`.
