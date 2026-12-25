# System Architecture ("Open City")

## 1. High-Level Diagram

```text
[Browser / React 19 SPA (dist/)]
        │  REST (/api/*) + header x-mvp
        │  Sandboxed iframes (/view/{key}/preview/{live|staging}/*)
        ▼
[FastAPI Cabinet (backend/app/moderator.py)]
   ├── Middleware guard (Host / Origin / x-mvp / CSP)
   ├── SQLite (SQLAlchemy): Project, Task, Attempt, AuditLog, ArchivedChat
   ├── Visual Compiler (app/services/visual.py + placement.py)
   ├── Agent Bridge & Checked Runner (app/services/checked.py)
   │      └── Editors (backend/agent/editors.py): Test / Ollama / Qwen TUSUR / Gemini API
   └── GitSandbox (app/services/git_sandbox.py)
          ├── storage/projects/<slug>   (live Git repo)
          ├── storage/staging/<id>      (isolated staging clones)
          └── storage/originals/<slug>  (original snapshot)
```

## 2. Edit Lifecycle (Human-in-the-loop)

1. **Draft (`POST /api/tasks`)**: a task is created in Free mode (live `converse()` chat over code-free `build_site_catalog()` with `off_topic` filtering) or Strict mode (engineering spec card with mandatory acceptance criteria, strict-mode AI chat, dynamic clarifying questions via `agent/questions.py`, direct card filling, and full visual-editor support); moderators can refine via `/dialogue`, `/clarify`, `/questions`, or `VisualPicker`.
2. **Confirm (`POST /api/tasks/{id}/confirm`)**: the moderator explicitly confirms edit boundaries (files, expected result, acceptance criteria). Execution is blocked without `human_confirmed == True` or whenever `forbidden()` or unresolved critical questions exist (`handover_rule`).
3. **Run -> Staging (`POST /api/tasks/{id}/run`)**:
   - For text, style, single-target, and form (`operation="form"`, `signup.html`) edits, the selected `Editor` returns flat JSON only (no filesystem or Git access). Live models (`Qwen TUSUR`, `Gemini API`, `Ollama`) share unified storage (`unified-live` / `defense-live`) via `modes_compatible()`, while `test` stays isolated.
   - For batched `visual_edits`, the server deterministically compiles the confirmed batch (`compile_visual_batch`).
   - Output is materialized into an isolated staging clone, checked by `check_card`, and stored as an `Attempt` in `review` state.
4. **Review (`POST /api/tasks/{id}/{attempt_id}/review`)**: generates automated checks, code diff, and URLs for synchronized Before / After comparison (`PreviewPair` + `compare.js`).
5. **Accept / Reject / Rollback**:
   - `accept` atomically applies the staging patch to the `live` repository in one Git commit (requires `reviewed_files` for multi-file edits).
   - `reject` returns the task to `draft` with moderator feedback.
   - `rollback/preview` + `rollback/confirm` perform a two-step selective revert (`git revert`) with preview.

## 3. Preview Security

- `live` and `staging` previews are served via `/view/{random_preview_key}/preview/...` under strict `Content-Security-Policy` (`sandbox allow-scripts; connect-src 'none'; form-action 'none'`).
- Preview scripts from `backend/app/preview_scripts/` (`picker.js`, `compare.js`, `measure.js`) are injected only into HTTP preview responses and never written to site files.

## 4. Orange Pi 3 LTS Deployment

- Target directory on board: `/opt/hihishniki` (pre-built `dist/` is uploaded from the dev PC via `deploy_opi.py`; Node.js is not required on the board).
- Board `systemd` services:
  - `open-city-gemini.service` (port `8786`, live LLM via local `xray` proxy `127.0.0.1:10809`),
  - `open-city-test.service` (port `8787`, offline fallback without AI),
  - `open-city-tunnel.service` (`cloudflared` HTTPS tunnel to `127.0.0.1:8786`),
  - `open-city-discord-bot.service` (team task-routing bot `#общие-задачи` -> `#к-фронту` / `#к-бэку`).
- The persistent access token lives only in `/opt/hihishniki/backend/.env` (`OPEN_CITY_ACCESS_TOKEN`, `chmod 600`).
