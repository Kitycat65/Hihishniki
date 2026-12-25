# backend/AGENTS.md — Backend Rules & Architecture

Stack: **FastAPI**, **SQLAlchemy + SQLite**, **GitSandbox** (isolated Git repositories and staging clones). Full endpoint contracts live in [`../docs/agents/api-contracts.md`](../docs/agents/api-contracts.md).

## 1. `backend/` Layout

- `start_mvp.py`, `start_gemini.py` — cabinet entrypoints (`test`, `local`, `tusur`, `gemini`, `--defense`, `--bind`, `--port`, `--public-host`, `OPEN_CITY_ACCESS_TOKEN`). Do not move them: `run.py`, `qa/`, and Orange Pi `systemd` units depend on them. All live models (`tusur`, `local`, `gemini`) share unified storage (`unified-live` / `defense-live`, `agent/examples.py::resolve_storage_dir` with auto-migration of `unified-*`), while test mode stays isolated (`unified-test` / `defense-test`). `--defense` seeds verbatim T1–T8 cases from `backend/storage/case_data/messages.json` (`seed_case_messages`).
- `app/moderator.py` — main cabinet router, `guard` middleware (`Host`, `Origin`, `x-mvp`, CSP), task lifecycle (free and strict modes, including strict-mode AI chat, dynamic questions, direct strict-card fill, and all visual edits), and `/view/{key}/preview/*` routes. Model compatibility on `/run` and `/examine` is checked via `modes_compatible()` (switching between live models is allowed; mixing with `test` is blocked).
- Permanently declining a task (`declined`) closes any pending review attempt and scope-extension request. Accepted edits must use rollback.
- `app/models.py`, `app/database.py` — SQLite schema (`Project`, `Task`, `Attempt`, `AuditLog`, `ArchivedChat`) with `timeout=15` for safe shared live storage access.
- `app/routers/projects.py` — `.zip` upload, `/stats`, Git journal `/journal`, event stream `/events`, `/diff/{commit_hash}`, and asset management `POST /assets` and `DELETE /assets?path=...` (tracked images only with path validation, `AuditLog` `asset_deleted`, and Git commit via `GitSandbox.delete_asset`).
- `app/services/visual.py` — HTML/catalog parser (`Elements`, including card `context` for duplicate buttons), `compile_visual_batch`, patch generation (`style`, `content`, `image` with `before`/`after`/`replace`, `align`, `width`, drag offset, `background-image`, `block`, `move`), `copies` support (up to 15 targets with `approved_targets`) for `content` and `style` (`background`/`text`/`frame`), `review_locations` (including `#signup` for `operation="form"`), and lesson targeting `lesson.html?id=N`.
- `app/services/checked.py` — generation orchestrator, single retry layer `propose_with_retry` (respects `Retry-After` and `TimeoutError`), `modes_compatible()`, materialization (`operation="form"` for `signup.html`, case-insensitive `#RRGGBB` comparison for `visual`), and `check_card` verification.
- `app/services/placement.py` — element positioning (`Left Xpx, top Ypx` / Russian `Слева Xpx, сверху Ypx` relative to a stable container, plus slots inside blocks).
- `app/services/git_sandbox.py`, `app/services/site_archive.py` — Git sandbox, ZIP import (tracks actual decompressed bytes `MAX_EXPANDED_BYTES`), staging clones, commits, two-step rollback (`git revert`), and undo-rollback.
- `app/services/chat_plan.py`, `clarify_scope.py`, `scope_extension.py` — chat planner (`plan`, `plan_photo`, live-chat server validation `resolve_chat_proposal`, `normalize_acceptance_checks`, `merge_acceptance_checks`), forbidden-request clarification, and file-scope extension. In live modes, `/dialogue` calls `agent/dialogue.py::converse` with code-free `build_site_catalog` (no raw HTML/code) to support natural conversation and draft refinement directly in chat without forcing the visual editor.
- Standalone service packages (unit-tested, not yet wired into `moderator.py`): `app/services/conversations/`, `app/services/criterion_review/`, `app/services/site_map/`.
- Any live-chat turn flagged as `off_topic` gets a fixed server reply, stays visible in dialogue history, is excluded from model context, and does not mutate the draft.
- `app/preview_scripts/` — `picker.js`, `compare.js`, `measure.js`: scripts injected **only** into sandboxed preview responses (`?pick=1`, `?compare=1`, `?measure=1`), never written into site files.

