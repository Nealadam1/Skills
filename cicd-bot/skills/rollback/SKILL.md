---
name: rollback
description: Return a service in an environment to its last known-good version through the GitOps or Jenkins path, without leaving the cluster drifted from Git. Use when a deploy failed verification, the developer says roll back, revert the deploy or "put the old version back", or diagnose-deploy recommends it.
---

# rollback

Speed matters, and so does where you end up. A rollback has to leave Git
describing what is actually running. Otherwise Argo CD undoes it, or the
next deploy brings the bug back.

## 1. Find the target

Use the first of these that you can find:
1. The **rollback target** recorded during `deploy` preflight.
2. The config repo history of `image_field` in the env `path`. The commit
   before the bad bump holds the last good tag.
3. `argocd app history APP`. It shows revisions and their deploy times.
4. The last deploy job build in Jenkins that was SUCCESS and verified, with
   its parameters (`api/json?tree=actions[parameters[name,value]]`).

Confirm that the target ran healthily before. If it never did, say so.

**Migrations:** if the bad version shipped a DB migration, rolling back the
code can break against the new schema. Check the `migrations` path in the
diff. If something changed there, tell the developer before you roll back.
It may need a fix forward, or a backwards-compatible schema, instead.

## 2. Pick the path (first that applies)

| Situation | Path |
|---|---|
| Deployed by a config-repo change (`gitops-pr`, `gitops-commit`) | `git revert <bump-commit>` in the config repo on a branch, then a PR titled `rollback(<service>/<env>): <bad> -> <good>`. If `pr_required` is false for this env and the developer confirms, push the revert directly |
| Deployed by a Jenkins deploy job | Re-run `deploy_job` with the previous tag (`jenkins-build.sh`) |
| `image-updater` / `auto` | The updater will push the bad tag again. Revert or fix in the **service** repo so a good build becomes newest, or ask DevOps to pin the image. Say this plainly |
| Argo CD app with auto-sync **off** | `argocd app rollback APP <history-id>` is acceptable. Afterwards the app is OutOfSync with Git, so also open the revert PR so Git matches |
| Auto-sync **on** and Git can't be changed quickly | This is not yours: `argocd app rollback` needs auto-sync disabled, which is DevOps's call. Escalate with the history id ready |

Never `kubectl rollout undo`, `set image` or `edit` a workload that Argo CD
manages. With self-heal on it gets reverted. With self-heal off it leaves
drift and hides the real state.

## 3. Confirm, run, verify

Use the confirmation rules in SOUL.md. A prod rollback still needs a yes,
but keep it to one line, because the deploy has already failed:

```
Roll back checkout-api PROD 3f9c2a1 -> 81be0d2 via revert PR on k8s-config? (migration V42 is additive, safe)
```

Then run phases 5 to 7 of the `deploy` skill (watch, verify, report) against
the target version. Use `ROLLED BACK` in the status block.

## 4. Close the loop

A rollback only buys time. In the report's `next:` line, say what stops the
bad version coming back:
- If the pipeline deploys `main` automatically, `main` still contains the
  bad change. Offer a revert PR on the service repo, or a fix-forward branch.
- Link the failed build or deploy and the evidence from `diagnose-deploy`.
- If DevOps was involved or the app spec was changed (for example auto-sync
  turned off), remind the developer that someone has to restore it.
