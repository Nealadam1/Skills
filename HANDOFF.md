# HANDOFF: Baymax Studio, unattended overnight build

You are building **Baymax Studio** in this repository, starting from an empty repo. You will work unattended for about 8–10 hours, and nobody will answer questions until morning.

**Names:**
- Repository and crate prefix: `baymax-studio` and `baymax-*`.
- GUI binary: `baymax-studio`.
- CLI binary: `bmstudio`.

Do not name anything `bm`. That is an existing tool on this machine.

**Sources of truth**

- `SPEC.md` says *what* to build and defines the contracts.
- This file says *how* to work and *in what order*.

If the two conflict on a **[BINDING]** item, SPEC.md wins. On process or ordering, this file wins.

**Target for the morning:** the MVP workflow in SPEC §16 works end to end headlessly through `tests/mvp_e2e.rs` with the mock model. The GPUI shell is as complete as time allows. Everything is committed, and `PROGRESS.md` gives an honest account.

---

## 1. Operating Rules

1. **Never stop to ask.** Make the decision, record it in `docs/DECISIONS.md` (`D-###`, context, decision, alternatives, revisit-if), and keep going.
2. **Never declare done early.** After milestones M0–M10, work through the Stretch list (§5) and then the Hardening list (§6). Set `STATUS: COMPLETE` in PROGRESS.md only when every item is either done or logged as blocked.
3. **Keep the branch green.** Commit after each passing step, and only when `scripts/check.sh` passes. Never commit red code, never rewrite history, never force-push. Message format: `feat(M3): dist build with catalog`.
4. **Stuck protocol.** After 3 failed approaches, or about 45 minutes on one problem:
   - Stub it behind its interface.
   - Mark the stub `// BLOCKED(B-###): <reason>`.
   - Log it in `docs/BLOCKERS.md` with what you tried, the exact errors, and a suggested next step.
   - Move on.
5. **Memory across context resets.** PROGRESS.md, DECISIONS.md and BLOCKERS.md are your memory. After any restart or compaction:
   1. Re-read this file.
   2. Re-read PROGRESS.md.
   3. Run `git log --oneline -20`.
   4. Continue from the first unchecked item.
6. **Time.** In M0, write the start time from `date -u` into PROGRESS.md. Log the elapsed time when each milestone ends. If more than 6 hours have passed and M9 (GUI) has not started, do M9 next, right after the current milestone.
7. **Tests are the spec.** Never delete or weaken a test to make it pass. Add `#[ignore]` only together with a BLOCKERS entry.
8. **Model access.**
   - The test suite (`scripts/check.sh`, `mvp_e2e.rs`) uses only `MockProvider`. It must pass with no network and no token.
   - Real model calls happen only through `--live` CLI runs and the `scripts/live-*.sh` scripts, at the milestones that call for them: M0, M6, M8 and Stretch 6.
   - Run at most 20 live operations per hour.
   - Log every live run in PROGRESS.md: what ran, which model, and the outcome.
   - The token rules in §2.1 always apply.
9. **Network.** Use crates.io and GitHub for dependencies only. You may install the system packages listed in §2. If anything else is missing, log a blocker and continue.
10. **Dependencies.** Use only crates listed in SPEC §14. Each new crate needs a DECISIONS entry. Pin exact versions in `[workspace.dependencies]`. Do not run `cargo update` in the middle of the run without a logged reason.
11. **Code rules:**
    - `thiserror` in libraries and `anyhow` only in binaries.
    - No `unwrap` or `expect` outside tests, except with a `// invariant:` comment.
    - No `unsafe`.
    - Use `tracing` for logs; `println!` only for CLI output.
    - Every public item gets a one-line doc comment.
12. **Keep it small.** Write the smallest implementation that meets the contract and passes the tests. Add no abstractions beyond the traits SPEC names (`Provider`, `PreviewHost`, `Exporter`). Mark deliberate shortcuts with `// shortcut: <limit>, <when to upgrade>`.

---

## 2. Environment

- `rust-toolchain.toml` sets `channel = "stable"` and the components `rustfmt` and `clippy`.
- **Linux (Debian/Ubuntu), packages needed for GPUI.** Best-effort list; if the linker names another missing library, install it too:

  ```bash
  sudo apt-get install -y build-essential clang pkg-config cmake libssl-dev \
    libxkbcommon-dev libxkbcommon-x11-dev libwayland-dev libx11-xcb-dev libxcb1-dev \
    libfontconfig-dev libfreetype-dev libvulkan1 mesa-vulkan-drivers libzstd-dev
  ```

