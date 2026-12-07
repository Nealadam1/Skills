---
name: kubernetes
description: kubectl recipes for checking and diagnosing deploys without changing cluster state. Covers rollout status, running image digests, pod failure reasons, warning events, logs (including crashed containers), resource usage, which Secret keys exist (never values), smoke checks over port-forward and Argo Rollouts status. Use whenever a deploy, rollback or diagnosis needs to look inside the cluster.
---

# kubernetes

The cluster is for observing. Git (through Argo CD) is for changing things.

## Always name the cluster

```bash
k() { kubectl --context "$CTX" -n "$NS" "$@"; }   # CTX and NS from deploy-map.yaml for the env
kubectl config get-contexts "$CTX" >/dev/null      # fail fast if the context doesn't exist
```

Never run `kubectl config use-context` and never rely on the current
context. The developer's terminal may point at prod.

## Rollout and versions

```bash
k rollout status deploy/NAME --timeout=10m
SEL=$(k get deploy NAME -o jsonpath='{.spec.selector.matchLabels}' | jq -r 'to_entries | map("\(.key)=\(.value)") | join(",")')
k get deploy NAME -o jsonpath='{.status.readyReplicas}/{.spec.replicas} ready, gen {.status.observedGeneration}/{.metadata.generation}{"\n"}'
k get rs -l "$SEL" -o wide                          # old ReplicaSets should scale to 0
k get pods -l "$SEL" -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.status.phase}{"\t"}{.status.containerStatuses[*].imageID}{"\t"}restarts={.status.containerStatuses[*].restartCount}{"\n"}{end}'
```

`imageID` contains the digest that is really running. Tags can be reused,
digests can't, so compare digests.

## Why is a pod unhappy?

```bash
k get pods -l "$SEL"                                  # STATUS column: CrashLoopBackOff, ImagePullBackOff, Pending...
k describe pod POD | sed -n '/^Events:/,$p'           # the reason is almost always here
k get pod POD -o jsonpath='{range .status.containerStatuses[*]}{.name}: waiting={.state.waiting.reason} lastExit={.lastState.terminated.reason}/{.lastState.terminated.exitCode} restarts={.restartCount}{"\n"}{end}'
k get events --field-selector type=Warning --sort-by=.lastTimestamp | tail -30
k logs POD -c CONTAINER --previous --tail=100         # the crash itself, for CrashLoopBackOff
k logs deploy/NAME --all-containers --since=15m --tail=200
k top pod -l "$SEL"                                   # needs metrics-server
```

Init containers show up under `.status.initContainerStatuses`. A pod stuck
in `Init:` means you should read those logs (`-c <init-name>`).

Missing config (`CreateContainerConfigError`): check which keys exist
without reading any values.
```bash
k get secret NAME -o jsonpath='{.data}' | jq 'keys'
k get configmap NAME -o jsonpath='{.data}' | jq 'keys'
```

Take the symptom-to-owner table from `diagnose-deploy`.

## Smoke check without an ingress

```bash
k port-forward svc/NAME 18080:PORT >/dev/null 2>&1 & PF=$!; sleep 2
curl -fsS -m 5 localhost:18080/healthz; kill $PF
```

## Argo Rollouts (if the workload is a `Rollout`)

```bash
kubectl argo rollouts get rollout NAME --context "$CTX" -n "$NS"     # if the plugin is installed
k get rollout NAME -o jsonpath='{.status.phase} {.status.message}{"\n"}'
```
Promoting or aborting a canary changes the release. Only do it when the
developer explicitly says so, and confirm per tier.

## Changing things

Find out first whether Argo CD manages the object. Check the
`argocd.argoproj.io/tracking-id` annotation or the
`app.kubernetes.io/instance` label (see `deploy-map`).

| Command | Rule |
|---|---|
| `get`, `describe`, `logs`, `top`, `events`, `auth can-i`, `port-forward` | Fine |
| `delete pod` (one stuck pod; its controller replaces it) | Dev: fine if the developer asked. Staging/prod: confirm |
| `exec`, `debug`, `cp` | Dev: fine. Staging/prod: explicit yes, read-only commands only |
| `rollout restart` | Use `argocd app actions run ... restart` instead (see `argocd`) |
| `apply`, `edit`, `patch`, `set`, `scale`, `rollout undo`, `delete <workload or config>`, `label`/`annotate` on managed objects | **Never** on Argo CD-managed objects. Change Git instead |
| Namespaces, RBAC, CRDs, quotas, network policies, nodes, anything cluster-scoped | Never. DevOps lane |
| `get secret -o yaml`, `base64 -d` on secret data | Never. Use keys only |
