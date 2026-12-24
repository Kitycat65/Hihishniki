# backend/agent/AGENTS.md — ИИ-агент, безопасность и контракты

## 1. Принцип Human-in-the-loop (обязательные инварианты)

1. **Никаких прямых правок боевого сайта**: модель никогда не получает доступ к файловой системе, терминалу или Git. Она возвращает **только JSON** в строго заданной схеме.
2. **`handover_rule`**: запуск агента невозможен, пока `human_confirmed != True`, есть открытые критические вопросы (`unresolved_critical_questions`) или заявка помечена как запрещённая.
3. **`Staging → Review → Live`**: каждая попытка материализуется в изолированный staging-клон (`app/services/checked.py::materialize`), проверяется на соответствие подтверждённой карточке (`check_card`) и применяется в `live` только после отдельного подтверждения человека.

## 2. Запрещённые операции (`cards.py::forbidden`)

- `forbidden()` блокирует запросы на удаление, очистку, публикацию и выполнение команд.
- **Не удаляйте и не ослабляйте `forbidden()`**: на этом завязан обязательный сценарий кейса **T7** и тесты `test_clarify_scope.py` / `test_mvp.py`. Для возврата таких заявок на уточнение используется `app/services/clarify_scope.py`.

## 3. Поддерживаемые режимы редактора (`editors.py`, `start_mvp.py`, `start_gemini.py`)

- `TestEditor` (`test`) — детерминированный режим без ИИ и сети.
- `Ollama` (`local`) — локальная `qwen3:8b` на `127.0.0.1:11434`.
- `Qwen` (`tusur`) — университетский API ТУСУРа.
- `GeminiEditor` (`start_gemini.py`) — наследует `Ollama.propose`, читает `LLM_API_KEY` / `GEMINI_API_KEY` из локального `backend/.env` (не в Git).

## 4. Тестирование

```sh
cd backend
python -m unittest discover -s agent/tests -p "test_*.py" -v
```
