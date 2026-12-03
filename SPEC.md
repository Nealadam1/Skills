# Baymax Studio — Product & Technical Specification

| | |
|---|---|
| **Status** | v2: reviewed and ready for implementation |
| **Architecture** | Local-first desktop application |
| **Stack** | Rust · GPUI (through gpui-component) · OpenAI-compatible LLM API (LiteLLM proxy) |
| **Canonical output** | Framework-independent HTML / CSS / JavaScript |

> **How to read this document.** Sections 1–3 describe the product. Sections 4–14 are the technical contract. Items marked **[BINDING]** are decisions. An implementer must not change them without adding an entry to `docs/DECISIONS.md` that explains why. Appendix A lists what changed from v1 and why.

---

## 1. Product Overview

Baymax Studio is a local-first, AI-native environment for creating design systems and generating content from them.

Users create, refine, and reuse complete design systems through AI. A design system then becomes the foundation for generating consistent digital content:

- Web interfaces and application screens
- Reusable HTML component libraries
- Dashboards and administrative interfaces
- HTML-based presentations
- Technical documentation and other HTML documents

Baymax Studio is **not** a traditional visual design tool or a Figma replacement. The user describes what they want, reviews the generated result, selects specific elements, and asks the AI to change them. The design system is the central product concept. Content generation is built on top of it.

### 1.1 Core Product Principle

> Generate content **from** a design system, not content that merely resembles one.

Every generated artifact uses the design system's actual tokens, components, variants, layout patterns, typography rules, guidelines and themes. The AI reuses these resources instead of inventing styling for each artifact. Section 6.5 defines the deterministic checks that enforce this.

### 1.2 Product Goals

1. Creating a complete design system is mainly an AI-driven process.
2. Users can inspect and refine generated components visually.
3. Design systems are reusable across projects and content types.
4. All generated artifacts stay visually consistent.
5. Output is portable, framework-independent HTML/CSS/JS.
6. HTML presentations can be exported to PDF and PPTX.
7. Projects are local-first and do not need Baymax Studio at runtime.

### 1.3 Non-Goals

- A Figma-like manual design editor or a general vector editor.
- A replacement for frontend IDEs.
- A proprietary visual document format.
- A remote backend for accessing local projects.
- React, Vue or Svelte component generation.
- **MVP only:** embedding a browser inside the GPUI window. The MVP opens previews in the system browser (§4.4).

Manual editing stays minimal and contextual. AI is the primary way to edit.

---

## 2. Product Structure

### 2.1 Design System

The central workspace. It creates a system from a description or visual references and generates foundations: colors, typography, spacing, radii, shadows and themes. It also generates and maintains components, variants, states, layout patterns and guidelines, previews the complete system, and versions it.

### 2.2 Components

The workspace for inspecting and refining individual components: buttons, inputs, selects, cards, modals, navigation, tables, tabs, badges, alerts and menus.

Each component has an HTML implementation, a CSS implementation, optional JavaScript behavior, variant and state definitions, usage examples, and metadata.

**How reuse works [BINDING].** Plain HTML has no native include mechanism, so a component is a **class contract**:

- The CSS is scoped to the component's classes.
- Canonical markup shows how to use each variant.
- An optional JavaScript initializer runs on every element marked with `data-ds-component`.

The design system compiles all components into one `ds.css` and one `ds.js`. An artifact reuses a component by linking those files and using its markup and classes. A change to a component's CSS reaches every artifact that uses the new build. Markup changes do not propagate automatically, and impact analysis (§9.3) reports where the markup is used.

Users can select a component in the preview and ask the AI to change it.

### 2.3 Patterns

Patterns are reusable compositions of components and foundations, such as dashboard layouts, filterable data tables, authentication screens, settings pages, sidebar navigation and CRUD screens. Patterns are real HTML built from real components and tokens, not screenshots.

### 2.4 Studio

The content creation workspace. It uses a chosen design system to generate web interfaces, application screens, HTML presentations, technical documents and reports. The AI automatically receives the relevant design system context.

---

## 3. Core User Workflows

### 3.1 Creating a Design System

1. The user creates a new design system and describes the product, brand, audience or visual direction. Screenshots and images are optional.
2. The AI proposes a **visual direction**: name, mood, palette intent, type choice, density and corner style. The user approves or adjusts it. This step is cheap, and it prevents expensive regeneration later.
3. The AI generates the foundations: primitive tokens, semantic tokens, themes and contrast pairs. Deterministic contrast checks (§6.5) must pass, and the engine sends failures back to the AI for repair.
4. The AI generates components **one at a time**. The system is usable as soon as the foundations and the first component exist.
5. The AI generates common patterns.
6. The user reviews everything in the live preview and refines it through contextual AI edits.
7. Each accepted step is a revision. A **release** (§9.1) freezes a version that projects can pin.

### 3.2 Editing a Component

1. The user opens the component library and selects an element in the preview.
2. The application resolves the element to its source file and node (§7).
3. The user types an instruction, for example: *"Make this button more compact and reduce its visual emphasis."*
4. The AI receives the component source, the tokens it uses, its variants and the parent context.
5. The AI produces a **changeset** (§6.4): a set of targeted edits. The working files are not touched.
6. The engine validates the changeset and the preview shows it. The user sees the diff and the validation results.
7. The user accepts the changeset, which becomes a new revision, or rejects it.

The AI modifies the existing implementation. It does not regenerate the whole component.

**Edit scope [BINDING].** When the selected element is a design-system component inside an artifact, the user chooses between two scopes:

- **This instance:** edits the artifact only.
- **Component definition:** edits the design system and affects every consumer that adopts the next build.

The default scope is the instance in Studio and the definition in the Components workspace.

### 3.3 Generating Content

