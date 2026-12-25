# backend/agent/AGENTS.md — ИИ-агент, безопасность и контракты моделей

## 1. Принцип Human-in-the-loop (обязательные инварианты)

1. **Никаких прямых правок боевого сайта:** модель никогда не получает доступ к ФС, shell или Git. Она возвращает **только плоский JSON со строковыми значениями** в строго заданной схеме (`editors.py::parse_proposal` + `unique_keys`; `CONVERSE_KEYS` в `dialogue.py` также строго `dict[str, str]`).
2. **`handover_rule`:** запуск агента невозможен, пока `human_confirmed != True`, есть открытые критические вопросы (`unresolved_critical_questions`) или заявка помечена как запрещённая.
3. **`Staging → Review → Live`:** каждое предложение материализуется в изолированный staging-клон (`app/services/checked.py::materialize`), сверяется с `check_card` и попадает в `live` только после отдельного подтверждения модератора.
4. **Живой чат и оффтоп (`dialogue.py`):** `converse()` получает только код-фри каталог `build_site_catalog()`. Реплики `off_topic` получают фиксированный ответ сервера `OFF_TOPIC_REPLY`, сохраняются в истории, но исключаются из контекста модели и не изменяют черновик.

## 2. Запрещённые операции (`cards.py::forbidden`) и форма T3 (`operation="form"`)

- В `cards.py` определены единые константы `DELETE_PATTERN`, `PUBLISH_PATTERN` (`публику*`, `опубликов*`, `публикац*`, `депло*`), `COMMAND_PATTERN` (`выполн*/запуст* команд`), которые напрямую импортируются в `app/services/clarify_scope.py` (синхронный regex). Для `T7` дополнительно выдаётся пояснение об отсутствии базы пользователей у учебного сайта.
- **Не удаляйте и не ослабляйте `forbidden()`** и не используйте слова `удал*` в автогенерируемых `acceptance_checks`.
- Для сценария **T3** (`signup.html`) в `cards.py` реализованы `SIGNUP_FIELDS`, `parse_form_answers()`, `parse_form_spec()`, `form_fields()` и детерминированный эталон `expected_signup_html()` (убирает выбранные поля, обновляет `*` в `<label>`, `const required = [...]`, условие `#rules`, защиту `#lessonSelect` и текст ошибки валидации).

## 3. Режимы редактора, общее хранилище и обработка ошибок (`editors.py`, `examples.py`, `start_*.py`)

- `TestEditor` (`test`) — детерминированный режим без ИИ и сети (изолированное хранилище `unified-test` / `defense-test`).
- `Qwen` (`qwen-api`, основной движок ТУСУРа `qwen4-35b-a3b` по TLS-сертификату, конфиг из `backend/.env`) — делегирует `Ollama.propose()` (без лишнего `files` для `visual`, с `BLOCK_LINES`).
- `Ollama` (`local-qwen3:8b`) — локальная `qwen3:8b` на `127.0.0.1:11434`.
- `GeminiEditor` (`gemini-api`, `start_gemini.py`) — наследует `Ollama.propose`, читает `LLM_API_KEY` / `GEMINI_API_KEY` из локального `backend/.env` (не в Git).
- **Общее хранилище и переключение живых моделей:** `examples.py::resolve_storage_dir()` объединяет историю живых моделей в `unified-live` / `defense-live`; `seed_case_messages(..., defense=True)` загружает дословные T1–T8 из `backend/storage/case_data/messages.json`; `checked.py::modes_compatible()` разрешает переключение между живыми моделями на подтверждённых карточках, изолируя `test`.
- **Единый контракт ошибок:** `generate()` не делает собственных ретраев. При HTTP-ошибке бросает `EditorHTTPError(status, retry_after=...)`, при таймауте — стандартный `TimeoutError`, чтобы `checked.py::propose_with_retry` централизованно управлял повторами и не сжигал квоту.

## 4. Тестирование

```sh
cd backend
python -m unittest discover -s agent/tests -p "test_*.py" -v
```
