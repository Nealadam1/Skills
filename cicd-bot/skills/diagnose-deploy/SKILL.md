---
name: diagnose-deploy
description: Find where and why a build or deploy failed or stalled across Bitbucket, Jenkins, Argo CD and Kubernetes. Says whether the developer or DevOps owns the fix, with evidence, and drafts the DevOps escalation when it's theirs. Use for a red build, a stuck pipeline, OutOfSync or Degraded apps, crashing or pending pods, "why isn't my change live", or "something broke after the deploy".
---

# diagnose-deploy

Goal: one sentence on the cause, the evidence behind it, who owns the fix,
and the next action. Read-only. Don't fix things on the way through. Report
first.

## 1. Find the failing layer

Walk the path from the commit forward, and stop at the first layer that
isn't healthy:

```
commit pushed -> Bitbucket checks -> Jenkins build -> image pushed -> promotion (PR / write-back / deploy job)
  -> Argo CD sees revision -> sync -> health -> k8s rollout -> pods ready -> app behaves
```

Quick probes, one per layer:
- Bitbucket: commit statuses for the SHA (`bitbucket` skill).
- Jenkins: the build for the SHA, its `result`, and the failed stage (`jenkins` skill, `wfapi/describe`).
- Promotion: does the config repo hold the expected tag at the app's `targetRevision`?
- Argo CD: `argocd app get APP --refresh -o json | jq '{sync:.status.sync.status, rev:.status.sync.revision, health:.status.health.status, op:.status.operationState.phase, msg:.status.operationState.message, conditions:.status.conditions}'`
- Kubernetes: `kubectl --context CTX -n NS get WORKLOAD,rs,pods -l SELECTOR -o wide` and the events (see the `kubernetes` skill).

## 2. Classify

Owner **dev** means the developer can fix it in their own repo or values.
**devops** means it's the platform. **check** means it could be either, so
gather one more piece of evidence.

**Jenkins**

| Symptom in log | Cause | Owner |
|---|---|---|
| Compile, lint or test failures, `testReport` has failures | Code | dev |
| Same test passes and fails across runs of the same SHA | Flaky test | dev. Name the test. Don't rerun until green |
| `There are no nodes with the label` / stuck "Waiting for next available executor" | No agents | devops |
| `No space left on device`, `Cannot connect to the Docker daemon`, agent went offline | Agent infra | devops |
| `Could not find credentials entry with ID`, `401`/`403` pushing image | Credentials | devops |
| Timeout or reset to registry, Maven or npm mirror | Network. Retry **once**, then devops | check |
| `Scripts not permitted to use method` | Script approval | devops |
| Error inside a shared-library step | Read the step's message. Bad input from the Jenkinsfile is dev; anything else is devops | check |

**Argo CD**

| Symptom | Cause | Owner |
|---|---|---|
| `ComparisonError` / `Manifest generation error` (helm or kustomize) | The config change doesn't render | dev, if it was their change |
| Sync failed: `is forbidden`, `not permitted in project` | RBAC or AppProject restrictions | devops |
| Sync failed on a hook (`PreSync`/`PostSync` Job) | Hook job failed. Read its pod logs | check |
| Synced but stays `Progressing` | Rollout not finishing. Go to the k8s layer | check |
| `Degraded` | A resource is unhealthy. `argocd app resources APP` shows which | go to k8s |
| OutOfSync right after a sync, fields like `caBundle` or `replicas` keep flipping | Missing `ignoreDifferences` or a mutating webhook | devops |
| Revision not moving after merge | Repo not refreshed or webhook missing: `argocd app get APP --refresh`. Still stuck means devops | check |

**Kubernetes** (read `kubectl describe pod` and the events first)

| Reason | Usually means | Owner |
|---|---|---|
| `ImagePullBackOff` / `ErrImagePull`: `not found` / `manifest unknown` | Tag never pushed, or a typo in the bump | dev |
| `ImagePullBackOff`: `unauthorized` / `denied` | Pull secret or registry access | devops |
| `CrashLoopBackOff` | The app exits. `kubectl logs --previous` | dev |
| `OOMKilled` (in `lastState.terminated.reason`) | Memory limit too low, or a leak | dev (limits in their values), else devops |
| `CreateContainerConfigError` | Missing Secret, ConfigMap or key | check: who owns that config? |
| `Pending` + `FailedScheduling: Insufficient cpu/memory` | Requests too high, or cluster is full | check: compare to similar pods |
| `Pending` + `unbound PersistentVolumeClaim` / `node(s) had untolerated taint` | Storage or scheduling platform | devops |
| `Readiness probe failed` / `Liveness probe failed` | App slow to start, or wrong probe path or port | dev |
| `ProgressDeadlineExceeded` | Pods never became ready. Look at the pod-level reason above | follow the pod reason |
| `exceeded quota` / `forbidden: ... admission webhook` / policy denied (Kyverno, Gatekeeper) | Quota or policy | devops (dev if the policy flags their manifest, e.g. missing resource limits) |

Runtime errors after a clean rollout (5xx, errors in logs, failing smoke
check) are the dev's. Compare with the previous version and suggest
`rollback`.

## 3. Report

```
cause:    <one sentence>
layer:    <jenkins | promotion | argocd sync | argocd health | k8s | runtime>
owner:    dev | devops | unclear
evidence: <links>, and 3-10 quoted log/event lines (secrets redacted)
ruled out:<what you checked that is fine>
next:     <one concrete action>; offer rollback if a prod/staging deploy is degraded
```

## 4. Escalation draft (when owner = devops)

Write it so DevOps can act without asking a single question. Post it only if
the developer says so, to the channel in `tools.escalation`.

```
[deploy blocked] <service> -> <env>: <one-line symptom>
When:      <UTC time first seen>
Doing:     <what the developer was deploying: SHA, build link, PR link>
Failure:   <exact error line(s)>
Where:     <jenkins agent/label | argocd app | cluster/namespace/pod>
Checked:   <what is fine; what you already ruled out>
Need:      <the specific thing you need from DevOps>
Impact:    <blocked env, customer impact yes/no, urgency>
```