1. The user creates an artifact in Studio, then picks a content type and a design system.
2. The user describes the content.
3. The engine builds context from the design system catalog, the relevant patterns and the guidelines (§6.2).
4. The AI generates the artifact as a changeset. The engine stamps identifiers and validates the result against the design system.
5. The artifact appears in the preview. The user selects elements and refines them.
6. The artifact is saved in its own project, together with a vendored copy of the design system build (§9.2).

### 3.4 Evolving a Design System

A design system is a living artifact. For example, changing the primary color should:

1. Update the token.
2. List the components that reference it.
3. List the patterns and artifacts that use those components.
4. Preview the impact.
5. Let the user apply the change or reject it.

Automatic migration across projects is out of scope at first. The dependency graph (§9.3) must exist from day one so that migration can be added later.

---

## 4. Technical Architecture

### 4.1 Crates and Process Model [BINDING]

```
baymax-studio/
└── crates/
    ├── baymax-core      IDs, errors, paths, atomic writes, content-addressed store, revisions,
    │                     journal, changesets, SQLite index
    ├── baymax-ds        DTCG tokens, CSS emission, components, dist build, catalog, dependency graph
    ├── baymax-validate  deterministic validation rules (§6.5), data-ai-id stamper
    ├── baymax-ai        Provider trait, OpenAI-compatible streaming client, MockProvider, agent loop
    ├── baymax-preview   local HTTP + WebSocket server, bridge script, PreviewHost trait
    ├── baymax-engine    tools, context builder, workflows, event bus (the application API)
    ├── baymax-cli        `bmstudio` binary, a headless client of the engine
    └── baymax-app        `baymax-studio` binary, the GPUI desktop shell (a thin client of the engine)
```

Dependency direction: `core ← ds ← validate`, `core ← ai`, `core ← preview`, and all of these `← engine ← {cli, app}`.

- **The engine has no UI.** Every workflow the GUI offers is also available from the CLI. This is the **CLI parity rule**: it lets the whole product be tested headlessly and keeps the GUI thin.
- **Threading.** GPUI owns the main thread and has its own executor. It does not run Tokio. The engine runs on a dedicated multi-threaded Tokio runtime on its own thread. The UI sends commands and receives events through async channels and never blocks on the engine.

### 4.2 Desktop UI

- **GPUI pinning [BINDING].** Depend on `gpui-component = "=0.7.0"` and use the exact GPUI dependency it pins: the `gpui-pre` package at `=0.3.7`, imported as `gpui`. Copy the dependency lines from the gpui-component v0.7.0 examples. The official `gpui` 0.2.2 on crates.io dates from October 2025 and is stale. Zed has announced that GPUI is moving to its own repository, with a new crates.io release to follow. Re-evaluate the pin when that release ships, and keep all GPUI code in `baymax-app` so the migration stays contained.
- **Platforms:** macOS (Metal), Linux (X11 and Wayland), Windows.
- The shell provides text input, lists, buttons, dialogs and a diff view through gpui-component. Do not build custom widgets when the library already has one.

### 4.3 AI Gateway [BINDING]

- Baymax Studio speaks the **OpenAI Chat Completions** protocol: `POST {base_url}/chat/completions` with `stream: true` and `tools`. A LiteLLM proxy is the recommended gateway, and any OpenAI-compatible endpoint works. The application contains no Python.
- **Gateway.** The environment provides the gateway; Baymax Studio never installs or manages one. On the development machine, a LiteLLM instance is already running.
- **Configuration** (`config.toml` in the app config directory). The environment variables `BAYMAX_BASE_URL` and `BAYMAX_MODEL` override the file.
  - `base_url`: the OpenAI-style base URL, including `/v1`. Default `http://localhost:4000/v1`. Requests go to `{base_url}/chat/completions` and `{base_url}/models`.
  - `model`
  - `api_key_command`: optional, for example `"bm token --print"`
  - `request_timeout_secs`, `max_output_tokens`, `context_budget_tokens`
- **Credentials**, in order of precedence:
  1. **`api_key_command`**, a credential helper for short-lived tokens. On the dev machine, `bm token --print` issues a token that is valid for 16 hours.
     - The app splits the command into words and runs it directly, without a shell, with a 15-second timeout.
     - The trimmed stdout becomes the bearer token.
     - The token is kept in memory only.
     - The app runs the command again after a 401 (one retry per request) and once the token is 12 hours old.
  2. The `BAYMAX_API_KEY` environment variable.
  3. The OS keychain (`keyring`).

  A token is never written to disk, SQLite, logs, error messages or the preview.
- **Structured output only through tool calls.** Tool calling works the most consistently across providers behind LiteLLM. Do not rely on `response_format: json_schema`.
- **Tool names** must match `^[a-zA-Z0-9_-]{1,64}$`. The dotted names in v1, such as `design_system.get_summary`, are not valid function names. Use underscores: `ds_get_catalog`.
- **Provider trait** with two implementations, `OpenAiCompatProvider` and `MockProvider`. The mock replays scripted fixtures and streams them as chunks through the same accumulator code as the real client. All automated tests (`cargo test`) use the mock. Real calls happen only through the `--live` CLI flag and the `scripts/live-*.sh` scripts.
- **Streaming.** Parse SSE: `data:` lines, comment keepalives, `[DONE]`, and an error object in the middle of the stream. Accumulate `tool_calls[i].function.arguments` deltas by `index`, because several tool calls can interleave. Nothing is applied until the stream completes.
- **Retries.** Retry connection errors, 429 and 5xx responses with exponential backoff and jitter, up to 3 times, and honor `Retry-After`. Never retry 4xx errors other than 429. The user can cancel at any point.
- **Trust.** Baymax Studio treats the gateway as an untrusted network peer and validates every response. LiteLLM had malicious PyPI releases in 2026 (1.82.7 and 1.82.8 in March, 1.107.0 in October), so whoever operates the gateway should pin its version.

### 4.4 Preview Runtime [BINDING]