## 2. Critical Invariants — DO NOT BREAK

1. **`guard` Security (`moderator.py::create_app`):**
   - By default (`allowed_hosts=None`), strictly allows `127.0.0.1:<port>`.
   - External hosts (`--public-host` / `OPEN_CITY_PUBLIC_HOSTS`) are validated via `_host_allowed` (exact match or single-level wildcard `*.domain` with safe characters) + strict same-origin `Origin` check + constant-time `x-mvp` header check.
2. **DB Schema & Backward Compatibility (`models.py`):**
   - `AuditLog` links to `Task` (`task_id`, nullable) and `Project` (`project_id`), not `Attempt`.
   - Chat archiving lives in a separate **`ArchivedChat(task_id PK FK)`** table so `Base.metadata.create_all()` works safely on existing SQLite databases without `ALTER TABLE`.
3. **Catalog (`catalog.js`) & Individual Lessons (`lesson.html?id=N`):**
   - Card fields (title, date/place, price) are edited directly in `catalog.js` so the Free filter (`lesson.price === 0`) keeps working and `lesson.html` stays in sync.
   - `review_locations` binds to the specific `lesson.html?id=<N>`.
4. **Batch Visual Edits (`visual_edits`):**
   - A task card accepts up to 16 edits per site revision; phases in `compile_visual_batch`: `content` -> `block`/`image` (from end of file) -> offset rebase (`markup_offsets`) -> `style`/`move`.
   - `/questions` and `/clarify` reject drafts that already have `visual_edits` (`409`) to avoid overwriting saved edits; `/dialogue` allows continuing chat after rejection / "Edit card" without clobbering `visual_edits` / `visual` / `anchor`.
   - Acceptance requires `reviewed_files` covering every changed file.
5. **Pixel Positioning (`placement.py`):**
   - Free drag positioning is stored in integer pixels relative to `main`/`header`/`footer` (fallback `body`) without `transform: translate(-@x%,-@y%)`. Legacy `%` format remains supported for backward compatibility.
6. **Preview Scripts (`app/preview_scripts/`):**
   - In `compare.js`, **never put `!important`** on `outline-color`, `outline-width`, or `box-shadow` for `[data-review-current]` — it kills `@keyframes` pulsing.
   - In `picker.js`, each `renderSelection()` updates `data-page-frame` via `toggleAttribute` on `nextQueued`, rebuilds queued edit layers (`queuedStyle`, `restoreQueued()`, `allById`, `[data-queued]`), enforces vertical bounds on drag, and preserves `stayingInline` during continuous inline typing.
   - In `visual.py`, `Elements` sets `insert` on `h1..h6`, `p`, `div.notice`, `#catalog`, `#lesson`, `footer` (verified by `test_visual_static_markup`).
7. **Retries, Response Format & LLM Switching (`editors.py`, `start_gemini.py`, `checked.py`):**
   - The single retry layer is `checked.py::propose_with_retry`. Never add inner retry loops inside `Editor.generate()`; raise `EditorHTTPError(status, retry_after=...)` on `429`/`503` (fail-fast when `retry_after > 10s`) and translate `httpx.TimeoutException` to `TimeoutError`.
   - `Qwen.propose()` delegates to `Ollama.propose()` (no raw `files` for `visual`, supports `BLOCK_LINES`). All JSON responses from `Editor.generate()` (including `CONVERSE_KEYS`) must contain strictly string values (`dict[str, str]`).
   - Auto-generated card texts (`change`, `expected_result`, `acceptance_checks`) must never contain Russian words matching `forbidden()` (`удал*`, etc.).

## 3. Testing

```sh
cd backend
python -m unittest discover -s tests -p "test_*.py" -v
```

*(On Windows without Developer Mode, `agent/tests/test_agent.py::test_symlink` auto-skips via `skipTest` on `WinError 1314`; on Linux CI, 100% of tests pass.)*
