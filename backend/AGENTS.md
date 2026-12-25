# backend/AGENTS.md — Правила и архитектура бэкенда

Стек: **FastAPI**, **SQLAlchemy + SQLite**, **GitSandbox** (изолированные Git-репозитории и staging-клоны). Подробные контракты эндпоинтов — в [`../docs/agents/api-contracts.md`](../docs/agents/api-contracts.md).

## 1. Структура `backend/`

- `start_mvp.py`, `start_gemini.py` — точки входа кабинета (`test`, `local`, `tusur`, `gemini`, `--defense`, `--bind`, `--port`, `--public-host`, `OPEN_CITY_ACCESS_TOKEN`). Не переносите их: на них завязаны `run.py`, `qa/` и `systemd` на Orange Pi. Все живые модели (`tusur`, `local`, `gemini`) разделяют общее хранилище (`unified-live` / `defense-live`, `agent/examples.py::resolve_storage_dir` с автомиграцией `unified-*`), а тестовый режим остаётся изолированным (`unified-test` / `defense-test`). В `--defense` загружаются дословные T1–T8 из `backend/storage/case_data/messages.json` (`seed_case_messages`).
- `app/moderator.py` — главный роутер кабинета, middleware `guard` (проверка `Host`, `Origin`, `x-mvp`, CSP), жизненный цикл задачи и маршруты `/view/{key}/preview/*`. Совместимость моделей при `/run` и `/examine` проверяется через `modes_compatible()` (переключение между живыми моделями разрешено, смешивание с `test` запрещено).
- Окончательная отмена задачи (`declined`) закрывает ожидающую приёмки попытку и запрос на расширение области. Для принятой правки используется откат.
- `app/models.py`, `app/database.py` — SQLite-схема (`Project`, `Task`, `Attempt`, `AuditLog`, `ArchivedChat`) с `timeout=15` для безопасной работы общего живого хранилища.
- `app/routers/projects.py` — загрузка `.zip`, `/stats`, Git-журнал `/journal`, лента событий `/events`, `/diff/{commit_hash}`, ассеты `POST /assets` и `DELETE /assets?path=...` (только tracked-изображения с проверкой пути, `AuditLog` `asset_deleted` и коммитом в `GitSandbox.delete_asset`).
- `app/services/visual.py` — парсер HTML/каталога (`Elements`, с `context` карточек для дублирующихся кнопок), `compile_visual_batch`, генерация патчей (`style`, `content`, `image`, `background-image`, `block`, `move`), поддержка `copies` (до 15 мест с `approved_targets`) для `content` и `style` (`background`/`text`/`frame`), `review_locations` (включая `#signup` для `operation="form"`), таргетинг занятий `lesson.html?id=N`.
- `app/services/checked.py` — оркестратор генерации, единый слой ретраев `propose_with_retry` (учитывает `Retry-After` и `TimeoutError`), `modes_compatible()`, материализация (`operation="form"` для `signup.html`, регистронезависимая сверка `#RRGGBB` для `visual`) и сверка с `check_card`.
- `app/services/placement.py` — позиционирование элементов (`Слева Xpx, сверху Ypx` относительно стабильного контейнера и слоты внутри блока).
- `app/services/git_sandbox.py`, `app/services/site_archive.py` — песочница, импорт ZIP (контроль реальных распакованных байт `MAX_EXPANDED_BYTES`), staging, коммиты, двухшаговый откат (`git revert`) и отмена отката.
- `app/services/chat_plan.py`, `clarify_scope.py`, `scope_extension.py` — планировщик чата (`plan`, `plan_photo`, серверная валидация живого чата `resolve_chat_proposal`, `normalize_acceptance_checks`, `merge_acceptance_checks`), возврат запрещённых заявок и расширение области файлов. В живых режимах `/dialogue` вызывает `agent/dialogue.py::converse` с безопасным каталогом элементов `build_site_catalog` (без сырого HTML/кода), позволяя вести естественный диалог и собирать/уточнять правку прямо в чате без сброса в редактор.
- Автономные сервисные пакеты (покрыты юнит-тестами, пока не подключены в `moderator.py`): `app/services/conversations/`, `app/services/criterion_review/`, `app/services/site_map/`.
- Реплика, помеченная живым чатом как `off_topic`, получает фиксированный ответ сервера. Запись остаётся в журнале диалога, исключается при сборке контекста и не обновляет черновик.
- `app/preview_scripts/` — `picker.js`, `compare.js`, `measure.js`: скрипты, инжектируемые **только** в sandbox-превью (`?pick=1`, `?compare=1`, `?measure=1`), никогда не записываются в сайт.