- A local **axum** server binds to `127.0.0.1` on a random port and uses a secret token created at each launch (§12).
- The server injects a **bridge script** into every HTML response. The bridge communicates over a **WebSocket** to the same server. Because of this, selection, live reload and error reporting work the same way wherever the page is displayed.
- **MVP viewer:** the system default browser, opened through the `open` crate. It works on every platform and carries no embedding risk.
- **Later:** an embedded webview through `gpui-wry`. That crate is experimental, supports only macOS and Windows, and draws on top of GPUI content, so its authors recommend a separate window or popup. It goes behind a `PreviewHost` trait.
- **Headless rendering**, used for PDF export and automated visual checks, uses Chromium over CDP (`chromiumoxide`). It is optional and detected at runtime.

### 4.5 Storage [BINDING]

- The **filesystem is the source of truth**. Each project and each design system is a plain directory.
- Each root has a hidden `.baymax/` directory for revisions, staging, the journal and releases. Exports never include it.
- **SQLite** (`rusqlite`, bundled) is a **derived, rebuildable index** in the app data directory, never inside projects. It holds the root registry, file hashes, components, tokens, dependency edges, search metadata and recent activity. Deleting it loses only recent activity. `bmstudio index rebuild` recreates the rest from disk.
- Never store HTML, CSS or JS source only in SQLite.

---

## 5. Design System Data Model

### 5.1 Directory Layout

```
design-systems/corporate/
├── baymax.ds.json                 # manifest
├── tokens/
│   ├── primitives.tokens.json      # raw palette and scales
│   ├── semantic.tokens.json        # roles that alias primitives
│   └── themes/
│       ├── light.tokens.json       # semantic overrides (may be empty for the default theme)
│       └── dark.tokens.json
├── components/
│   └── button/
│       ├── metadata.json
│       ├── component.css
│       ├── component.html          # canonical markup: one example per variant and state
│       └── component.js            # optional
├── patterns/
│   └── settings-page/
│       ├── metadata.json
│       ├── pattern.html
│       └── pattern.css             # optional; tokens only
├── guidelines/                     # visual-language.md, component-usage.md, accessibility.md
├── assets/                         # local fonts, icons, images
├── dist/                           # build output, regenerated on every accepted change; never hand-edited
│   ├── tokens.css
│   ├── ds.css                      # tokens + minimal base + all components
│   ├── ds.js                       # initializer runtime + component scripts
│   └── catalog.json                # compact machine summary for AI context
└── .baymax/                       # revisions, staging, journal, releases (never exported)
```

`dist/` stays inside the design system directory, so the system can be used without Baymax Studio.

### 5.2 Manifest (`baymax.ds.json`)

```json
{
  "schema_version": 1,
  "id": "corporate",
  "name": "Corporate Design System",
  "version": "1.0.0",
  "description": "Enterprise application design system",
  "class_prefix": "ds",
  "themes": ["light", "dark"],
  "default_theme": "light",
  "contrast_pairs": [
    ["color.text.primary", "color.background.default"],
    ["color.text.muted", "color.background.default"],
    ["color.action.primary.fg", "color.action.primary.bg"]
  ]
}
```

- `schema_version` versions the storage format. `version` versions the design system itself.
- `id` is a stable slug, fixed when the system is created. The directory can be renamed, and the index maps `id` to its path.

### 5.3 Design Tokens — DTCG 2025.10 [BINDING]

Token files follow the **Design Tokens Format Module 2025.10**, the first stable DTCG specification, published in October 2025.

- A token has a `$value` and a `$type`. `$description` is optional. Groups nest. An alias is a string such as `"{color.neutral.900}"`.
- **Supported `$type` values:** `color`, `dimension`, `fontFamily`, `fontWeight`, `number`, `duration`, `cubicBezier`, `shadow`, `typography`. Other types are kept on round trip, emit no CSS, and produce a warning.
- **Canonical on-disk forms** follow the stable spec:
  - Color: `{"colorSpace":"srgb","components":[0.19,0.37,0.98],"alpha":1,"hex":"#315efb"}`
  - Dimension: `{"value":16,"unit":"px"}`
- **Shorthand on input.** AI write tools and the parser also accept hex strings (`#rgb`, `#rrggbb`, `#rrggbbaa`) and dimension strings (`"16px"`, `"1.5rem"`). The engine converts them to the canonical form when it saves.
- **Two tiers:**
  - Primitives are raw values and never alias semantic tokens.
  - Semantic tokens, such as `color.text.primary` and `spacing.md`, alias primitives. Component CSS should use only semantic tokens; validation rule `ds.primitive_in_component` warns otherwise.
- **Themes.** A theme file contains only overrides of semantic token paths. To resolve a theme, the engine applies the overrides on top of the semantic tokens and then resolves aliases. A cycle or a dangling alias is an error. DTCG also publishes a Resolver Module for multi-context tokens. Baymax Studio uses the simpler override model and may adopt the Resolver later.
- **CSS emission** (`dist/tokens.css`):

  ```css
  :root {
    --color-neutral-900: #171a23;
    --color-neutral-50: #f7f8fa;
    --color-text-primary: var(--color-neutral-900);
    --spacing-md: 16px;
  }
  [data-theme="dark"] {
    --color-text-primary: var(--color-neutral-50);
  }
  ```

  - To form a name, join the path segments with `-`, lowercase the result, and replace any character outside `[a-z0-9-]` with `-`. Two paths that map to the same name are an error (`token.name_collision`).
  - An alias is emitted as `var(--…)`, so theme overrides cascade.
  - `:root` holds the default theme. Each other theme becomes a `[data-theme="<name>"]` block.
  - A composite `typography` token becomes one variable per field, such as `--typography-heading-1-font-size`. A `shadow` token becomes a complete CSS shadow string.
- **Contrast.** For every `contrast_pairs` entry in every theme, compute the WCAG 2.x contrast ratio. The minimum is 4.5:1.

### 5.4 Components [BINDING]

**Class contract** (prefix taken from the manifest):

