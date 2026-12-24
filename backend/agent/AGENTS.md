# backend/agent/AGENTS.md — ИИ-агент, безопасность и контракты моделей

## 1. Принцип Human-in-the-loop (обязательные инварианты)

1. **Никаких прямых правок боевого сайта:** модель никогда не получает доступ к ФС, shell или Git. Она возвращает **только JSON** в строго заданной схеме (`editors.py::parse_proposal` + `unique_keys`).
2. **`handover_rule`:** запуск агента невозможен, пока `human_confirmed != True`, есть открытые критические вопросы (`unresolved_critical_questions`) или заявка помечена как запрещённая.
3. **`Staging → Review → Live`:** каждое предложение материализуется в изолированный staging-клон (`app/services/checked.py::materialize`), сверяется с `check_card` и попадает в `live` только после отдельного подтверждения модератора.

## 2. Запрещённые операции (`cards.py::forbidden`)

- `forbidden()` блокирует запросы на удаление, очистку, публикацию и выполнение команд.
- **Не удаляйте и не ослабляйте `forbidden()`:** на этом завязан обязательный сценарий кейса **T7** и тесты `test_clarify_scope.py` / `test_mvp.py`. Возврат таких заявок на уточнение реализован в `app/services/clarify_scope.py`.

## 3. Режимы редактора и обработка ошибок (`editors.py`, `start_mvp.py`, `start_gemini.py`)

- `TestEditor` (`test`) — детерминированный режим без ИИ и сети.
- `Ollama` (`local`) — локальная `qwen3:8b` на `127.0.0.1:11434`.
- `Qwen` (`tusur`) — университетский API ТУСУРа по TLS-сертификату.
- `GeminiEditor` (`start_gemini.py`) — наследует `Ollama.propose`, читает `LLM_API_KEY` / `GEMINI_API_KEY` из локального `backend/.env` (не в Git).
- **Единый контракт ошибок:** `generate()` не делает собственных ретраев. При HTTP-ошибке бросает `EditorHTTPError(status, retry_after=...)`, при таймауте — стандартный `TimeoutError`, чтобы `checked.py::propose_with_retry` централизованно управлял повторами и не сжигал квоту.

## 4. Тестирование

```sh
cd backend
python -m unittest discover -s agent/tests -p "test_*.py" -v
```
