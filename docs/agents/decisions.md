# Architectural Decision Records (ADR)

Concise reference for developers, AI agents, and technical defense. Captures why key design decisions were made so future sessions do not accidentally regress them.

## ADR-01 · No Filesystem Access for the AI Agent (`Staging -> Review -> Live`)
- **Decision:** the LLM never gets direct filesystem, shell, or Git access. It accepts a confirmed card and returns strictly validated flat JSON (`backend/agent/editors.py`). Materialization runs inside an isolated staging clone (`backend/app/services/checked.py`), and only an explicit "Accept" click commits to `live`.
- **Rationale:** enforces Human-in-the-loop, mitigates prompt injection in site HTML, and prevents unauthorized edits to unrelated files.

## ADR-02 · SQLite Schema & Separate `ArchivedChat` Table
- **Decision:** `AuditLog` links to `Task` (`task_id`, nullable) and `Project` (`project_id`), not `Attempt`. Chat archiving is stored in a dedicated `archived_chats (task_id PK FK)` table instead of adding a column to `tasks`.
- **Rationale:** `AuditLog` captures both project-level events (ZIP/asset uploads) and task lifecycle events. A separate `archived_chats` table lets `Base.metadata.create_all()` upgrade existing SQLite databases safely without manual `ALTER TABLE` migrations.

## ADR-03 · Edit Catalog Cards Directly in `catalog.js`
- **Decision:** editing card fields (title, date/place, price) on `index.html` mutates the corresponding `LESSONS` entry in `catalog.js` rather than injecting static HTML into `index.html`.
- **Rationale:** both `index.html` and `lesson.html` render cards from `catalog.js`, and the Free filter checks `lesson.price === 0`. Editing the single source of truth keeps all pages and filters consistent; Before/After highlights bind to `lesson.html?id=<N>`.

## ADR-04 · Container-Relative Pixel Positioning + Unified `1280px` Viewport
- **Decision:** free drag positions are stored in integer pixels relative to a stable container (`main`/`header`/`footer`, fallback `body`) without `transform: translate(-x%,-y%)`. All 3 preview panes (`VisualPicker`, `PreviewPair`, `TaskBoard`) share `src/shared/previewViewport.ts` with a `1280px` default width.
- **Rationale:** `main` is centered with `max-width: 960px` and `.catalog` reflows from 3 columns to 2 on narrower viewports. Body-relative percentages caused elements to drift in side-by-side comparison and on wide monitors.

## ADR-05 · Preserve `forbidden()` for Case `T7`
- **Decision:** the forbidden-operation filter (`удал*`, `очист*`, `публику*`, `выполн* команд`) in `backend/agent/cards.py` remains mandatory and routes matched requests to scope clarification (`clarify_scope.py`).
- **Rationale:** core security requirement of the "Open City" case (`T7` and `test_clarify_scope.py`).

## ADR-06 · CSS Variables for Dual Themes (Dark Orange + Light Teal)
- **Decision:** all UI styles must use `var(--theme-..., #dark-fallback)` from `src/styles/theme.css`. No hardcoded dark or orange hex colors in light teal mode.
- **Rationale:** hardcoded colors break contrast and visual consistency when switching themes (especially in mobile drawers, folder popovers, and mode switchers).

## ADR-07 · Dedicated Full-Screen Project Journal & Version Tree Tab
- **Decision:** moved the journal out of a task modal into a full-screen project-level tab (`src/features/projects/Journal.tsx`) with two views: Version Tree (`/journal` + `/diff/{hash}`) and Project Journal (`/events`, green Admin / blue AI agent).
- **Rationale:** a single-task modal cannot show overall site history or commit transitions across multiple edits and rollbacks.