| Kind | Form | Example |
|---|---|---|
| Root | `{prefix}-{id}` | `ds-button` |
| Variant | `{prefix}-{id}--{variant}` | `ds-button--primary` |
| Part | `{prefix}-{id}__{part}` | `ds-button__icon` |
| State | native pseudo-classes and attributes only | `:hover`, `:focus-visible`, `:disabled`, `[aria-expanded="true"]`, `[aria-invalid="true"]` |

- The root element also carries `data-ds-component="button"` and, when it applies, `data-ds-variant="primary"`. Classes style the element, and data attributes identify it.
- **`component.css`:** every selector is scoped under the component's root class. Values come from `var(--token)`. Hard-coded colors and global element selectors are not allowed.
- **`component.js`** (optional) registers an initializer through `window.DesignSystem.register("tabs", (root) => { … })`. `ds.js` runs initializers on `DOMContentLoaded` for every `[data-ds-component]` element, and through a `MutationObserver` for elements added later. Initializers must be idempotent.
- **`metadata.json`:**

  ```json
  {
    "id": "button",
    "name": "Button",
    "category": "actions",
    "description": "Primary interactive action component",
    "variants": {
      "primary": "ds-button--primary",
      "secondary": "ds-button--secondary",
      "ghost": "ds-button--ghost"
    },
    "parts": ["icon", "label"],
    "states": ["default", "hover", "focus-visible", "disabled"],
    "derived": {
      "tokens": ["color.action.primary.bg", "spacing.md"],
      "components": []
    }
  }
  ```

  The engine writes `derived` by parsing the component's source (§9.3). The AI never writes it.
- **Stable identity:** `metadata.id`. The folder name is a slug that may change.

### 5.5 Patterns

A pattern has `metadata.json` (`id`, `name`, `description`, `tags`), a `pattern.html` file built only from design-system components and tokens, and an optional `pattern.css` that may use tokens only.

### 5.6 Catalog (`dist/catalog.json`)

A deterministic, compact summary that is always part of the AI context:

- Design system identity and themes
- Semantic token names with their resolved values in the default theme, plus the names of primitive scales
- For each component: `id`, description, variants, parts, and the canonical snippet of the default variant (at most 600 characters)
- Pattern IDs with descriptions
- Guideline headings

The catalog is capped at about 8,000 estimated tokens. When it is over the cap, the engine drops the snippets first, then the primitive names.

---

## 6. AI Orchestration

### 6.1 Agent Loop [BINDING]

- An **operation** is one user instruction. The engine builds a context package (§6.2) and runs a tool loop of at most **12 model turns**. The operation produces a **changeset** and never writes to the working tree.
- **Read tools** run immediately. **Write tools** add operations to the operation's changeset. Each write tool returns the validation diagnostics of the staged state, so the model can correct itself during the loop.
- After the loop, the engine runs full validation. If errors remain, it runs up to **2 repair rounds**, sending the diagnostics to the model as a user message, and then presents the changeset.
- Cancelling an operation discards its staging.
- Each request and response is logged as JSONL in the app data directory with the key redacted. Logs are kept for 14 days.

### 6.2 Context Builder

| Operation | Context |
|---|---|
| Every operation | System prompt (role, design system rules, output contract), `catalog.json` |
| Component edit | Selection payload, plus the component's metadata, CSS, HTML and JS, plus the resolved values of the tokens it uses |
| Instance edit | The selected element's `outerHTML`, its ancestor chain, and the surrounding source (±40 lines) |
| Content generation | Guidelines, target content type, and the patterns whose descriptions or tags match words in the instruction |

- **Budget:** `context_budget_tokens`, default 32,000, estimated as characters ÷ 4. The engine trims in a fixed order: pattern sources, then guidelines, then catalog snippets. It never silently truncates the selected source. Any truncation is marked `[truncated]`.
- **MVP retrieval is agentic, not embedding-based.** The model fetches anything else through read tools.

### 6.3 Tools (MVP)

Every tool's arguments are a Rust struct with `serde` and `#[serde(deny_unknown_fields)]`, plus `schemars`, which produces the JSON Schema sent to the model. An invalid argument becomes a tool error message so the model can retry.

| Tool | Kind | Purpose |
|---|---|---|
| `ds_get_catalog` | read | The catalog, again on demand |
| `ds_get_component` | read | Full source and metadata of one component |
| `ds_search_components` | read | Search by name, description or category |
| `ds_get_tokens` | read | A token subtree, with resolved values for one theme |
| `ds_get_pattern` | read | Pattern source |
| `project_get_artifact` | read | An artifact file, or a line range of it |
| `project_list_files` | read | Files under a root |
| `preview_get_selection` | read | The current selection payload |
| `preview_get_runtime_errors` | read | Recent JS errors reported by the bridge |
| `ds_set_tokens` | write | `{set: {path: value}, remove: [path], file}` (shorthand values allowed) |
| `ds_upsert_component` | write | Create or replace a component's files (`metadata` without `derived`, `css`, `html`, `js`) |
| `file_edit` | write | `{path, edits: [{find, replace}]}`: exact, unique search and replace |
| `file_write` | write | `{path, content}`: new or small files |
| `element_replace` | write | `{path, ai_id, html}`: replace one element in an HTML file |

**Limits on write tools:**

- Paths are relative to the root and normalized. `..`, absolute paths and `.baymax/` are rejected.
- Allowed extensions: `.html .css .js .json .md .svg`.
- At most 256 KB per file and 40 files per changeset.
- No tool runs commands or reaches the network.

### 6.4 Changesets and Commit Protocol [BINDING]

```text
Changeset {
  id:           UUIDv7
  root:         RootId
  base:         Map<RelPath, Sha256 | Absent>   // captured when the changeset first touches a path
  files:        Map<RelPath, Content | Deleted> // staged state
  ops:          Vec<Op>                         // audit log
  instruction, model, created_at
}
```

**Operation semantics:**