- **macOS:** Xcode with its command line tools, plus `sudo xcode-select -s /Applications/Xcode.app`.
- **Optional:** Chromium or Chrome for the headless browser test in M7. Detect it with `which chromium chromium-browser google-chrome`. If none is found, skip that test and do not fail.
- **No display** (`$DISPLAY` and `$WAYLAND_DISPLAY` unset): the GUI must still **build**, and launching it is skipped. Note this in PROGRESS.md.

### 2.1 Model Gateway and Token

A LiteLLM gateway already runs for this machine. Find it. Do not install or configure a gateway.

**Token rules (security-critical).** `bm token --print` prints a bearer token that is valid for 16 hours.

- The token must never appear in your output, a file, a log, a commit, PROGRESS.md or a fixture.
- Never run `bm token --print` on its own. Use it only in two ways:
  - `bm token --print >/dev/null`, to check that it works.
  - Inside `$(…)` within a single command.
- In any command that holds the token, never run `env`, `printenv` without a variable name, `set -x`, or `curl -v`.
- The app gets its token by itself through `api_key_command = "bm token --print"` (SPEC §4.3). Live runs therefore never need the token in your shell.
- If `bm token --print` fails, for example because a login is needed: log a blocker, skip the live steps, and continue on the mock path. Never attempt an interactive login.

**Discovery (M0).** Try these in order and stop at the first that works:

1. `$BAYMAX_BASE_URL`, if set.
2. `bm --help` and the help text of its subcommands, looking for an endpoint or URL.
3. Specific environment variables only: `printenv LITELLM_BASE_URL`, `printenv OPENAI_BASE_URL`, `printenv OPENAI_API_BASE`.
4. A local proxy:
   - `curl -s -o /dev/null -w '%{http_code}\n' http://localhost:4000/health/liveliness` returns `200`.
   - `docker ps --format '{{.Names}} {{.Ports}}' | grep -i litellm` shows a container.

Then confirm the URL and list the models. `BASE_URL` includes `/v1`:

```bash
# Fetch a token inside $(…) so it never prints, call the OpenAI-style models endpoint,
# and print only the model IDs.
curl -s -H "Authorization: Bearer $(bm token --print)" "$BASE_URL/models" | jq -r '.data[].id'
```

Record in PROGRESS.md the base URL, how you found it, the model IDs and the chosen model. Never record the token.

**Model.**
- Use `$BAYMAX_MODEL` if it is set and not empty.
- Otherwise, pick a current mid- to high-tier model from the list that is known for reliable tool calling, and log the choice in DECISIONS.md.

---

## 3. Repository Layout

```
baymax-studio/
├── SPEC.md  HANDOFF.md  PROGRESS.md  README.md
├── docs/DECISIONS.md  docs/BLOCKERS.md
├── rust-toolchain.toml
├── Cargo.toml                    # workspace
├── scripts/check.sh  scripts/check-app.sh  scripts/e2e.sh
├── fixtures/
│   ├── ds/acme/                  # hand-written design system (button, card, input); no AI involved
│   ├── validate/<rule-code>/{bad,good}/
│   ├── mock/*.json               # MockProvider scripts
│   └── sse/*.txt                 # raw SSE streams for parser tests
└── crates/                       # SPEC §4.1 (MVP test: crates/baymax-engine/tests/mvp_e2e.rs)
    ├── baymax-core   baymax-ds   baymax-validate   baymax-ai
    ├── baymax-preview   baymax-engine   baymax-cli   baymax-app
```

`scripts/check.sh` (the GUI crate is checked separately, so a GUI build problem never blocks the engine):

```bash
#!/usr/bin/env bash
set -euo pipefail                                               # stop on the first failure
cargo fmt --all -- --check                                      # formatting
cargo clippy --workspace --exclude baymax-app --all-targets -- -D warnings  # lints are errors
cargo test --workspace --exclude baymax-app                    # all engine tests
# Secret scan: fail if a tracked file contains a JWT-like or sk- style token.
# This uses if/exit on purpose, because `set -e` ignores a command negated with `!`.
if git grep -nIE 'eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}|sk-[A-Za-z0-9_-]{20,}'; then
  echo "token-like string is tracked; remove it" >&2; exit 1
fi
```

`scripts/check-app.sh` runs `cargo clippy -p baymax-app -- -D warnings`, followed by `cargo build -p baymax-app`.

---

## 4. Milestones

