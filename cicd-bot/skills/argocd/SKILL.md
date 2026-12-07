---
name: argocd
description: Argo CD CLI recipes for the developer lane. Covers reading app sync, health and running images, diffing a pending GitOps change against live, refresh, sync and wait, history, resource health and pod logs, plus which commands belong to DevOps. Use whenever a deploy, rollback or diagnosis touches an Argo CD application.
---

# argocd

In GitOps, Git is the desired state and Argo CD makes the cluster match it.
Your levers are Git changes, plus a sync where auto-sync is off and the
developer is allowed to sync. App specs belong to DevOps.

## Auth

```bash
argocd login "$ARGOCD_SERVER" --sso --grpc-web     # interactive; or set ARGOCD_SERVER + ARGOCD_AUTH_TOKEN
export ARGOCD_OPTS="--grpc-web"                    # if the server sits behind an ingress that breaks gRPC
argocd account get-user-info                       # check
argocd account can-i sync applications "$PROJECT/$APP"
```

With apps in any namespace, app names are `namespace/app`. Use the name
from `deploy-map.yaml`.

## Read

```bash
argocd app get APP -o json | jq '{
  sync: .status.sync.status, revision: (.status.sync.revision // .status.sync.revisions),
  health: .status.health.status, images: .status.summary.images,
  op: .status.operationState.phase, opMsg: .status.operationState.message,
  conditions: [.status.conditions[]? | "\(.type): \(.message)"],
  autosync: (.spec.syncPolicy.automated != null)}'
argocd app get APP --refresh          # re-read Git now instead of waiting for the poll
argocd app get APP --show-operation   # sync progress, including hook (PreSync/PostSync) results
argocd app resources APP              # every resource with its sync and health status
argocd app history APP                # deployed revisions with IDs (rollback targets)
argocd app logs APP --kind Deployment --name NAME --tail 100   # pod logs, even without kubectl access
```

`.status.summary.images` is the quickest way to see what is running. Still
check digests in the cluster (`kubernetes` skill) before calling a deploy
verified.

| sync / health | Meaning |
|---|---|
| Synced / Healthy | Matches Git and is running fine |
| Synced / Progressing | Rollout in progress. Wait |
| Synced / Degraded | Matches Git, but something is unhealthy. Run `app resources`, then go to the k8s layer |
| Synced / Suspended | Paused, often an Argo Rollouts canary waiting for promotion. `app wait --health` won't finish |
| OutOfSync / any | Git and the cluster differ. Find out why before syncing (`app diff`) |
| Unknown | Argo CD can't render or compare. Read `.status.conditions` |

Gotcha: automated sync tries only **once** per Git revision. If that sync
failed, Argo CD won't retry the same commit (unless sync retry is
configured). The fix is a new commit or a manual sync, so say which one
applies.

## Preview a change before it merges

```bash
argocd app diff APP --revision "$PR_BRANCH_OR_SHA"   # live vs that Git revision
argocd app diff APP                                  # live vs the current target revision
```

Exit code 0 means no differences, 1 means differences, anything else is an
error. Put the relevant diff, trimmed, in the GitOps PR description when it
touches more than the image line.

## Act

| Command | When |
|---|---|
| `argocd app get APP --refresh` | Always fine. Use it after a merge, so you don't wait for the poll interval |
| `argocd app sync APP` | Auto-sync is **off**, the Git change is merged, the developer may sync this app, and the confirmation rule for the env tier is met |
| `argocd app sync APP --dry-run` | Validates manifests against the API server. Safe |
| `argocd app wait APP --sync --health --timeout 600` | After any change. Add `--operation` to wait for a running sync to finish |
| `argocd app terminate-op APP` | Only for a sync that you started and is stuck |
| `argocd app actions run APP restart --kind Deployment --resource-name NAME` | Restart via Argo CD instead of `kubectl rollout restart`. Confirm first in staging or prod |
| `argocd app rollback APP ID` | Only when auto-sync is off. See the `rollback` skill |

Needs an explicit yes, with the blast radius stated: `sync --prune`
(deletes resources removed from Git), `--force` (delete and recreate),
`--replace`, and `app delete-resource`.

**DevOps lane, never run:** `app create | delete | set | unset | patch | edit`,
`appset *`, `proj *`, `repo *`, `cluster *`, `account` changes, and anything
that turns auto-sync, self-heal or prune on or off.