- **`file_edit`:** each `find` must occur **exactly once** in the current staged content. Otherwise the tool returns `edit.not_found` or `edit.ambiguous`, with the line numbers of the closest matches, to the model. Matching is exact; whitespace is not normalized.
- **`element_replace`:** `lol_html` selects `[data-ai-id="…"]` and replaces the element. The new HTML must have exactly one root element. If the model omitted the root's `data-ai-id`, the engine copies the old one onto it, and the stamper gives new descendants their own IDs.
- **`ds_set_tokens`:** a structural edit of the token JSON at the given path, followed by normalization to canonical form. The engine never edits JSON as text.
- **Staging** is saved under `.baymax/staging/<id>/`. After a crash, the app lists pending changesets and offers to review or discard each one.

**Commit protocol:**

1. For each path, hash the current file on disk. If any hash differs from `base`, the commit fails with `Conflict`, nothing is written, and the UI lists the conflicting files.
2. Write `.baymax/journal/<id>.json` (`[{path, before, after}]`) and fsync it.
3. Put the before and after content into the content-addressed store.
4. For each file, write a temporary file in the same directory, fsync it, and rename it over the target. Apply deletes.
5. fsync the directories, append the revision (§9.4), remove the journal, rebuild `dist/` if the root is a design system, and update the index.

**Recovery.** If a journal exists at startup, the engine rolls forward: every after-blob is in the store, so the result is deterministic. The working tree is never written outside this protocol.

### 6.5 Deterministic Validation [BINDING]

Each diagnostic has a `code`, a `severity`, a `path`, a `line` and `col` when known, a `message` and an optional `fix`. Errors are shown in the review. Accepting a changeset that still has errors requires an explicit override.

| Code | Severity | Check |
|---|---|---|
| `html.parse` | warning | Parse errors reported by html5ever |
| `css.parse` | error | lightningcss cannot parse the file |
| `js.parse` | error | oxc parse errors |
| `ds.hardcoded_color` | error in design-system files, warning in artifacts | A color literal (hex, `rgb()`, `hsl()`, `oklch()`, named color) in a declaration. `transparent`, `currentColor` and `inherit` are allowed. |
| `ds.hardcoded_length` | warning | A `px` or `rem` literal equal to an existing spacing, radius or size token value. The warning suggests the token. |
| `ds.unknown_var` | error | `var(--x)` with no matching token and no local definition |
| `ds.primitive_in_component` | warning | Component CSS references a primitive token |
| `ds.unscoped_selector` | error | A component CSS selector that is not under the component's root class |
| `ds.unknown_class` | error | A `{prefix}-*` class that is not in the class registry, which is derived from all component CSS |
| `ds.unknown_component` / `ds.unknown_variant` | error | A `data-ds-component` or `data-ds-variant` value that is not in the design system |
| `ai_id.duplicate` | error | The same `data-ai-id` appears twice in one file |
| `ai_id.missing` | auto-fixed | The stamper adds the ID |
| `ref.missing_asset` | error | A local `href` or `src` that does not resolve |
| `ref.external_resource` | warning | A remote script, style, font or image. These break portability, and the preview CSP blocks them. |
| `a11y.img_alt` | warning | `<img>` without an `alt` attribute |
| `a11y.control_name` | warning | A button, link or input with no accessible name (text, `aria-label`, `aria-labelledby` or `label[for]`) |
| `a11y.contrast` | error | A contrast pair below 4.5:1 in any theme |
| `token.alias_cycle`, `token.dangling_alias`, `token.name_collision`, `token.type_mismatch` | error | Token graph integrity |

An AI semantic or visual review comes after the MVP. It is advisory only and never blocks.

---

## 7. Contextual Visual Editing

### 7.1 Element Identity [BINDING]

v1 used IDs such as `component-button-primary`, which mix up *which component* an element is with *which node* it is. That ID would repeat on every page that has a primary button. v2 separates the two:

| Attribute | Meaning | Assigned by |
|---|---|---|
| `data-ai-id` | Identifies **this node in this source file**. It is unique within the file and has the form `[a-z0-9]{8}`. | The engine's stamper (`lol_html`) stamps every element inside `<body>` except `script`, `style`, `template`, `br` and `wbr`. The AI preserves existing IDs and may leave new elements without one. |
| `data-ds-component`, `data-ds-variant` | Marks the element as an instance of a design-system component | The component's canonical markup, copied into artifacts |

```html
<button data-ai-id="k3x9q2ma" data-ds-component="button" data-ds-variant="primary"
        class="ds-button ds-button--primary">Save changes</button>
```

- Stamping is idempotent and only adds attributes; every other byte of the source stays the same.
- **Resolution:** the server maps each served URL to a root and a file. The pair (file, `data-ai-id`) identifies the source node. Canonical markup in `component.html` is stamped as well, so a selection in the component showcase resolves to the component definition.
- Exports keep `data-ai-id` by default, so they can be re-imported. A "strip IDs" option exists on export.

### 7.2 Selection Payload (bridge → engine)

```json
{
  "type": "select",
  "page": "/r/corporate/components/button/component.html",
  "ai_id": "k3x9q2ma",
  "tag": "button",
  "classes": ["ds-button", "ds-button--primary"],
  "ds_component": "button",
  "ds_variant": "primary",
  "ancestors": [{ "ai_id": "p0f8a1zz", "tag": "form", "ds_component": null }],
  "outer_html": "<button …>Save changes</button>",
  "rect": { "x": 120, "y": 340, "w": 132, "h": 40 },
  "theme": "light"
}
```

`outer_html` is capped at 4 KB, and the ancestor chain at 8 entries.

### 7.3 Preview Modes

- **Normal:** links, buttons, forms and scripts behave as usual.
- **Select:** the bridge captures `click`, `pointerdown`, `submit` and Enter or Space key activation in the **capture phase**, calling `preventDefault` and `stopPropagation`. It draws the hover outline and label inside a closed shadow root, so the page layout is not affected, and selects the nearest ancestor that has a `data-ai-id`. Esc leaves select mode.

