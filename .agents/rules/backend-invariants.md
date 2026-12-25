---
trigger: glob
globs: backend/**/*.py, backend/app/preview_scripts/*.js
description: Core backend invariants for FastAPI, SQLite, GitSandbox, visual editor, preview scripts, and LLM retries
---

When editing files under `backend/`, strictly follow the rules in `backend/AGENTS.md` and `backend/agent/AGENTS.md`:

- Never remove or weaken `forbidden()` or the shared `DELETE_PATTERN` / `PUBLISH_PATTERN` / `COMMAND_PATTERN` constants in `backend/agent/cards.py` (mandatory `T7` case, synchronized with `clarify_scope.py`). Never emit Russian `удал*` words in auto-generated `acceptance_checks`.
- Never move chat archiving out of `ArchivedChat` into `tasks` columns (SQLite backward compatibility; keep `timeout=15` in `database.py`).
- All live models (`tusur`, `gemini`, `local`) share `unified-live` / `defense-live` storage (`resolve_storage_dir`) and are interchangeable via `modes_compatible()`; `test` mode always remains isolated.
- `Qwen.propose()` delegates to `Ollama.propose()` (no raw HTML `files` for `visual`, with `BLOCK_LINES`). Every JSON response from `Editor.generate()` (including `CONVERSE_KEYS`) must contain string-only values (`dict[str, str]`).
- Edit catalog card fields (title, date/place, price) directly in `catalog.js`, and bind `review_locations` to `lesson.html?id=<N>` (and `#signup` for `operation="form"`).
- Block `/questions` and `/clarify` (`409`) when a draft has `visual_edits`; preserve `visual_edits` / `visual` / `anchor` in `/dialogue` and exclude `off_topic` turns from model context.
- Support `copies` for both `content` and `style` (`background`/`text`/`frame`) in `visual.py` and `moderator.py` with mandatory `approved_targets` verification; keep image placement (`before`/`after`/`replace`), `align`, `width`, and drag offsets intact.
- Restrict `GitSandbox.delete_asset` / `DELETE /api/projects/{project_key}/assets` to tracked images only (`.png/.jpg/.jpeg/.gif/.webp/.svg`) with path validation and a Git commit.
- In `backend/app/preview_scripts/compare.js`, never put `!important` on animated `[data-review-current]` properties (`outline-color`, `box-shadow`).
- In `backend/app/preview_scripts/picker.js`, update `data-page-frame` via `toggleAttribute` on `nextQueued`, call `restoreQueued()` before `querySelectorAll`, preserve `stayingInline` during inline typing, and keep vertical drag bounds intact.
- Run LLM retries only in `checked.py::propose_with_retry` (never in `Editor.generate()`), honoring `Retry-After` and translating timeouts into `TimeoutError`.
- Before finishing, run `node --check backend/app/preview_scripts/*.js`, `cd backend && python -m unittest discover -s tests -p "test_*.py"`, and `python -m unittest discover -s agent/tests -p "test_*.py"`.
