# API & postMessage Contracts

## 1. Auth & Security Headers (`backend/app/moderator.py::guard`)

- Every `POST`/`PUT`/`DELETE` request and every `/api/*` request must include `x-mvp: <access_token>`.
- `Host` is validated against `127.0.0.1:<port>` (plus optional `--public-host` / `OPEN_CITY_PUBLIC_HOSTS` patterns).
- `Origin` (when present) must match `http(s)://<Host>` (`Origin: null` is allowed only for sandboxed `/view/*` previews).

## 2. Core REST Endpoints

### Cabinet & Projects
- `GET /api/home` — project list, editor mode, example requests, tasks, and `archived_tasks`.
- `POST /api/projects/upload` — import a `.zip` static site archive (disabled under `--defense`).
- `GET /api/projects/{project_key}` — project metadata.
- `GET /api/projects/{project_key}/stats` — task, attempt, and rollback metrics.
- `GET /api/projects/{project_key}/journal` — Git commit tree for the project.
- `GET /api/projects/{project_key}/events` — unified project event stream (Admin + AI agent).
- `GET /api/projects/{project_key}/diff/{commit_hash}` — diff of a commit against current `HEAD`.
- `POST /api/projects/{project_key}/assets` — upload an image asset (`preview_url` is prefixed with `/view/{key}`).
- `DELETE /api/projects/{project_key}/assets?path=<rel_path>` — delete a tracked image asset with path/extension validation and a `GitSandbox` commit (`404` if missing, `422` for non-images or path traversal).
- `GET /api/projects/{project_key}/report` — customer report payload for accepted tasks.

### Tasks (`Task` & `Attempt`)
- `POST /api/tasks` — create a task (`text`, `project_id`, `request_mode: "free" | "strict"`, `photo`, optional `acceptance_checks`; explicit empty `acceptance_checks` in `strict` mode returns `422`).
- `GET /api/tasks/{tid}` — full task card, version history, attempts, dialogue, `visual_edits`, `locations`, `scope_clarification`, `scope_extension`.
- `POST /api/tasks/{tid}/archive` — archive or restore (`{ "archived": true | false }`).
- `GET /api/tasks/{tid}/elements?unified=true` — catalog of available pages, elements (including card `context`), images, and lessons (`lesson.html?id=N`) for `VisualPicker`.
- `POST /api/tasks/{tid}/save` — save task draft (`Fields`, `operation`: `label | color | typo | year | filter | form | visual`, including `visual` or `visual_edits`; `copies` supported for `content` and `style`: `background`/`text`/`frame`; image placement supports `before`/`after`/`replace`, `align`, `width`, drag offset).
- `POST /api/tasks/{tid}/confirm` — confirm edit boundaries (`human_confirmed = True`, validates `acceptance_checks`, `approved_targets` for `content`/`style` with `copies`, `parse_form_spec` for `operation="form"`, and `forbidden()`).
- `POST /api/tasks/{tid}/edit` — revoke confirmation to edit the card (`confirmed`/`rejected` -> `draft`).
- `POST /api/tasks/{tid}/decline` — permanently decline a task from `draft`, `confirmed`, `review`, or `rejected` (`reason` 3–1500 chars). Sets status to `declined` and rejects any pending review attempt.
- `POST /api/tasks/{tid}/dialogue` — live dialogue (free and strict modes) preserving `visual_edits` / `visual` / `anchor`. Turns with `off_topic: true` remain visible in history, are excluded from model context, and never mutate the card.
- `POST /api/tasks/{tid}/clarify` and `POST /api/tasks/{tid}/questions` — card clarification and dynamic questions (`backend/agent/questions.py`); return `409` if `visual`, `visual_edits`, or `anchor` is already set (`/clarify` also enforces `forbidden()`).
- `POST /api/tasks/{tid}/pick-tool` and `POST /api/tasks/{tid}/block-draft` — advisory tool suggestion and block draft (available for any live model where `editor.mode != "test"`).
- `POST /api/tasks/{tid}/return-for-clarification` and `POST /api/tasks/{tid}/clarify-scope` — return a forbidden request for clarification (with missing-user-DB explanation for T7 and synced regex from `cards.py`) and create a linked follow-up task.
- `GET /api/tasks/{tid}/scope-extension/candidates` and `POST /api/tasks/{tid}/scope-extension/{request|cancel|approve}` — negotiate file-scope expansion to additional files.
- `POST /api/tasks/{tid}/run` — generate staging attempt (checks `modes_compatible()`: live models are interchangeable, mixing with `test` returns `409`).
- `POST /api/tasks/{tid}/{aid}/review` — fetch automated checks (including `signup.html` checks for `operation="form"`), acceptance token, and preview URLs.
- `POST /api/tasks/{tid}/{aid}/examine` — advisory independent diff review by a live model (checked via `modes_compatible()`).
- `POST /api/tasks/{tid}/{aid}/accept` — apply staging patch to `live` (`token`, `reviewed_files`, `marks`).
- `POST /api/tasks/{tid}/{aid}/reject` — reject an attempt with moderator feedback.
- `POST /api/tasks/{tid}/rollback/preview` (alias `/undo`), `rollback/confirm` (alias `/restore`), and `rollback/undo/{preview|confirm}` — two-step rollback and undo-rollback.

### Sandboxed Preview
- `GET /view/{key}/preview/{live|staging}/{owner}/{name:path}?pick=1&compare=1&measure=1` — serve site files inside a sandboxed `iframe`.

## 3. `window.postMessage` Channels (iframe <-> React)

- **`channel: 'visual'`** (`src/features/editor/VisualPicker.tsx` <-> `backend/app/preview_scripts/picker.js`):
  - Parent -> iframe: `{ channel: 'visual', targets?, focus?, moving?, insertOnly?, id, effect, copies, queuedIds, queuedPreview, hoverCopy, free, position, original, wholePage, color, scroll, preview }`, where each `queuedPreview` item is `{ id, effect, after, layout?, copies?, wholePage? }`.
  - iframe -> parent: `{ channel: 'visual', ready }`, `{ id }`, `{ id, caption }`, `{ id, position, bounds }`, `{ bounds }`, `{ cancel }`, `{ lowContrast }`, `{ contextMenu }`.
- **`channel: 'compare'`** (`src/features/review/PreviewPair.tsx` <-> `backend/app/preview_scripts/compare.js`):
  - Parent -> iframe: `{ channel: 'compare', action: 'init' | 'highlight' | 'focus' | 'scroll', selectors, next, enabled, right, index, ratio }`.
  - iframe -> parent: `{ channel: 'compare', ratio }`, `{ count }`, `{ navigate }` (internal link navigation preserving `?compare=1`).
- **Measurements `measure.js`** (`src/features/review/PageCheck.tsx` <-> `backend/app/preview_scripts/measure.js`, `?measure=1&check=label|color|filter`):
  - iframe -> parent: `{ kind: 'page-check', width, overflow, buttons?: [{ id, href, title, label, color }], lessons?: [{ id, price, title }], filtered?, restored? }`.
