# cicd-bot

A deploy assistant for a developer working on top of an existing Bitbucket,
Jenkins, Argo CD and Kubernetes setup. It drives the pipelines DevOps built.
It does not replace DevOps or change their setup.

```
SOUL.md                      identity, lanes (developer vs DevOps), confirmation rules, report format
skills/
  deploy-map/                learn how each service really ships; writes deploy-map.yaml (read-only)
  deploy/                    preflight -> confirm -> promote -> watch -> verify digest -> report
  rollback/                  back to last known-good via Git or Jenkins, without drift
  diagnose-deploy/           find the failing layer, name the owner, draft the DevOps escalation
  bitbucket/                 Data Center: git over SSH :7999, REST for statuses, PRs, merge checks
  jenkins/                   REST recipes + scripts/jenkins-build.sh (trigger/follow, log to file)
  argocd/                    read, diff, refresh, sync, wait; the commands that belong to DevOps
  kubernetes/                read-only kubectl: rollout, digests, pod failures, events, logs
tests/test_jenkins_build.py  runs jenkins-build.sh against a fake Jenkins
```

Skills use the [Agent Skills](https://agentskills.io) format (`SKILL.md`
with `name` and `description`), so they load in OpenClaw, Claude Code and
other compatible agents.

## Install

- **OpenClaw:** copy `SOUL.md` into your workspace (`~/.openclaw/workspace/SOUL.md`) and `skills/*` into `~/.openclaw/workspace/skills/`.
- **Claude Code:** copy `skills/*` into `~/.claude/skills/`, and add `@path/to/SOUL.md` to the `CLAUDE.md` of the folder you run the bot from.

Bitbucket and Jenkins are internal hosts, so run the bot on a machine
inside the rnd network or on the VPN.

Tools on PATH: `git`, `curl` (7.76+), `jq`, `argocd`, `kubectl`. Optional:
`yq`, `crane` or `skopeo` (to look up digests), `kubectl-argo-rollouts`.

## Credentials

| Variable | Value |
|---|---|
| `JENKINS_URL`, `JENKINS_USER`, `JENKINS_TOKEN` | `https://jen.rnd.internal`, your Jenkins user and an API token (user menu, Security) |
| `BITBUCKET_URL`, `BITBUCKET_TOKEN` | Bitbucket's **HTTP** base URL (not `bitbucket:7999`, which is SSH only; the Data Center default is `http://bitbucket:7990`) and a personal HTTP access token with project read and repository write |
| SSH key | Registered in Bitbucket, so `git clone ssh://git@bitbucket:7999/...` works |
| `CURL_CA_BUNDLE` | Only if `curl https://jen.rnd.internal` fails with a certificate error: the path to your company CA bundle |
| `ARGOCD_SERVER`, `ARGOCD_AUTH_TOKEN` | Or run `argocd login --sso` once. Set `ARGOCD_OPTS=--grpc-web` if your ingress needs it |
| kubeconfig | One context per cluster, named in `deploy-map.yaml` |

SOUL.md keeps the bot in its lane, but a prompt is not access control. Ask
DevOps for tokens that only allow what the bot should do: an Argo CD
account that can only `get` and `sync` your apps, read-only Kubernetes
access to your namespaces, and repo-scoped Bitbucket tokens. Then a mistake
gets a 403 instead of reaching prod.

## First run

Ask the bot to "map checkout-api" (use your own service name). It reads
your Jenkinsfile, Jenkins jobs, Argo CD apps and GitOps repo, writes
`deploy-map.yaml` (see `skills/deploy-map/deploy-map.example.yaml`), and
asks you about anything it couldn't find out, such as freeze windows and
where escalations go. After that, "deploy my change to dev" works end to end.

## Test

```bash
python3 cicd-bot/tests/test_jenkins_build.py
```