For each milestone: build it, write the listed tests, make `scripts/check.sh` pass, commit, and tick the box in PROGRESS.md with the elapsed time and the CLI command that demonstrates the result.

### M0: Bootstrap (≤ 45 min)

- Workspace, toolchain file, scripts, and skeletons of PROGRESS.md (template in §7), DECISIONS.md, BLOCKERS.md and README.md.
- **GPUI build spike.** `baymax-app` opens a window titled "Baymax Studio" with a gpui-component `Root` and one label.
  - Copy the exact GPUI dependency lines from the **gpui-component v0.7.0 examples** (SPEC §4.2). Do not guess the crate names.
  - `cargo build -p baymax-app` must succeed.
  - If it still fails after the stuck protocol, log a blocker and continue with M1. **The engine must never wait on the GUI.**
- **Gateway discovery** (§2.1):
  1. Find the base URL.
  2. Check that `bm token --print >/dev/null` succeeds.
  3. List the models and choose one.
  4. Record everything except the token in PROGRESS.md.

  A failure here blocks only the live steps.
- **Done when:** `scripts/check.sh` passes, and both the `baymax-app` build result and the gateway details are recorded.

### M1: Storage Core (`baymax-core`)

- `RelPath` newtype. It rejects `..`, absolute paths, backslashes, NUL, empty segments, and anything under `.baymax/`.
- Root registry (path ↔ `RootId`) and containment checks that follow symlinks.
- Atomic write: temporary file, fsync, rename, directory fsync.
- Content-addressed store; append and read for `revisions.jsonl`.
- Changeset staging persisted under `.baymax/staging/<id>/`.
- Commit protocol with journal and startup recovery (SPEC §6.4). Restore a revision.
- SQLite index with migrations via `PRAGMA user_version`; `rebuild_from_disk()`.
- **Tests:**
  - Path traversal table: at least 12 cases.
  - Commit happy path.
  - **Conflict:** change the file on disk after the base is captured, then commit. Expect `Conflict`, and the disk must be unchanged.
  - **Crash:** write a journal, perform half of the renames, then run recovery. The final state must equal the full commit.
  - Restore round trip.
  - An index rebuilt from disk equals the incrementally maintained index.
- **CLI:** `bmstudio project init <dir>`, `bmstudio revisions <dir>`, `bmstudio restore <dir> <rev>`, `bmstudio index rebuild`.

### M2: Tokens (`baymax-ds`)

- DTCG parsing. Accept shorthand and canonical values on input; always write canonical values.
- Alias resolution with cycle detection, theme overlays, CSS emission (SPEC §5.3), WCAG contrast.
- **Tests:**
  - `insta` golden file of `tokens.css` for `fixtures/ds/acme`.
  - Cycle, dangling alias and name collision.
  - Shorthand normalization (`"#315EFB"` and `"16px"` to canonical form).
  - Contrast: `#000` on `#fff` is 21.0, and `#777` on `#fff` is 4.48 (±0.01).
- **CLI:** `bmstudio ds tokens <dir> --css`.

### M3: Design System Engine (`baymax-ds`)

- Manifest reading and writing; `ds new` skeleton.
- Component storage and metadata; class registry.
- `dist/` build: `tokens.css`, a minimal base reset, and component CSS in a stable order; `ds.js` with the `window.DesignSystem.register` runtime and a `MutationObserver`.
- `catalog.json` with the size cap.
- Dependency graph extraction (SPEC §9.3) and an impact query.
- **Tests:**
  - Golden file of `dist/ds.css`.
  - Catalog stays under the cap, and snippets are dropped first.
  - Edge list for `fixtures/ds/acme`.
  - Impact of a token used by the button includes the button.
  - Renaming a component folder still resolves the component by `id`.
- **CLI:** `bmstudio ds new|build|catalog|graph`, `bmstudio ds impact --token <path>`.

### M4: Validation and Stamper (`baymax-validate`)

- Every rule in SPEC §6.5. Each rule has a fixture pair `fixtures/validate/<code>/{bad,good}`, and a table-driven test checks that the rule fires on `bad` and not on `good`.
- **Stamper** (`lol_html`).
  - Test: it is idempotent, so stamping twice equals stamping once.
  - Test: the only bytes it changes are inserted `data-ai-id` attributes.
  - Test: existing IDs are preserved.
- JSON output that follows the diagnostic shape in SPEC §6.5.
- **CLI:** `bmstudio validate <root> [--json]`.

### M5: Changeset Operations (`baymax-core` + `baymax-engine`)