### 7.4 Flow

```
User selects element (browser, select mode)
  → bridge resolves nearest [data-ai-id] and sends "select" over the WebSocket
  → engine resolves (file, ai_id) → source node and component, and emits a Selection event
  → UI shows the selection and the scope choice (instance or definition)
  → user enters an instruction
  → context builder → agent loop → changeset
  → validation → preview of the staged changeset (overlay route)
  → user accepts (commit protocol, new revision) or rejects (staging discarded)
```

---

## 8. Content Generation

### 8.1 Web Interfaces

Project layout:

```
admin-dashboard/
├── baymax.project.json
├── index.html                       # or several pages
├── styles/app.css                   # optional; tokens only
├── assets/
├── vendor/ds/corporate@1.2.0/       # vendored copy of the design system's dist/
│   ├── ds.css
│   └── ds.js
└── .baymax/
```

- Pages link the vendored files with relative paths and set the theme with `<html data-theme="light">`.
- Interfaces use design-system components and patterns wherever possible. The validation rules (§6.5) make this checkable instead of aspirational.
- A project opens correctly as plain files with no Baymax Studio and no server, as long as it contains no JavaScript that requires a server.

### 8.2 Presentations (post-MVP)

- Each slide is a standalone HTML composition inside a fixed 1920×1080 viewport: `.slide { width:1920px; height:1080px; position:relative; overflow:hidden; box-sizing:border-box }`.
- Layout: `presentation/presentation.json`, `slides/001.html …`, `assets/`, `styles/`. The manifest stores the title, slide dimensions, the order and IDs of the slides, source paths, speaker notes, the theme reference and the schema version.
- **Presentation HTML contract.** This keeps PPTX conversion predictable.
  - Slides use only headings, paragraphs, lists, images, tables, figures, simple boxes, and design-system components flagged `"pptx_safe": true`.
  - Fonts are local.
  - No CSS transforms, filters or blend modes, except inside elements marked `data-pptx="raster"`.
- **PDF:** Chromium over CDP. Wait for `document.fonts.ready` and for images to load, then call `Page.printToPDF` with `printBackground: true` and `preferCSSPageSize: true`, using `@page { size: 1920px 1080px; margin: 0 }`. The output has one slide per page.
- **PPTX:** two modes.
  1. Editable objects, built from an intermediate representation that comes from browser layout over CDP: box models and computed styles.
  2. Full-slide raster images, for maximum fidelity.

  | HTML | PPTX |
  |---|---|
  | Headings and text | Editable text boxes |
  | Simple backgrounds, borders | Shapes and shape outlines |
  | Images | Image objects |
  | Tables | Native tables |
  | Resolved flex and grid layouts | Positioned objects |
  | Complex effects | Raster fallback |

  Perfect conversion of arbitrary HTML is not promised. Build a proof of concept with Rust PPTX libraries first: editable text, shapes, images, tables, fonts, positioning, and compatibility with PowerPoint, Keynote and Google Slides. Keep the exporter behind an `Exporter` trait.

### 8.3 Technical Documents (post-MVP)

Markdown source, rendered to HTML with design-system typography. Supports code blocks, tables, diagrams (SVG, rendered with resvg), embedded images and PDF export. The source stays portable Markdown.

---

## 9. Versioning and Dependencies

### 9.1 Design System Lifecycle

- The working copy is the **draft**. **Publish** runs the following steps:
  1. Validate; errors block publishing.
  2. Bump the semver version (the user picks patch, minor or major).
  3. Build `dist/`.
  4. Snapshot the sources and `dist/` into `.baymax/releases/<version>/`. Releases are immutable.
- **MVP shortcut:** a project may pin `"version": "draft"`. Vendoring copies the current `dist/` and records its hash.

### 9.2 Project Lock (`baymax.project.json`)

```json
{
  "schema_version": 1,
  "id": "admin-dashboard",
  "name": "Admin Dashboard",
  "type": "web-interface",
  "design_system": { "id": "corporate", "version": "1.2.0", "dist_sha256": "9f2c…" }
}
```

**Update design system** shows the impact first, then vendors a newer release.

### 9.3 Dependency Graph [BINDING]

The graph is derived by parsing and is never written by the AI.

| Edge | Derived from |
|---|---|
| token → token | Alias references |
| token → component | `var(--…)` in `component.css` (lightningcss visitor), mapped through the token-name table |
| component → component | `data-ds-component` inside another component's `component.html` |
| component → pattern / artifact | `data-ds-component` attributes and `{prefix}-*` classes in HTML |
| design system → project | The project lock |

Edges are stored in SQLite as `edges(root, from_kind, from_id, to_kind, to_id)` and recomputed for each file when it changes. **Impact analysis** runs a reverse breadth-first search from the changed tokens or components and returns the affected components, patterns, artifacts and projects.

### 9.4 Revisions [BINDING]

- **Content-addressed store:** `.baymax/objects/<sha[0..2]>/<sha256>`.
- **Log:** `.baymax/revisions.jsonl`, one JSON object per line:

  ```json
  {"id":"0193a6e2-…","ts":"2026-12-04T02:11:09Z","parent":"0193a6d9-…","changeset":"0193a6e1-…",
   "description":"Make primary button more compact","instruction":"Make this button more compact…",
   "model":"anthropic/claude-sonnet","changes":[{"path":"components/button/component.css",
   "before":"5d1e…","after":"a07c…"}]}
  ```

- **Restore** creates a new revision that writes the old blobs through the commit protocol. History is append-only. There is no garbage collection in the MVP.
- Do not build a custom version-control system beyond this.

---

## 10. Application Interface

