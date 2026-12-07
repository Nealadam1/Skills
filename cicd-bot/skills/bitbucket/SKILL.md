---
name: bitbucket
description: Bitbucket Data Center recipes for the deploy flow (git over SSH at bitbucket:7999, REST over HTTP). Covers commit build statuses (which Jenkins posts), reading files without cloning, opening, inspecting and merging PRs in service and GitOps repos, and listing the commits between versions. Use whenever a deploy, rollback or diagnosis needs Bitbucket data or a PR.
---

# bitbucket

This team runs Bitbucket **Data Center**. It has two endpoints:

- **Git (SSH):** `ssh://git@bitbucket:7999/<PROJECT>/<repo>.git`. Use local
  `git` for clone, branch, commit and push, with the developer's SSH key.
  For the GitOps repo, a shallow clone is enough:
  `git clone --depth 1 -b main ssh://git@bitbucket:7999/PROJ/k8s-config.git`.
- **REST (HTTP):** `$BITBUCKET_URL`, from `tools.bitbucket_url` in
  `deploy-map.yaml`. It is **not** port 7999, which only speaks SSH. If the
  URL is still `unknown`, find it: `curl -sS "$CANDIDATE/status"` returns
  `{"state":"RUNNING"}`. Try `https://bitbucket` first, then
  `http://bitbucket:7990` (the Data Center default). Then ask the developer
  to confirm and record it.

If a Bitbucket MCP tool is connected, you can use it instead. The rules
below still apply.

## Auth

The REST API uses a personal HTTP access token. Never echo it, and never
put it in a URL.

```bash
bb() { curl -sS --fail-with-body -H "Authorization: Bearer $BITBUCKET_TOKEN" -H 'Content-Type: application/json' "$BITBUCKET_URL/rest/api/1.0$1" "${@:2}"; }
```

Errors: `401` means bad or expired token. `403` means the token lacks a
permission. `404` can also mean "no access". Report these and don't work
around them.

## Recipes

`P/R` = project key / repo slug (as in the SSH URL).

| Task | `bb` path |
|---|---|
| Default branch | `GET /projects/P/repos/R/default-branch` (older versions: `/branches/default`) → `.displayId` |
| Resolve branch to SHA | `GET /projects/P/repos/R/branches?filterText=B` → `.values[] \| select(.displayId=="B") \| .latestCommit` |
| **Commit build statuses** | `curl ... "$BITBUCKET_URL/rest/build-status/1.0/commits/SHA"` (deprecated since 7.14 but still served; newest 100) → `.values[] {key,state,url}` |
| Read file at ref | `GET /projects/P/repos/R/raw/PATH?at=REF` |
| Commits between versions | `GET /projects/P/repos/R/commits?since=OLD&until=NEW` |
| Open PR for branch | `GET /projects/P/repos/R/pull-requests?at=refs/heads/B&direction=OUTGOING&state=OPEN` |
| **Create PR** | `POST /projects/P/repos/R/pull-requests` (body below) |
| PR state and approvals | `GET /projects/P/repos/R/pull-requests/ID` → `.state`, `.reviewers[].approved`, `.version` |
| **Can it merge?** | `GET /projects/P/repos/R/pull-requests/ID/merge` → `.canMerge`, `.conflicted`, `.vetoes[].detailedMessage` |
| Files changed in PR | `GET /projects/P/repos/R/pull-requests/ID/changes` |
| Comment on PR | `POST /projects/P/repos/R/pull-requests/ID/comments` `{"text":"..."}` |
| Merge PR | `POST /projects/P/repos/R/pull-requests/ID/merge?version=VERSION` (uses the repo's configured merge strategy) |

Status states are `SUCCESSFUL | FAILED | INPROGRESS`; newer versions add
`CANCELLED` and `UNKNOWN`. A commit is green only when **every** status
key is `SUCCESSFUL`. Zero statuses means "not built yet", not green. The
`url` of a status links straight to the Jenkins build.

Paging: loop while `.isLastPage == false`, passing
`start=.nextPageStart`, and add `limit=100`.

## Create a PR

```bash
jq -n --arg t "$TITLE" --arg d "$DESC" --arg s "refs/heads/$BRANCH" --arg b "refs/heads/$BASE" --arg p "$P" --arg r "$R" \
  '{title:$t, description:$d, fromRef:{id:$s, repository:{slug:$r, project:{key:$p}}}, toRef:{id:$b, repository:{slug:$r, project:{key:$p}}}}' \
  | bb "/projects/$P/repos/$R/pull-requests" -X POST -d @- | jq -r '.links.self[0].href'
```

A GitOps bump PR description contains: the service, env and SHA, the image
digest, the service commits included (`OLD..NEW`, one line each), any
migration warning, and the Jenkins build link. Reviewers should be able to
approve it without opening anything else.

## Rules

- Merge only when the developer asks, and only when `/merge` says
  `canMerge: true`. Never use admin override, never bypass merge checks,
  never change branch permissions or required approvals.
- Never force-push to `main`, release branches or anyone else's branch.
- Name config-repo branches `deploy/<service>-<env>-<short-sha>` or
  `rollback/<service>-<env>-<short-sha>`, so humans can tell which branches
  the bot made.
