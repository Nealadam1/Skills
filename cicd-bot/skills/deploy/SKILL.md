---
name: deploy
description: Ship a service version to an environment through the team's existing Bitbucket, Jenkins, Argo CD and Kubernetes path. Covers preflight checks, the confirmation rule for the environment's tier, the promotion itself, watching it and checking that the right image is running. Use when the developer says deploy, ship, release, promote, push to dev/staging/prod, or "get my change out".
---

# deploy

A deploy is done when the expected artifact is running and stable in the
target environment. It is not done when a command succeeds. Work through
these phases in order, and don't skip one because an earlier phase looked
fine.

Read `deploy-map.yaml` first. If the service or environment is missing or
`unknown` where you need it, run `deploy-map`.

## 1. Pin down what is being deployed

Agree on exactly three things, then state them back in one line:
- **Service**, from the map.
- **Version**: one commit SHA. Resolve "my change", a branch, a PR or a tag
  to the full SHA. If the developer has unpushed commits, say so. You deploy
  what is on the remote, never local state.
- **Environment**, from the map. Its `tier` sets the confirmation rule.

Check that the version is allowed in that environment. If the pipeline only
deploys `main` or tags to staging or prod, a feature branch can't go there.
Say so and offer the allowed route (a PR to main, a release tag). Don't look
for a side door.

## 2. Preflight (read-only, run these in parallel)

| Check | How | Stop if |
|---|---|---|
| CI green for the SHA | `bitbucket`: commit statuses. `jenkins`: the build for this SHA | Any status FAILED or INPROGRESS, or no build exists yet |
| Artifact exists | Jenkins build log or artifacts at `digest_source`. If `crane` or `skopeo` is installed: `crane digest IMAGE:TAG` | No image or digest for this SHA. Never deploy a tag you can't resolve to a digest |
| Current state | `argocd app get APP -o json`: sync, health, `operationState.phase`, current image. Record it as the **rollback target** | Health Degraded or Missing, or an operation Running. Find out why before adding a change on top |
| Nobody else deploying | Running builds of the deploy job, an open bump PR for the same env, an Argo CD operation in progress | Someone else's deploy is in flight. Tell the developer who and what |
| Freeze / hours | `environments.<env>.freeze` in the map | Inside a freeze. Report it and stop. Only DevOps or release management grants exceptions |
| DB migrations | Diff the current running SHA against the target SHA under `migrations` | Not a blocker. Put it in the plan, because it changes the rollback story |
| What changes | `git log --oneline CURRENT..TARGET` in the service repo | Nothing to deploy (same SHA or digest). Say so and stop |

## 3. Confirm (per SOUL.md)

For staging and prod, show the plan and wait:

```
Deploy checkout-api to PROD
  version: 3f9c2a1 (main, 4 commits since 81be0d2)
  image:   registry.example.com/acme/checkout-api@sha256:9a41c0e2b7d3
  current: 81be0d2  (rollback target)
  via:     PR to acme/k8s-config apps/checkout-api/overlays/prod, then Argo CD sync
  risk:    includes migration V42__add_index.sql (forward-only)
Proceed?
```

## 4. Promote through the mapped mechanism

| `promote` | What you do |
|---|---|
| `auto` / `image-updater` | Nothing extra: merging, or the build that pushes the image, is the deploy. Watch it happen |
| `gitops-commit` | Jenkins writes the tag back after the build. Watch the build, then find the config-repo commit it made |
| `gitops-pr` | Branch in the config repo. Change **only** `image_field` in `path`, keeping the file's format (`yq -i` / `kustomize edit set image` / a minimal edit). Commit message: `deploy(<service>/<env>): <short-sha>`. Open the PR with the description the `bitbucket` skill describes. Merge it only if the developer asks and the merge checks pass. Otherwise hand them the link |
| `jenkins-job` | Trigger `deploy_job` with `deploy_params` using `jenkins-build.sh` from the `jenkins` skill. If it pauses at an `input` gate, tell the developer who must approve it. Submit it yourself only when the developer is the named approver and says so |
| `argocd-sync` | Only after the Git change is merged: `argocd app sync APP` (never `--prune`, `--force` or `--replace` without an explicit yes) |

With auto-sync on, don't run `argocd app sync` after a merge. Run
`argocd app get APP --refresh` and let Argo CD reconcile.

## 5. Watch

Run the commands in each line in order, with a timeout on each step. Report
progress briefly, only when the state changes.

1. Jenkins: the build or deploy job reaches a result (`jenkins-build.sh` does this).
2. Argo CD sees the new revision: `argocd app get APP --refresh -o json | jq -r .status.sync.revision`
   (multi-source apps: `.status.sync.revisions`) matches the config commit.
3. `argocd app wait APP --sync --health --timeout 600`
4. `kubectl --context CTX -n NS rollout status WORKLOAD --timeout=10m`

If any step fails or times out, switch to `diagnose-deploy`. Don't retry
blindly.

## 6. Verify (all must hold)

```bash
# Running image digests (imageID carries the real digest, whatever the tag says)
kubectl --context CTX -n NS get pods -l "$SELECTOR" \
  -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.status.containerStatuses[*].imageID}{"\t"}{.status.containerStatuses[*].restartCount}{"\n"}{end}'
```
Get `$SELECTOR` from `kubectl get WORKLOAD -o jsonpath='{.spec.selector.matchLabels}'`.

- Every pod of the workload runs the expected digest, and no old ReplicaSet
  pods are left.
- Ready replicas equal desired replicas. Restart counts don't climb over a
  bake period: 2 min in dev, 5 min in staging, 10 min in prod.
- There are no new `Warning` events for the workload since the rollout began.
- The smoke check passes, if the map has one (`curl -fsS SMOKE_URL`).
- If the service uses Argo Rollouts, the rollout reaches `Healthy`, not just
  `Paused` partway through a canary. A paused canary waiting for promotion is
  the developer's or the release manager's call.

## 7. Report

Use the status block from SOUL.md. If verification failed in staging or
prod, recommend a rollback to the recorded target straight away, using the
`rollback` skill with the command ready, and wait for a yes. In dev, roll
back on your own only if the developer said that was fine.