## ADR-08 · Batched Visual Edits (`visual_edits`), Unified 6 Tabs & Reload-Free Live Preview
- **Decision:** the `VisualPicker` toolbar exposes 6 universal tabs (`style`, `move`, `content`, `image`, `background-image`, `block`; legacy duplicate tabs removed and hints mapped to `content`/`style`). Up to 16 edits per site revision can be queued with unified `Single card / All N` + `More matches` selection for `content` and `style`, full image placement options (`before`/`after`/`replace`, `align`, `width`, drag offset), all-element dragging with vertical bounds, and lesson targeting (`body:has(#lesson > a[href$="?lesson=<id>"])`). The `iframe` stays mounted across tab switches, drafts are isolated per mode, page scope resets on page switch, and queued edits render live in `picker.js` (`queuedStyle` + `queuedPreview` + `[data-queued]`). `transferQueued` merges the active draft by `editKey()` and preserves user `acceptance_checks` in `strict` mode. Server compilation (`compile_visual_batch`) is deterministic (`content` -> `block`/`image` bottom-up -> offset rebase -> `style`/`move`). `/questions` and `/clarify` return `409` when `visual_edits` exist, while `/dialogue` preserves them.
- **Rationale:** eliminates creating a separate chat per property change, prevents iframe reloads/preview loss when switching tabs, prevents CSS selector drift after insertions, and saves LLM quota on explicit visual edits.

## ADR-09 · Single LLM Retry Layer Honoring `Retry-After`
- **Decision:** all retries for transient `429`/`503`/timeout errors live exclusively in `backend/app/services/checked.py::propose_with_retry`. `Editor.generate()` makes exactly 1 HTTP request, parses `Retry-After` into `EditorHTTPError` (fail-fast when `retry_after > 10s`), and maps `httpx.TimeoutException` to `TimeoutError`.
- **Rationale:** nested retries (`3x3 = 9` calls) burned API quota and held the global `Lock` for 14+ seconds under rate limiting.

## ADR-10 · Optional `--public-host`, Persistent Token & Orange Pi Deployment
- **Decision:** by default the server binds strictly to `127.0.0.1`. For Orange Pi deployment, `--bind`, `--public-host` (exact hosts + single-level wildcard `*.trycloudflare.com` with same-origin `Origin` checks), and `OPEN_CITY_ACCESS_TOKEN` from `.env` are supported. The frontend is built on the dev PC and uploaded via `deploy_opi.py`.
- **Rationale:** keeps local development/tests locked down while enabling live demos from a 2 GB RAM Orange Pi without Node.js on the board or URL churn across reboots.

## ADR-11 · Controlled Asset Library Deletion (`DELETE /assets`)
- **Decision:** moderators can delete uploaded images from the Site Overview gallery (`DELETE /api/projects/{project_key}/assets?path=...`). Protected by `guard`, restricted strictly to tracked image files (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, `.svg`) inside the sandbox with path-traversal validation, recorded as a Git commit (`GitSandbox.delete_asset`) and an `asset_deleted` `AuditLog` entry.
- **Rationale:** enables safe asset cleanup with full auditability and rollback without granting the AI agent file-deletion permissions.

## ADR-12 · Unified Live-Model Storage (`unified-live` / `defense-live`) & Shared `Qwen.propose`
- **Decision:** all live models (`Qwen TUSUR`, `Gemini API`, local `Ollama`) share `unified-live` (with one-time auto-migration from the newest legacy `unified-*` folder) and `defense-live` under `--defense`, while `test` stays isolated (`unified-test` / `defense-test`). Compatibility on `/run` and `/examine` uses `modes_compatible()`. `Qwen.propose()` delegates to `Ollama.propose()` (no raw HTML `files` for `visual`, uses `BLOCK_LINES`), and `materialize()` compares `#RRGGBB` case-insensitively.
- **Rationale:** switching away from an unavailable LLM must not split or lose task/project history; shared `propose` and case-insensitive hex matching eliminated false sandbox mismatches on `Qwen TUSUR`.

## ADR-13 · Live Catalog Chat (`off_topic`), Strict-Mode Chat/Questions & Deterministic Form T3 (`operation="form"`)
- **Decision:** `/dialogue` runs `converse()` over the code-free `build_site_catalog()` using a string-only JSON schema (`CONVERSE_KEYS`) and server-side `off_topic` filtering (`OFF_TOPIC_REPLY` is excluded from model context and never mutates drafts); strict mode additionally supports strict AI chat, dynamic clarifying questions (`backend/agent/questions.py`), direct strict-card editing, and all visual edits. Case **T3** (`signup.html`) uses deterministic `operation="form"` (`cards.py::expected_signup_html`, `checked.py`, `review.py`, `visual.py`) to remove selected fields, update `*` in `<label>`, `const required`, `#rules` validation, `#lessonSelect` guard, and error text.
- **Rationale:** delivers natural conversation without forcing the visual editor and covers all 8 benchmark cases (T1–T8) end-to-end with byte-level sandbox safety.
