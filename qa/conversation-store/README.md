# Модуль хранения и восстановления диалогов (`app.services.conversations`)

Независимый серверный модуль для долговременного хранения свободных диалогов по проектам в SQLite через SQLAlchemy Session. Не меняет существующие таблицы (`projects`, `tasks`, `attempts`, `audit_logs`), не запускает модель и не подтверждает правки.

## Подключение при интеграции (для координатора на Mac)

1. **Регистрация таблиц и индексов** — вызвать явно при старте приложения (например, внутри `lifespan` в `backend/app/moderator.py` сразу после `Base.metadata.create_all(bind=engine)`):
   ```python
   from app.services import conversations as conv

   conv.ensure_schema(engine)
   ```
   Вызов идемпотентен (`checkfirst=True`), не трогает существующие таблицы и не выполняется при импорте.

2. **Использование в маршрутах** — передавать обычную SQLAlchemy `Session`; `commit()` и `rollback()` всей транзакции принадлежат вызывающему коду:
   ```python
   from app.services import conversations as conv

   with write, SessionLocal() as db:
       dialog = conv.create_conversation(db, project_id, title)
       msg = conv.append_message(
           db, project_id, dialog["id"],
           role="user", text=body.text, kind="chat", client_id=body.client_id,
       )
       db.commit()
   ```

3. **Типизированные ошибки** (для маппинга в HTTP-коды в роутере):
   - `ConversationValidationError` → `422` (некорректные поля, пустой/слишком длинный текст, неверный `role`/`kind`, `task_id` не для `task_link`)
   - `ConversationNotFoundError` → `404` (проект, диалог или задача не найдены либо принадлежат другому проекту; чужие `id` не раскрываются)
   - `ConversationConflictError` → `409` (повторный `client_id` с отличающимся `text`/`role`/`kind`/`task_id`)

## Воспроизводимый запуск

Из корня репозитория (используется временная SQLite-база):

```powershell
.\backend\.venv\Scripts\python.exe -B qa/conversation-store/demo.py
cd backend
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p "test_conversations*.py" -v
```

## Соответствие договору

Все 7 функций (`ensure_schema`, `create_conversation`, `list_conversations`, `get_conversation`, `append_message`, `get_messages`, `get_context`) и структуры `Conversation`, `Message`, `MessagePage` строго соответствуют единому формату команды без изменений сигнатур.