```
┌────────────────────────────────────────────────────────────┐
│ Baymax Studio     Project / Design System      Settings   │
├────────────┬─────────────────────────────┬─────────────────┤
│ Navigation │  Preview panel              │  AI Assistant   │
│ Systems    │  • Open in browser          │  Conversation   │
│ Components │  • Current selection card   │  (streaming)    │
│ Patterns   │  • Changeset review:        │                 │
│ Studio     │    files · diff · issues    │  Suggestions    │
│            │    [Accept] [Reject]        │                 │
├────────────┴─────────────────────────────┴─────────────────┤
│ Preview URL · current revision · error count               │
└────────────────────────────────────────────────────────────┘
```

The layout is conceptual. In the MVP the rendered page appears in the system browser, and the center panel shows the selection and changeset review. When the embedded webview arrives, it takes over the center panel.

**UX principles:**

- The preview is the primary focus, and the AI conversation is always reachable.
- Selection is obvious.
- Every change can be reviewed before it is committed.
- Keep manual controls, navigation and modal dialogs to a minimum.
- Design systems are easy to switch, and project files stay accessible and portable.

---

## 11. Local-First Storage

| Data | Location |
|---|---|
| Projects and design systems | Directories the user chooses |
| Revisions, staging, journal, releases | `<root>/.baymax/` |
| SQLite index, AI logs | App data directory (`directories` crate) |
| Settings | `config.toml` in the app config directory |
| Credentials | Credential helper (`api_key_command`), the `BAYMAX_API_KEY` environment variable, or the OS keychain. Tokens are held in memory only. |

The app reopens projects after a restart without any remote service. AI features need a configured gateway. Viewing, previewing, validating, restoring and exporting work offline.

---

## 12. Security and Reliability [BINDING]

**AI output is untrusted input.**

- Tool arguments are validated against their schemas.
- Paths are canonicalized and must stay inside the root.
- Size limits apply (§6.3).
- No tool runs commands or reaches the network.
- Generated JavaScript runs only in the browser and never in the app process.

**Preview server.**

- It binds only to `127.0.0.1`, on a random port.
- Every URL starts with `/t/<token>/`, where the token is 128 random bits created at each launch. Requests without it get a 404. All generated links are relative.
- It rejects any request whose `Host` header is not `127.0.0.1:<port>` or `localhost:<port>`. This blocks DNS rebinding.
- It never serves `.baymax/`, dotfiles, or anything outside the registered roots: paths are canonicalized and checked with `starts_with`, and symlinks that point outside a root are rejected.
- HTML responses carry this CSP: `default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self' ws://127.0.0.1:<port> ws://localhost:<port>`.
- The WebSocket upgrade checks the token. Inbound messages are validated against their schema, capped at 64 KB, and dropped if their type is unknown.

**Secrets.** No token reaches the preview, the logs, project files, the index or crash output. The credential helper runs without a shell and with a timeout, and the app never logs its output.

**Reliability.**

- Atomic writes and journal recovery
- Hash checks before every commit
- Revision snapshots
- Recovery of interrupted operations through persisted staging
- Structured errors: `thiserror` in libraries, with codes shown in the UI
- Detection of missing assets and broken references
- Runtime error reporting from the bridge
- Validation of exports

---

## 13. Roadmap

Each phase produces a working application. **Each phase's acceptance criteria must be provable with `cargo test` or the CLI**, without anyone looking at a screen. `HANDOFF.md` gives the order for the first unattended build.

| Phase | Scope | Acceptance (summary) |
|---|---|---|
| 1. Foundation | Workspace, storage core, index, AI client, CLI, GPUI shell skeleton | Projects survive restarts. Streaming chat works against the mock and a configured gateway. |
| 2. Design system foundations | Manifest, DTCG tokens, themes, CSS emission, AI generation of foundations | A system is generated from a brief. CSS variables are emitted. Several systems coexist. |
| 3. Components | Component storage, class contract, dist build, catalog, showcase, AI generation | Components reference tokens, preview on their own, and are reusable in artifacts. |
| 4. Contextual editing | Preview server, bridge, stamper, selection, changesets, validation, revisions | Select, edit, preview the change, accept or reject, roll back. Conflicts never overwrite work. |
| 5. Patterns and consistency | Patterns, dependency graph, impact analysis, full rule set | Impact of a token change is listed. Consistency issues are reported. |
| 6. Studio: web | Projects, vendoring, interface generation, instance editing | Generated pages use only known components and classes and work as plain files. |
| 7. Presentations | Manifest, slide contract, slide preview and editing | Multi-slide decks at fixed dimensions, edited through the AI. |
| 8. Export | Static HTML, PDF (CDP), PPTX (after the proof of concept), `Exporter` trait | One page per slide in the PDF. The PPTX file opens in PowerPoint. Unsupported effects fall back predictably. |
| 9. Documents | Markdown to HTML with design-system styling, diagrams, PDF | Markdown remains the source, and HTML and PDF outputs are produced. |

---

## 14. Dependencies

Add only what a requirement needs. Pin exact versions in `[workspace.dependencies]`.

| Purpose | Crate | Note |
|---|---|---|
| UI | `gpui-component =0.7.0` and its pinned GPUI (`gpui-pre =0.3.7`, imported as `gpui`) | §4.2 |
| Async (engine only) | `tokio` | |
| HTTP client | `reqwest` (`rustls-tls`, `stream`, `json`) | |
| HTTP server and WebSocket | `axum` (`ws` feature) | |
| HTML rewriting | `lol_html` | Stamping, bridge injection, `element_replace` |
| HTML parsing | `scraper` (html5ever) | Validation, dependency scan |
| CSS parsing | `lightningcss` | `var()` scan, scoping, literals |
| JS parsing | `oxc_parser`, `oxc_allocator` | Syntax validation only |
| SQLite | `rusqlite` (`bundled`) | |
| Serialization, schemas | `serde`, `serde_json`, `schemars` | |
| IDs, hashing | `uuid` (`v7`), `sha2` | |
| Errors, logs | `thiserror`, `anyhow` (binaries only), `tracing`, `tracing-subscriber` | |
| Filesystem | `notify`, `directories`, `tempfile` | |
| Secrets, browser | `keyring`, `open` | |
| Diff | `similar` | Changeset review |
| CLI | `clap` | |
| Tests | `insta`, `tempfile` | Golden files |
| Later | `pulldown-cmark`, `resvg`, `chromiumoxide`, a PPTX crate after the proof of concept, `gpui-wry` | |

