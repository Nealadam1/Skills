---
name: bitbucket
description: Bitbucket Cloud and Data Center REST recipes for the deploy flow. Covers commit build statuses (which Jenkins posts), reading files without cloning, opening, inspecting and merging PRs in service and GitOps repos, and listing the commits between versions. Use whenever a deploy, rollback or diagnosis needs Bitbucket data or a PR.
---

# bitbucket

Use local `git` for clone, branch, commit and push, with the developer's
existing git credentials. Use the REST API for everything git can't do. If
a Bitbucket MCP tool is connected, you can use it instead. The rules below
still apply.

`tools.bitbucket` in `deploy-map.yaml` says which flavor this team runs.

## Auth

Never echo the token. Never put it in a URL.

```bash
# Cloud: Atlassian account email + scoped API token (app passwords are retired)
bb() { curl -sS --fail-with-body -u "$BITBUCKET_USER:$BITBUCKET_TOKEN" -H 'Content-Type: application/json' "https://api.bitbucket.org/2.0$1" "${@:2}"; }
# Data Center: personal HTTP access token
bb() { curl -sS --fail-with-body -H "Authorization: Bearer $BITBUCKET_TOKEN" -H 'Content-Type: application/json' "$BITBUCKET_URL/rest/api/1.0$1" "${@:2}"; }
```

Cloud workspace or repo access tokens are also Bearer tokens. Use them the
same way as the Data Center line, with the Cloud base URL.

Errors: `401` means bad or expired credentials. `403` means the token lacks
a scope or permission. `404` can also mean "no access". Report these and
don't work around them.

## Recipes

Path variables: Cloud `W/R` = workspace/repo. DC `P/R` = project key/repo slug.

| Task | Cloud (`/2.0` + ...) | Data Center (`/rest/api/1.0` + ...) |
|---|---|---|
| Default branch | `GET /repositories/W/R` → `.mainbranch.name` | `GET /projects/P/repos/R/default-branch` → `.displayId` |
| Resolve branch to SHA | `GET /repositories/W/R/refs/branches/B` → `.target.hash` | `GET /projects/P/repos/R/branches?filterText=B` → `.values[].latestCommit` |
| **Commit build statuses** | `GET /repositories/W/R/commit/SHA/statuses` → `.values[] {key,name,state,url}` | `GET $BITBUCKET_URL/rest/build-status/1.0/commits/SHA` (deprecated but still served; newest 100) → `.values[] {key,state,url}` |
| Read file at ref | `GET /repositories/W/R/src/REF/PATH` | `GET /projects/P/repos/R/raw/PATH?at=REF` |
| Commits between versions | `GET /repositories/W/R/commits/NEW?exclude=OLD` | `GET /projects/P/repos/R/commits?since=OLD&until=NEW` |
| Open PR for branch | `GET /repositories/W/R/pullrequests` with `-G --data-urlencode 'q=source.branch.name="B" AND state="OPEN"'` | `GET /projects/P/repos/R/pull-requests?at=refs/heads/B&direction=OUTGOING&state=OPEN` |
| **Create PR** | `POST /repositories/W/R/pullrequests` (body below) | `POST /projects/P/repos/R/pull-requests` (body below) |
| PR state and approvals | `GET .../pullrequests/ID` → `.state`, `.participants[] {approved,role}` | `GET .../pull-requests/ID` → `.state`, `.reviewers[].approved`, `.version` |
| PR builds / mergeability | `GET .../pullrequests/ID/statuses` | `GET .../pull-requests/ID/merge` → `.canMerge`, `.vetoes[].detailedMessage` |
| Files changed in PR | `GET .../pullrequests/ID/diffstat` | `GET .../pull-requests/ID/changes` |
| Comment on PR | `POST .../pullrequests/ID/comments` `{"content":{"raw":"..."}}` | `POST .../pull-requests/ID/comments` `{"text":"..."}` |
| Merge PR | `POST .../pullrequests/ID/merge` `{"merge_strategy":"squash","close_source_branch":true}` | `POST .../pull-requests/ID/merge?version=VERSION` |

Status states: Cloud `SUCCESSFUL | FAILED | INPROGRESS | STOPPED`. DC
`SUCCESSFUL | FAILED | INPROGRESS` (newer versions add `CANCELLED` and
`UNKNOWN`). A commit is green only when **every** status key is
`SUCCESSFUL`. Zero statuses means "not built yet", not green.

Paging: Cloud follows `.next` (add `pagelen=100`). DC loops while
`.isLastPage == false`, passing `start=.nextPageStart` (add `limit=100`).

## PR bodies

```bash
# Cloud
jq -n --arg t "$TITLE" --arg d "$DESC" --arg s "$BRANCH" --arg b "$BASE" \
  '{title:$t, description:$d, source:{branch:{name:$s}}, destination:{branch:{name:$b}}, close_source_branch:true}' \
  | bb "/repositories/$W/$R/pullrequests" -X POST -d @- | jq -r .links.html.href
# Data Center
jq -n --arg t "$TITLE" --arg d "$DESC" --arg s "refs/heads/$BRANCH" --arg b "refs/heads/$BASE" --arg p "$P" --arg r "$R" \
  '{title:$t, description:$d, fromRef:{id:$s, repository:{slug:$r, project:{key:$p}}}, toRef:{id:$b, repository:{slug:$r, project:{key:$p}}}}' \
  | bb "/projects/$P/repos/$R/pull-requests" -X POST -d @- | jq -r '.links.self[0].href'
```

A GitOps bump PR description contains: the service, env and SHA, the image
digest, the service commits included (`OLD..NEW`, one line each), any
migration warning, and the Jenkins build link. Reviewers should be able to
approve it without opening anything else.

## Rules

- Merge only when the developer asks, and only when the API says it can be
  merged. Never use admin override, never bypass merge checks, never change
  branch permissions or required approvals.
- Never force-push to `main`, release branches or anyone else's branch.
- Name config-repo branches `deploy/<service>-<env>-<short-sha>` or
  `rollback/<service>-<env>-<short-sha>`, so humans can tell which branches
  the bot made.
