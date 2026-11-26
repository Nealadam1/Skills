---
name: deslop
description: Behavior-preserving cleanup of slop left by heavy AI-assisted coding - noise comments, defensive over-engineering, duplicated helpers, dead code, agent-written docs. Audits first, waits for approval, then removes in small revertable commits.
argument-hint: "[path to module or package]"
disable-model-invocation: true
---

# Deslop

Scope: $ARGUMENTS
If no path was given, ask which module or package to start with. On a large
repo, never run this over everything at once.

You are doing a behavior-preserving cleanup of this scope. Much of it was
written with heavy AI assistance and has accumulated slop: noise comments,
defensive over-engineering, duplicated helpers, dead code, and agent-generated
docs. Remove it. Do not refactor, restyle, or add features.

## Ground rules

- Behavior must not change. If a cleanup would change behavior (including
  "fixing" a swallowed error), don't do it. List it under "Needs human decision".
- Work on a new branch `cleanup/ai-slop-<scope>`. One commit per category,
  so each can be reverted on its own.
- Run tests, linter and type checker before starting and after every commit.
  Record the baseline. Failures that already existed don't count against you.
  If a commit makes anything new fail, fix it or revert it.
- Touch only the lines you are cleaning. No reformatting, renaming or
  reordering of unrelated code.
- Add no new comments, docs, files, abstractions or dependencies. The diff
  should be almost entirely deletions.
- Before deleting anything as "unused", grep the whole repo, not just the
  scope, including config, routes, templates, DI/container bindings,
  string-based lookups, reflection, CLI entry points, migrations and tests.
  Static analysis misses framework magic. If unsure, flag it instead of deleting.
- Public surface (exported package API, HTTP endpoints, CLI flags, DB schema,
  env vars) is flag-only. Never delete it.

## What counts as slop

### Comments

Delete:
- Comments that restate the code (`// increment counter`)
- Changelog comments: `// Added X`, `// Updated to fix Y`, `// NEW:`, `// FIX:`
- Conversation residue: "as requested", "now properly handles", "this ensures that"
- Docstrings that only repeat the name and parameter types
- Section banners and decorative dividers
- Emoji in comments and log messages
- Commented-out code

Keep: comments that explain WHY, invariants, non-obvious constraints,
workarounds with issue links, security/perf reasoning, license headers,
and tool directives.

### Defensive over-engineering

- try/catch that only logs and rethrows, or catches broadly and swallows
- Null checks on values the types or callers already guarantee
- Fallbacks that hide bugs (`?? ''`, `or {}`, `|| 0` on required data)
- The same validation repeated at every layer
- Retries, timeouts or flags nobody configures
- `any`, `as unknown as`, `@ts-ignore`, `# type: ignore`, blanket
  `eslint-disable`. Remove only if it still typechecks without them,
  otherwise list them.

### Redundancy

- Duplicate or near-duplicate helpers: keep the best-placed one, repoint
  callers, delete the rest
- Re-implementations of stdlib or of utilities already in this repo
- Multiple wrappers around the same client/config/logger
- Duplicate types, DTOs, interfaces, constants

### Dead code and leftovers

- Unused functions, exports, files, dependencies
- `_v2` / `_new` / `_old` / `_backup` files and whichever version nothing calls
- "Backward compatibility" paths with no callers
- Leftover debug prints and chatty "Successfully did X" logs
- Agent-generated markdown (IMPLEMENTATION_SUMMARY.md, FIX_NOTES.md,
  *_V2.md, etc.). List these, don't delete them.

### Needless abstraction

Single-implementation interfaces with no test double, factories for one
class, pass-through wrappers, config options never set. Collapse only when
it clearly reduces code. Flag the rest.

### Test slop

Tests that only assert mocks return what the test fed them, `assert True`,
duplicate cases, unexplained skips. NEVER weaken or delete a test to make
something pass. List suspicious tests, e.g. expected values that look
copied from the output.

## Process

1. **Baseline.** Create the branch, run all checks, record the results.
2. **Hot spots.** Rank files in scope by AI-era churn:

   ```bash
   git log --since="6 months ago" --grep="Co-Authored-By: Claude" \
     --name-only --format="" -- <scope> | grep . | sort | uniq -c | sort -rn | head -50
   ```

   Drop `--grep` if commits don't carry that trailer. Run whichever tools fit
   the stack through npx/uvx/go run, without adding them to the project:
   knip (TS/JS), vulture (Python), deadcode or staticcheck (Go),
   phpstan (PHP), jscpd (duplication, any language). Treat their output
   as leads, not truth.
3. **Audit, with no edits yet.** If the scope is large, use subagents to audit
   subdirectories in parallel. Report in chat, not as a file in the repo:
   findings by category with file:line, a one-line reason, and risk
   (low/med/high). Also give an estimate of removable lines and the
   "Needs human decision" list. Then STOP and wait for the user's go-ahead.
4. **Execute, lowest risk first:** comments → debug logs → dead code →
   duplicates → defensive code → abstractions. Commit and re-run checks
   after each step.
5. **Final report:** commits made, net lines removed per category, what you
   skipped and why, and the "Needs human decision" list.