## 2. Критические инварианты — НЕ ЛОМАТЬ

1. **Безопасность `guard` (`moderator.py::create_app`):**
   - По умолчанию (`allowed_hosts=None`) разрешён строго `127.0.0.1:<port>`.
   - Внешние хосты (`--public-host` / `OPEN_CITY_PUBLIC_HOSTS`) валидируются через `_host_allowed` (точное совпадение или одноуровневый wildcard `*.domain` с безопасными символами) + строгая проверка same-origin `Origin` и constant-time проверка заголовка `x-mvp`.
2. **Схема БД и обратная совместимость (`models.py`):**
   - `AuditLog` привязан к `Task` (`task_id`, nullable) и `Project` (`project_id`), а не к `Attempt`.
   - Архивация чатов хранится в отдельной таблице **`ArchivedChat(task_id PK FK)`**, чтобы `Base.metadata.create_all()` безопасно работал на старых SQLite-базах без `ALTER TABLE`.
3. **Каталог (`catalog.js`) и конкретные занятия (`lesson.html?id=N`):**
   - Поля карточек (`Название`, `Дата и место`, `Стоимость`) редактируются напрямую в `catalog.js`, чтобы не ломать фильтр «Бесплатно» (`lesson.price === 0`) и синхронно обновлять `lesson.html`.
   - `review_locations` привязывается к конкретному `lesson.html?id=<N>`.
4. **Список правок (`visual_edits`):**
   - Карточка принимает до 16 правок одной ревизии сайта; фазы в `compile_visual_batch`: `content` → `block`/`image` (с конца файла) → пересчёт смещений (`markup_offsets`) → `style`/`move`.
   - Эндпоинты `/questions` и `/clarify` блокируют черновик с `visual_edits` (`409`), чтобы не затирать сохранённый список; `/dialogue` позволяет продолжить свободный чат после отклонения и «Изменить карточку», не перезаписывая `visual_edits` / `visual` / `anchor`.
   - Приёмка требует `reviewed_files` по всем изменённым файлам.
5. **Пиксельное перемещение (`placement.py`):**
   - Свободное перемещение сохраняется в целых пикселях (`Слева Xpx, сверху Ypx`) относительно `main`/`header`/`footer` (иначе `body`) без `transform: translate(-@x%,-@y%)`. Старый `%`-формат сохранён для обратной совместимости.
6. **Скрипты превью (`app/preview_scripts/`):**
   - В `compare.js` **не ставьте `!important`** на `outline-color`, `outline-width` и `box-shadow` у `[data-review-current]` — это глушит `@keyframes`-пульсацию.
   - В `picker.js` при каждом `renderSelection()` обновляется `data-page-frame` через `toggleAttribute` по `nextQueued`, перестраивается слой отложенных правок (`queuedStyle`, `restoreQueued()`, `allById`, `[data-queued]`) и сохраняется `stayingInline` при непрерывном inline-вводе текста.
   - В `visual.py` `Elements` выставляет `insert` для `h1..h6`, `p`, `div.notice`, `#catalog`, `#lesson`, `footer` (проверяется `test_visual_static_markup`).
7. **Ретраи, формат ответов и переключение LLM (`editors.py`, `start_gemini.py`, `checked.py`):**
   - Единственный слой ретраев — `checked.py::propose_with_retry`. Не добавляйте внутренние циклы ретраев в `Editor.generate()`; при `429`/`503` передавайте `EditorHTTPError(status, retry_after=...)` (fail-fast при `retry_after > 10s`), а сетевые таймауты (`httpx.TimeoutException`) транслируйте в `TimeoutError`.
   - `Qwen.propose()` делегирует `Ollama.propose()` (без сырого `files` для `visual`, с поддержкой `BLOCK_LINES`). Все JSON-ответы `Editor.generate()` (включая `CONVERSE_KEYS`) должны содержать строго строковые значения.
   - Автогенерируемые тексты карточек (`change`, `expected_result`, `acceptance_checks`) не должны содержать слова, попадающие под `forbidden()` (`удал*` и т.д. — используйте «исключены» / «убраны»).

## 3. Тестирование

```sh
cd backend
python -m unittest discover -s tests -p "test_*.py" -v
```

*(На Windows без Developer Mode `agent/tests/test_agent.py::test_symlink` автоматически пропускается через `skipTest` при `WinError 1314`; на Linux в CI проходят 100% тестов.)*