Node.js is never required to build, run or render anything.

---

## 15. Engineering Principles

1. **Design system first.** All content generation consumes it.
2. **HTML is the canonical output.** There is no proprietary scene graph.
3. **AI-first, not editor-first.** Do not duplicate design-tool features.
4. **Real components, not screenshots.**
5. **Independent artifacts.** Everything stays portable and readable without Baymax Studio.
6. **Explicit changes.** AI changes are staged, validated, reviewable and reversible.
7. **Provider independence.** Business logic never depends on a particular model.
8. **Incremental delivery.** Build a working end-to-end slice before advanced features.
9. **Replaceable edges.** `Provider`, `PreviewHost` and `Exporter` are traits.
10. **Headless first.** The engine has no UI, the CLI matches the GUI, and every feature is testable without a display or a real model.

---

## 16. MVP Definition

> Create a design system → generate components → select a component → ask AI to modify it → reuse it in a generated interface.

**MVP scope:**

1. Storage core with changesets, revisions and recovery
2. DTCG tokens with themes and CSS emission
3. AI-generated foundations and components
4. Component showcase and dist build
5. Preview server with bridge and selection
6. Contextual AI editing with validation and rollback
7. Generation of a simple web interface with vendoring
8. CLI covering all of the above
9. GPUI shell: navigation, chat, selection card, changeset review, settings

**MVP acceptance test.** A single automated test, `tests/mvp_e2e.rs`, runs the full scenario headlessly with `MockProvider`:

1. Create a design system from a brief and accept it.
2. Generate a button and a card.
3. Select the button through a WebSocket test client.
4. Edit it ("more compact"), accept the change, and check that a revision is recorded.
5. Generate an interface that uses the button. It must pass validation and link the vendored `ds.css`.
6. Restore the previous revision of the button.
7. Run impact analysis on the button's token and check that the artifact is listed.

PPTX export, documents, sophisticated manual controls and the embedded webview are outside the MVP.

---

## 17. Definition of Success

A user can:

1. Describe a brand or product.
2. Generate a complete, coherent design system.
3. Inspect and refine its foundations and components.
4. Reuse it across multiple projects.
5. Generate interfaces, presentations and documents that follow it consistently.
6. Select any supported element and ask the AI to modify it.
7. Review, accept, reject and roll back changes.
8. Export content to portable formats.

> **Baymax Studio is a local-first AI design system environment that creates reusable visual languages and uses them to generate consistent digital content.**

---

## Appendix A — What changed from v1

| Area | v1 | v2 | Why |
|---|---|---|---|
| Name | Optimus Studio | Baymax Studio. Repository `baymax-studio`, GUI binary `baymax-studio`, CLI `bmstudio`. | Product name. The CLI is not called `bm` because that tool already exists on the dev machine. |
| Credentials | API key | Credential helper (`api_key_command`, for example `bm token --print`), refreshed after a 401 | Gateway tokens on the dev machine expire after 16 hours. |
| Preview / WebView | "Investigate" | WebSocket bridge, system browser in the MVP, gpui-wry later | GPUI webview embedding is experimental and supports only macOS and Windows. The WebSocket bridge works the same in any viewer. |
| GPUI | Unversioned | Pinned through gpui-component 0.7.0 → gpui-pre 0.3.7 | The official crate is stale and the upstream repository is moving. Without a pin the build is not reproducible. |
| Threading | Unspecified | Engine on its own Tokio runtime, connected by channels | GPUI does not run Tokio, and reqwest needs Tokio. |
| Tool names | `design_system.get_summary` | `ds_get_catalog` | Dots are invalid in OpenAI-style function names. |
| LiteLLM | "Integration" | OpenAI-compatible client to the existing LiteLLM gateway; tool calls for structure | Defines what "integration" means, without Python. |
| Component reuse | Implied | Class contract, compiled `ds.css`/`ds.js`, vendored per project | HTML cannot include components natively, and vendoring keeps projects portable. |
| Element IDs | `component-button-primary` | Per-node `data-ai-id` stamped by the engine, plus `data-ds-component` | A single ID for both meanings would repeat on every page. Instance and definition edits need different targets. |
| Patches | "Structured patch" | Changesets: unique find/replace, element replace, structural token edits; journaled commit | Concrete, testable and recoverable. |
| Tokens | "Inspired by conventions" | DTCG 2025.10 (stable), primitives, semantic tokens, theme overrides, contrast pairs | A real standard now exists, and themes need a semantic layer. |
| Validation | Bullet list | 22 named rules with codes and severities | Makes "consistency" testable. |
| Dependencies | `tokens` field written in metadata | Derived by parsing | Metadata written by the LLM drifts from the real source. |
| SQLite | Metadata store | Derived and rebuildable, kept outside projects | Avoids two sources of truth and keeps projects portable. |
| Revisions | "Filesystem snapshots" | Content-addressed store with a JSONL log | Simple, append-only and testable. |
| Preview security | "Isolated" | Loopback only, token, Host check, CSP, path containment, WebSocket message validation | Makes "isolated" concrete. |
| Testability | — | CLI parity, MockProvider, headless MVP end-to-end test | Required for unattended builds and continuous integration. |
| React components | — (non-goal) | Considered and rejected as the canonical format. React wrappers over the class contract may come later as an export target. | JSX needs a build step, makes mapping a click back to its source line much harder, and turns targeted edits into AST rewrites. If copied markup starts to drift, the upgrade path is light-DOM custom elements (`<ds-button>`), which still need no build step. |
