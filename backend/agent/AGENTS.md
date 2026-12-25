# backend/agent/AGENTS.md — AI Agent, Safety & Model Contracts

## 1. Human-in-the-loop Principles (Mandatory Invariants)

1. **No direct edits to the live site:** the model never gets filesystem, shell, or Git access. It returns **only flat JSON with string values** matching a strict schema (`editors.py::parse_proposal` + `unique_keys`; `CONVERSE_KEYS` in `dialogue.py` is also strictly `dict[str, str]`).
2. **`handover_rule`:** agent execution is blocked while `human_confirmed != True`, any `unresolved_critical_questions` remain open, or the request is flagged as forbidden.
3. **`Staging -> Review -> Live`:** every proposal is materialized into an isolated staging clone (`app/services/checked.py::materialize`), verified with `check_card`, and merged to `live` only after an explicit moderator confirmation.
4. **Live chat, dynamic questions & off-topic filtering (`dialogue.py`, `questions.py`):** `converse()` receives only the code-free catalog `build_site_catalog()`, and `questions.py` generates dynamic clarifying questions in strict mode. Turns flagged `off_topic` get the fixed server reply `OFF_TOPIC_REPLY`, remain in history, are excluded from model context, and never mutate the draft.

## 2. Forbidden Operations (`cards.py::forbidden`) & Form T3 (`operation="form"`)

- `cards.py` defines shared patterns `DELETE_PATTERN`, `PUBLISH_PATTERN` (`публику*`, `опубликов*`, `публикац*`, `депло*`), and `COMMAND_PATTERN` (`выполн*/запуст* команд`), imported directly by `app/services/clarify_scope.py` (synchronized regex). For `T7`, the rejection also explains that the training site has no user database.
- **Never remove or weaken `forbidden()`** and never emit `удал*` in auto-generated `acceptance_checks`.
- For case **T3** (`signup.html`), `cards.py` implements `SIGNUP_FIELDS`, `parse_form_answers()`, `parse_form_spec()`, `form_fields()`, and deterministic `expected_signup_html()` (removes selected fields, updates `*` in `<label>`, `const required = [...]`, `#rules` check, `#lessonSelect` guard, and validation error text).

## 3. Editor Modes, Shared Storage & Error Contract (`editors.py`, `examples.py`, `start_*.py`)

- `TestEditor` (`test`) — deterministic offline mode without AI/network (isolated storage `unified-test` / `defense-test`).
- `Qwen` (`qwen-api`, primary TUSUR engine `qwen4-35b-a3b` over TLS CA cert, configured in `backend/.env`) — delegates to `Ollama.propose()` (no raw `files` for `visual`, supports `BLOCK_LINES`).
- `Ollama` (`local-qwen3:8b`) — local `qwen3:8b` on `127.0.0.1:11434`.
- `GeminiEditor` (`gemini-api`, `start_gemini.py`) — inherits `Ollama.propose`, reads `LLM_API_KEY` / `GEMINI_API_KEY` from local `backend/.env` (git-ignored).
- **Shared storage & live-model switching:** `examples.py::resolve_storage_dir()` unifies live-model history under `unified-live` / `defense-live`; `seed_case_messages(..., defense=True)` loads verbatim T1–T8 cases from `backend/storage/case_data/messages.json`; `checked.py::modes_compatible()` allows switching between live models on confirmed cards while isolating `test`.
- **Unified error contract:** `generate()` must not run its own retry loops. Raise `EditorHTTPError(status, retry_after=...)` on HTTP failures and standard `TimeoutError` on timeouts so `checked.py::propose_with_retry` controls retries centrally without burning quota.

## 4. Testing

```sh
cd backend
python -m unittest discover -s agent/tests -p "test_*.py" -v
```