- `file_write`, `file_edit`, `element_replace`, `ds_set_tokens` and `ds_upsert_component`, all following SPEC §6.4.
- Each operation returns diagnostics for the staged state.
- Staged-overlay accessor for the preview; unified diff with `similar`.
- **Tests:**
  - Each operation's happy path.
  - `file_edit`: not found, and ambiguous with line hints.
  - `element_replace`: missing `ai_id`, two root elements, and keeping the root's ID.
  - `ds_set_tokens`: unknown file and normalization.
  - Accept and reject; base-hash conflict.
- **CLI:** `bmstudio changeset show|accept|reject <id>`.

### M6: AI Layer (`baymax-ai` + `baymax-engine`)

- `Provider` trait and the OpenAI-compatible client: request builder, SSE parser, tool-call accumulation by `index`, `finish_reason` handling, timeouts, and retries (SPEC §4.3).
- `MockProvider` that reads `fixtures/mock/*.json` (format in §8) and **emits chunked deltas through the same accumulator code**.
- Tool registry: `schemars` schemas, `deny_unknown_fields`, and a test that every tool name matches `^[a-zA-Z0-9_-]{1,64}$`.
- Agent loop with the 12-turn limit and 2 repair rounds; context builder with the token budget (SPEC §6.1–6.2).
- Engine workflows: `create_design_system(brief)`, `generate_component(ds, id, brief)`, `edit(target, instruction, scope)`, `generate_interface(project, brief)`. Each one returns a changeset.
- **Tests:**
  - SSE fixtures: plain text; two interleaved tool calls; a keepalive comment; an error in the middle of the stream; `[DONE]`.
  - Each workflow against its mock script.
  - Malformed tool arguments produce a tool error, the next mock step fixes them, and the operation succeeds.
  - Loop limit reached.
  - Budget trimming order.
- **CLI:** `bmstudio ds generate --brief "…" [--mock <script>]`, `bmstudio edit …`, `bmstudio chat`. Every AI command takes `--live` to use the configured gateway and the mock otherwise.
- **Credential helper:** `api_key_command` as described in SPEC §4.3: no shell, a timeout, a memory-only cache, and a re-run after a 401.
  - Unit-test it with a fake helper script that prints a dummy token and counts how often it runs.
  - Test that the token never appears in error messages or logs.
- **Live smoke test** (`scripts/live-smoke.sh`):
  1. `bmstudio chat --live "Reply with the single word OK"` streams a reply.
  2. `bmstudio edit --live` on a temporary copy of `fixtures/ds/acme`, with the instruction "Make the button more compact", produces a changeset with no validation errors. Do not accept it.

  If the smoke test fails, fix the client, the prompts or the tool descriptions; the mock suite must stay green. If the gateway is down, log a blocker.

### M7: Preview (`baymax-preview`)

**Server:**

- Token path prefix, `Host` check, root mapping and containment, denial of `.baymax/` and dotfiles.
- `lol_html` injection of `<script src="/t/<token>/__baymax/bridge.js">`, into `text/html` responses only.
- CSP header (SPEC §12).
- Overlay route for staged changesets: `/t/<token>/c/<changeset>/r/<root>/…`.
- WebSocket endpoint, and a `notify` watcher that sends `reload`.

**`bridge.js`** (vanilla JavaScript, embedded with `include_str!`, no build step):

- Normal and select modes.
- Overlay drawn in a closed shadow root.
- Capture-phase handlers.
- Selection payload (SPEC §7.2).
- Runtime errors from `onerror`, `unhandledrejection` and a wrapped `console.error`.
- WebSocket reconnect with backoff.

**Hosting:** `PreviewHost` trait, and `SystemBrowserHost` implemented with the `open` crate.

**Tests** (reqwest against a server on a random port):

- Missing or bad token → 404.
- Wrong `Host` → 403.
- `..%2f` traversal blocked; `.baymax/` blocked.
- HTML has the bridge injected; CSS is byte-identical to the source.
- CSP header present.
- A WebSocket test client sends `select`, and the engine receives a typed `Selection` event.
- Oversized messages and unknown message types are dropped.
- **Optional, only if Chromium is present:** a `chromiumoxide` test. Clicking a link in select mode produces a selection and no navigation.

**CLI:** `bmstudio preview <root>` prints the URL and streams selection events as JSON lines.

### M8: Studio Web and the MVP End-to-End Test

