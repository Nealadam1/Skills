---
name: deploy-map
description: Find out and record how a service actually reaches Kubernetes in this team's existing setup. That means its Bitbucket repo, Jenkins jobs, image registry, GitOps repo and path, Argo CD app, cluster context, namespace and promotion method for each environment. Use on first contact with a service or environment, when deploy-map.yaml is missing an entry, or when a deploy step does not match what the map says. Read-only.
---

# deploy-map

`deploy-map.yaml` in the workspace root is your model of the existing
delivery setup. Every other skill reads it. This skill fills it in by reading
the real systems. It never changes them.

Rule: write `unknown` rather than guess. A wrong map entry is worse than a
question.

## 1. Tool access

Check each tool once. Never print token values.

```bash
curl -sS -o /dev/null -w '%{http_code}\n' -u "$JENKINS_USER:$JENKINS_TOKEN" "$JENKINS_URL/whoAmI/api/json"   # expect 200
argocd account get-user-info                                  # shows "Logged In: true"
kubectl config get-contexts -o name
```

For Bitbucket, check `git ls-remote ssh://git@bitbucket:7999/<PROJECT>/<repo>.git HEAD`
for git access. Then find the REST base URL as the `bitbucket` skill
describes (it is not port 7999). Jenkins lives at `jen.rnd.internal`: use
`https://` unless only `http://` answers, and record which one worked.

A certificate error on an internal host means the company CA is missing.
Ask for the CA bundle path and set `CURL_CA_BUNDLE`. Never fall back to
`-k` or `--insecure`. Record which tools work. If one fails, say so and map
what you can with the rest.

## 2. Service repo: what does the pipeline do?

Read the `Jenkinsfile` (from a local clone, or raw through the `bitbucket`
skill). Find:

| Look for | Tells you |
|---|---|
| `@Library('...')` | Shared library owned by DevOps. The real steps live there, so read the step names and don't assume what they do |
| `docker build/push`, `kaniko`, `buildah`, `jib`, `buildImage(...)` | The image repo and **tag scheme** (git SHA, semver, build number) |
| `parameters { ... }` | The deploy job inputs (`ENV`, `IMAGE_TAG`, ...) |
| `when { branch 'main' }` or `buildingTag()` | Which branches or tags deploy where |
| `input message:` | Manual approval gates and who may approve them (`submitter`) |
| `git commit` / `yq` / `kustomize edit set image` / `sed` on another repo | **GitOps write-back**: Jenkins bumps the tag in a config repo |
| `argocd app sync` / `argocd app wait` | Jenkins drives Argo CD directly |
| `helm upgrade` / `kubectl apply` | Direct deploy, with no Argo CD for this path |
| `bitbucketStatusNotify`, `notifyBitbucket` | Jenkins posts commit statuses, so Bitbucket checks reflect Jenkins |

Also note where the built **digest** is printed or archived (a log line, a
build artifact, or the build description). The `deploy` skill uses it for
verification.

Check for DB migration directories (`db/migrations`, `flyway`, `liquibase`,
`alembic`, `prisma/migrations`) and record the path.

## 3. Jenkins jobs

```bash
# Multibranch root: list branch jobs (displayName is the raw branch name)
curl -sS -u "$JENKINS_USER:$JENKINS_TOKEN" "$JOB_URL/api/json?tree=_class,jobs[name,displayName,url]" | jq .
# Recent builds on main: what triggers them, and which commit each one built
curl -sS -u "$JENKINS_USER:$JENKINS_TOKEN" "$JOB_URL/job/main/api/json?tree=builds[number,result,url,actions[causes[shortDescription],lastBuiltRevision[SHA1]]]{0,5}" | jq .
```

Search for a separate deploy or promote job:
`$JENKINS_URL/api/json?tree=jobs[name,url,jobs[name,url]]`. Look for names
containing the service plus `deploy`, `promote` or `release`. Read its
parameters with `$DEPLOY_JOB/api/json?tree=property[parameterDefinitions[name,defaultParameterValue[value],choices]]`.

## 4. Argo CD

```bash
# Apps whose source points at this service's config (single-source and multi-source apps)
argocd app list -o json | jq -r --arg s "$SERVICE" '.[]
  | select([.spec.source, .spec.sources[]?] | map(select(.) | "\(.repoURL) \(.path) \(.chart)") | join(" ") | test($s))
  | [.metadata.name, (.spec.destination.name // .spec.destination.server), .spec.destination.namespace, (.spec.syncPolicy.automated != null)] | @tsv'
# columns: app, cluster, namespace, auto-sync
```

For each app, record:
- **Name**. With apps in any namespace, this is `namespace/app`.
- **Destination** cluster and namespace. Map the cluster to a kube context:
  `argocd cluster list` gives the server URLs, and
  `kubectl config view -o jsonpath='{range .contexts[*]}{.name}{"\t"}{.context.cluster}{"\n"}{end}'`
  joined with `kubectl config view -o jsonpath='{range .clusters[*]}{.name}{"\t"}{.cluster.server}{"\n"}{end}'`
  maps contexts to the same URLs.
- **Auto-sync** on or off, plus `selfHeal` and `prune`. With auto-sync on,
  merging to Git *is* the deploy.
- **Image Updater**: `argocd-image-updater.argoproj.io/*` annotations on the
  app mean tags are bumped for you. Pushing the image is the deploy.
- **Generated by an ApplicationSet** (`metadata.ownerReferences`): the app
  spec belongs to DevOps entirely.

Not sure which app owns a running workload? Look at the workload itself.
```bash
kubectl --context "$CTX" -n "$NS" get deploy "$NAME" -o jsonpath='{.metadata.annotations.argocd\.argoproj\.io/tracking-id}{"\n"}{.metadata.labels.app\.kubernetes\.io/instance}{"\n"}'
```
Argo CD 3.x tracks resources with the annotation (`<app>:<group>/<kind>:<ns>/<name>`).
Older setups use the label.

## 5. GitOps repo

Open the app's `repoURL` and `path` at `targetRevision`. Find the exact field
that pins the image:
- Kustomize: `images: [{name, newTag | digest}]` in the overlay's `kustomization.yaml`
- Helm: `image.tag` (or similar) in `values-<env>.yaml`
- Plain YAML: `spec.template.spec.containers[].image`

Then look at the config repo's history for this file. Who changed it last,
and how? Jenkins bot commits mean write-back. Merged PRs from developers mean
`gitops-pr`. Commits from the image updater mean `image-updater`. Also check
the branch protection on the config repo: does it need a PR, how many
approvals, which merge checks?

## 6. Permissions

```bash
kubectl --context "$CTX" -n "$NS" auth can-i --list | head -40
argocd account can-i sync applications "$PROJECT/$APP"
```

## 7. Write the map and confirm it

Merge your findings into `deploy-map.yaml`. Use
[deploy-map.example.yaml](deploy-map.example.yaml) for the shape, and keep
any existing entries. Then show the developer a short summary per
environment:

```
checkout-api -> dev:  merge to main -> Jenkins builds <sha> -> Jenkins commits tag to k8s-config -> Argo CD auto-sync (checkout-api-dev, ns checkout, ctx dev-eu)
checkout-api -> prod: gitops-pr on k8s-config apps/checkout-api/overlays/prod (2 approvals) -> manual Argo CD sync? unknown
```

List every `unknown` and ask about it. Also ask about freeze windows and
deploy hours, and where DevOps escalations go (channel, queue or on-call).
None of these can be discovered from the tools.
