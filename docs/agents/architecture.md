# Архитектура системы «Открытый город»

## 1. Высокоуровневая схема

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
   │      └── Editors (backend/agent/editors.py): Test / Ollama / Qwen ТУСУР / Gemini API
   └── GitSandbox (app/services/git_sandbox.py)
          ├── storage/projects/<slug>   (live Git repo)
          ├── storage/staging/<id>      (изолированные staging-клоны)
          └── storage/originals/<slug>  (исходный снимок)
```

## 2. Жизненный цикл правки (Human-in-the-loop)

1. **Draft (`POST /api/tasks`)**: создаётся задача из свободного чата (живой диалог `converse()` по код-фри каталогу `build_site_catalog()` с фильтрацией `off_topic`) или строгой формы (инженерный бланк с обязательными критериями); при необходимости запускается диалог уточнения (`/dialogue`, `/clarify`, `/questions`) или открывается интерактивный редактор (`VisualPicker`).
2. **Confirm (`POST /api/tasks/{id}/confirm`)**: модератор явно подтверждает границы правки (файлы, ожидаемый результат, критерии приёмки). Без `human_confirmed == True` и при наличии `forbidden()` или открытых вопросов запуск агента невозможен (`handover_rule`).
3. **Run → Staging (`POST /api/tasks/{id}/run`)**:
   - Для одиночных, текстовых, стилевых и формовых (`operation="form"`, `signup.html`) правок вызывается выбранный `Editor` (возвращает только плоский JSON, без доступа к ФС и Git). Переключение между живыми моделями (`Qwen ТУСУРа`, `Gemini API`, `Ollama`) работает на едином хранилище (`unified-live` / `defense-live`) через `modes_compatible()`, а `test` остаётся изолированным.
   - Для пакетного списка `visual_edits` сервер детерминированно компилирует подтверждённый пакет (`compile_visual_batch`).
   - Результат материализуется в изолированный staging-клон, сверяется с `check_card` и сохраняется как `Attempt` в статусе `review`.
4. **Review (`POST /api/tasks/{id}/{attempt_id}/review`)**: генерируются автоматические проверки, diff кода и URL для синхронного сравнения «Было / Стало» (`PreviewPair` + `compare.js`).
5. **Accept / Reject / Rollback**:
   - `accept` атомарно применяет staging-патч в `live`-репозиторий одним Git-коммитом (для мультифайловых правок требует `reviewed_files`).
   - `reject` возвращает задачу в `draft` с замечанием модератора.
   - `rollback/preview` + `rollback/confirm` выполняют двухшаговый выборочный откат (`git revert`) с предварительным просмотром.

## 3. Безопасность предпросмотра

- `live` и `staging` отдаются через `/view/{random_preview_key}/preview/...` со строгим `Content-Security-Policy` (`sandbox allow-scripts; connect-src 'none'; form-action 'none'`).
- Инжекты из `backend/app/preview_scripts/` (`picker.js`, `compare.js`, `measure.js`) подклеиваются только в HTTP-ответ превью и никогда не попадают в файлы сайта.

## 4. Деплой на Orange Pi 3 LTS

- Рабочий каталог на плате: `/opt/hihishniki` (собранный `dist/` доставляется с ПК через `deploy_opi.py`, Node.js на плате не требуется).
- Основные `systemd`-сервисы на плате:
  - `open-city-gemini.service` (порт `8786`, Gemini API через локальный `xray` `127.0.0.1:10809`),
  - `open-city-test.service` (порт `8787`, оффлайн-резерв без ИИ),
  - `open-city-tunnel.service` (`cloudflared` HTTPS-туннель на `127.0.0.1:8786`),
  - `open-city-discord-bot.service` (командный бот маршрутизации задач `#общие-задачи` → `#к-фронту` / `#к-бэку`).
- Постоянный токен доступа хранится только в `/opt/hihishniki/backend/.env` (`OPEN_CITY_ACCESS_TOKEN`, `chmod 600`).