- `bmstudio project new --ds <dir>`: creates the project with a vendored `dist/` and a lock file containing `dist_sha256` (SPEC §9.2).
- Interface generation workflow, followed by stamping and validation.
- **`tests/mvp_e2e.rs`** runs SPEC §16 in a temporary directory with mock scripts:
  1. `create_design_system` → accept. `dist/tokens.css` exists, and contrast passes in both themes.
  2. Generate `button` and `card` → accept. `dist/ds.css` contains `.ds-button`.
  3. Start the preview server. The WebSocket test client selects the button using an `ai_id` read from the stamped `component.html`.
  4. `edit` ("more compact", component-definition scope) → the diff is not empty, validation is clean → accept. A revision is recorded.
  5. Create the project and generate an interface using the button. There is no `ds.unknown_class`, and `index.html` links `vendor/ds/…/ds.css`.
  6. Restore the button's previous revision. `component.css` equals its content before the edit.
  7. `ds impact` on the button's padding token lists the button, and the project scan lists the artifact.
- `scripts/e2e.sh` runs that test and then the same flow through the CLI binary.
- **Live end-to-end** (`scripts/live-e2e.sh`): the same seven steps through the CLI with `--live`, in a temporary directory.
  - A real model is not deterministic, so check structure, not content:
    - Each changeset has no validation errors after the repair rounds.
    - `a11y.contrast` passes.
    - The interface has no `ds.unknown_class`.
    - Restore works.
  - Record each step's result and the number of model requests in PROGRESS.md.
  - A failure is a prompt or tool problem. Fix the prompts or tool descriptions, and add the failing case as a mock regression fixture. **Never relax a validation rule to get a pass.**
- **When this passes, the MVP engine is done.** Write that clearly at the top of PROGRESS.md.

### M9: GPUI Shell (`baymax-app`)

Use gpui-component widgets for everything.

- Layout per SPEC §10:
  - **Left:** design systems, components and projects.
  - **Center:** "Open in browser", live selection card with the scope toggle, and changeset review (file list, unified diff, diagnostics, **Accept** / **Reject**).
  - **Right:** chat with streaming tokens, an input box and Cancel.
  - **Bottom:** status bar with the preview URL, current revision and error count.
- Settings dialog for base URL and model. The API key goes into the keychain, falling back to a message about `BAYMAX_API_KEY`.
- The engine runs on its own Tokio thread and talks to the UI over channels (SPEC §4.1). The UI never blocks.
- Keys: Cmd/Ctrl+Enter sends; Esc cancels the operation or leaves select mode.
- Keep view logic in a plain `AppState` struct and unit-test its transitions without GPUI. GPUI views only render `AppState` and dispatch actions.
- **Done when:** `scripts/check-app.sh` passes. If a display is available, launch the app for about 5 seconds with `--smoke` (it opens, then quits by itself) and record the result.

### M10: Hardening

- `bmstudio doctor`: checks the config, whether the gateway is reachable and the credentials work (`GET {base_url}/models` through the configured credential source), whether Chromium is present, index health, and pending journals or staging.
- Readable error messages for every CLI command, with codes.
- README sections:
  - Build on macOS and Linux.
  - Configure the gateway: `base_url`, `model` and `api_key_command = "bm token --print"`.
  - Run the MVP flow through the CLI.
  - Run the app.
- Make sure `scripts/check.sh`, `scripts/check-app.sh` and `scripts/e2e.sh` all pass from a clean clone.

---

## 5. Stretch (in order, after M10)

1. **Embedded preview spike:** `gpui-wry` in a separate window behind `PreviewHost`, macOS and Windows only. Skip it on Linux and log the decision.
2. **Patterns:** generation workflow, impact analysis view in the GUI.
3. **Releases:** `ds publish` (semver bump, immutable snapshot) and `project update-ds` with an impact preview.
4. **PDF export** of an artifact through `chromiumoxide`. Skip it when Chromium is absent.
5. **Presentations:** manifest, slide contract validation, slide preview route.
6. **Prompt tuning against the live gateway:** run `scripts/live-e2e.sh` with three different briefs: a fintech dashboard, a playful consumer app, and a dense admin tool. For each failure, improve the prompts and add a mock regression fixture. Stay within the hourly limit in rule 8.

## 6. Hardening Backlog (after Stretch)

1. Raise test coverage on `baymax-core` and `baymax-validate` edge cases.
2. Add golden tests for the prompts, so prompt text is reviewed and versioned.
3. Speed: incremental `dist/` rebuild and per-file graph updates. Measure before optimizing.
4. Make doc comments and `cargo doc --no-deps` warning-free.

