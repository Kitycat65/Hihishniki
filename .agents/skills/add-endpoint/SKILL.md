---
name: add-endpoint
description: Пошаговая процедура безопасного добавления нового API-эндпоинта в кабинет «Открытый город».
---

# Добавление API-эндпоинта

1. **Определите место:**
   - Эндпоинты уровня проекта (`/api/projects/{project_key}/*`) добавляйте в `backend/app/routers/projects.py` и регистрируйте в `backend/app/moderator.py::create_app` (только выбранные маршруты пробрасываются в авторизованный кабинет).
   - Эндпоинты жизненного цикла задачи (`/api/tasks/{tid}/*`) добавляйте в `backend/app/moderator.py::create_app`.
2. **Валидация и безопасность:**
   - Опишите входную Pydantic-модель с `model_config = ConfigDict(extra="forbid")` и явными `max_length` / `Literal`.
   - Любую мутацию БД или GitSandbox оборачивайте в `with write, SessionLocal() as db:`.
   - Проверьте, что middleware `guard` автоматически защищает маршрут (`x-mvp` + `Host`/`Origin`).
   - Не передавайте в LLM содержимое файлов сайта до подтверждения карточки (`handover_rule`).
3. **Фронтенд и документация:**
   - Добавьте типизированный вызов в `src/shared/api.ts` (только относительный путь `/api/...`, без `127.0.0.1`).
   - Опишите новый эндпоинт в `docs/agents/api-contracts.md`.
4. **Тесты:**
   - Добавьте интеграционный тест в `backend/tests/test_mvp.py` (или отдельный `test_*.py` с изоляцией `detach_app` + `engine.dispose`).
   - Прогоните `cd backend && python -m unittest discover -s tests -p "test_*.py"` и `npm run lint && npm run build`.