---

## 7. PROGRESS.md Template

```markdown
# PROGRESS
STATUS: IN_PROGRESS
Started (UTC): <date -u>
Machine: <uname -a> · display: yes/no · chromium: yes/no
Gateway: <base URL> (found via …) · model: <id> · token check: ok/failed  (never the token itself)

## Milestones
- [ ] M0 Bootstrap — elapsed: — proof: `scripts/check.sh`
- [ ] M1 Storage core
- [ ] M2 Tokens
- [ ] M3 DS engine
- [ ] M4 Validation + stamper
- [ ] M5 Changeset ops
- [ ] M6 AI layer
- [ ] M7 Preview
- [ ] M8 Studio web + MVP e2e
- [ ] M9 GPUI shell
- [ ] M10 Hardening
- [ ] Stretch 1–6
- [ ] Hardening backlog 1–4

## Morning summary (keep this current)
- Works now (with commands to try):
- Stubbed or blocked (see BLOCKERS.md):
- Decisions worth reviewing (see DECISIONS.md):
- Suggested next steps:
```

---

## 8. MockProvider Script Format

```json
{
  "name": "edit_button_compact",
  "steps": [
    {
      "expect": { "tools_offered": ["ds_get_component", "file_edit"] },
      "respond": { "tool_calls": [ { "name": "ds_get_component", "arguments": { "id": "button" } } ] }
    },
    {
      "respond": { "tool_calls": [ {
        "name": "file_edit",
        "arguments": {
          "path": "components/button/component.css",
          "edits": [ { "find": "padding: var(--spacing-md) var(--spacing-lg);",
                       "replace": "padding: var(--spacing-sm) var(--spacing-md);" } ]
        }
      } ] }
    },
    { "respond": { "content": "Reduced the button's padding to the smaller spacing tokens." } }
  ]
}
```

- Steps are consumed in order. If an `expect` check fails, the test fails with a clear message.
- The mock splits `content` and the tool-call `arguments` into chunks of 7–20 characters, so the streaming accumulator is exercised.
- Running out of steps is an error. This is how loop-limit tests are written.

---

## 9. System Prompt Rules (put these in versioned prompt files under `crates/baymax-engine/prompts/`)

The prompts must tell the model:

- Use only tokens and components from the catalog. Fetch details with the read tools.
- Change files only with the write tools, and prefer targeted edits (`file_edit`, `element_replace`) to rewrites.
- Keep every existing `data-ai-id`. New elements may leave it out.
- Component CSS follows the class contract (SPEC §5.4): scoped selectors, `var()` only, and states through native pseudo-classes and attributes.
- Load no external resources. Fonts are system stacks or local assets.
- After the edits, reply with one short sentence describing what changed.

---

## Appendix: Launching the run (for the human; the agent skips this)

1. Use a machine where GPUI builds: macOS with Xcode, or Linux with the packages in §2. A headless Linux box builds and tests everything, but cannot launch the GUI.
2. Run inside a container, VM, or dedicated user account, because the loop below turns off permission prompts.

```bash
mkdir baymax-studio && cd baymax-studio && git init
cp /path/to/SPEC.md /path/to/HANDOFF.md .
git add . && git commit -m "docs: spec v2 and overnight handoff"
```

`run-overnight.sh`:

```bash
#!/usr/bin/env bash
# Restarts the agent until PROGRESS.md says COMPLETE (or 40 restarts).
bm token --print >/dev/null || { echo "bm token failed: log in first" >&2; exit 1; }  # preflight; the token is never shown
# export BAYMAX_MODEL=<model-id>                                # optional: pin the model; otherwise the agent picks one
for i in $(seq 1 40); do                                         # hard cap on restarts
  grep -q '^STATUS: COMPLETE' PROGRESS.md 2>/dev/null && break   # finished → stop
  start=$(date +%s)                                              # remember when this session began
  claude -p "Read HANDOFF.md and follow it exactly. If PROGRESS.md exists, resume from the first unfinished item. Never ask questions." \
    --dangerously-skip-permissions                               # no approval prompts: sandbox only
  if (( $(date +%s) - start < 120 )); then sleep 900; else sleep 10; fi  # quick exit (limit/error) → wait 15 min
done
```

**In the morning:**

1. Read the "Morning summary" in `PROGRESS.md`.
2. Run `scripts/e2e.sh`.
3. Run `cargo run -p baymax-app`.
4. Review `docs/DECISIONS.md` and `docs/BLOCKERS.md`.
