# src/AGENTS.md — Правила и архитектура фронтенда

Стек: **React 19**, **TypeScript 6**, **Vite 8**, **ESLint 10**, иконки `lucide-react` (без `framer-motion` — анимации на чистом CSS). Собранный бандл `dist/` раздаётся бэкендом.

## 1. Структура `src/` (Feature-First)

- `main.tsx`, `App.tsx` — точка входа и оболочка приложения.
- `styles/` — дизайн-токены и глобальные стили: `theme.css`, `index.css`, `app.css`, `integration.css`.
- `shared/` — общий API-клиент и утилиты: `api.ts`, `previewViewport.ts`, `blockText.ts`, `toolHints.ts`, `hooks/{useDictation,usePastedPhoto}.ts`.
- `features/editor/` — интерактивный редактор сайта: `VisualPicker.tsx/.css`, `BlockEditor.tsx`, `ToolChoice.tsx`.
- `features/review/` — проверка изменений «Было / Стало»: `Result.tsx`, `PreviewPair.tsx/.css`, `PageCheck.tsx/.css`, `attempt-comparison/`.
- `features/tasks/` — карточка задачи, свободный чат, фото по `Ctrl+V`, забраковка заявки, уточнение и расширение области: `TaskBoard.tsx`, `FreeChat.tsx`, `DiscardTask.tsx`, `ChatPhoto.tsx/.css`, `ClarifyScope.tsx/.css`, `scope-extension/`.
- `features/projects/` — проекты, папки, меню действий, журнал/древо версий и клиентский отчёт: `ProjectPanel.tsx`, `SiteFolders.tsx/.css`, `SiteActionsMenu.tsx/.css`, `Journal.tsx/.css`, `customer-report/`.
- `features/conversation/` — автономные компоненты истории диалогов (`ConversationPanel`, `Thread`; пока используются только в `qa/conversation-ui/`).
- `assets/` — изображения (`logo_01.png`, `fon.png`).

## 2. Темы оформления — ОБЯЗАТЕЛЬНОЕ ПРАВИЛО

В проекте работают **две темы**: тёмная оранжевая (по умолчанию) и **светлая бирюзовая с сеткой** (`src/styles/theme.css`, `:root[data-theme='light']`).

- **Никогда не хардкодьте голые цвета** (ни тёмные `#18130e`, ни оранжевые `#ffe3bc`/`#ff9d24` в светлой теме) без CSS-переменных!
- Всегда используйте токены из `src/styles/theme.css` с dark-fallback:
  - поверхности: `var(--theme-page, ...)`, `var(--theme-surface, ...)`, `var(--theme-surface-soft, ...)`, `var(--theme-surface-hover, ...)`
  - текст и границы: `var(--theme-text, ...)`, `var(--theme-text-muted, ...)`, `var(--theme-border, ...)`, `var(--theme-border-strong, ...)`
  - акценты: `var(--theme-accent, ...)`, `var(--theme-accent-soft, ...)`, `var(--theme-accent-border, ...)`, `var(--theme-accent-shadow, ...)`
  - статусы: `var(--theme-success, ...)`, `var(--theme-info, ...)`, `var(--theme-danger, ...)`, `var(--theme-warning, ...)`.

## 3. Ключевые инварианты компонентов

- **`shared/previewViewport.ts`** — единая ширина превью (`1280px` по умолчанию, `sessionStorage`). Используется во всех 3 окнах: `VisualPicker`, `PreviewPair` и `TaskBoard` (`LivePreviewFrame`).
- **`features/editor/VisualPicker.tsx`** + `backend/app/preview_scripts/picker.js`:
  - В панели «Инструменты редактора» шесть вкладок в порядке «Оформление», «Перемещение», «Текст страницы», «Картинка», «Фото на фон», «Новый блок». При изменении панели обновите `editorTabs` в `qa/smoke.cjs`. Счётчик правок в название не входит.
  - Общение с sandboxed `iframe` (`origin === 'null'`) идёт через `postMessage` (`channel: 'visual'`).
  - В тулбаре ровно **6 универсальных вкладок** (`style`, `move`, `content`, `image`, `background-image`, `block`); дублирующие legacy-вкладки удалены, а подсказки (`label`/`filter`/`year`/`typo`) маппятся на `content`/`style`.
  - `iframe` остаётся смонтированным при переключении вкладок (`key={pageRef(currentPage)}`, без `mode` в `key`), черновики разделены по режимам (`blockText`, `pictureFile`, `contentText`, `focusText`, `color`/`effect`, `position`), а все отложенные правки из `edits` отображаются в живом превью через `queuedPreview` / `queuedIds` (`[data-queued]`) и бейджи на вкладках/карточке элемента.
  - Вкладка `Текст страницы` поддерживает inline-редактирование (`contentEditable="plaintext-only"`): передавайте `caption` без `.trim()` в live-превью, чтобы не сбрасывать курсор на пробелах.
  - Единый выбор `Одна карточка / Все N` и блок `Ещё совпадений` (до 15 совпадений, контекст карточек, «Выбрать все / Снять все», подсветка по `hoverCopy`) работают одинаково для `content` и `style`.
  - ПКМ внутри `iframe` перехвачен кастомным контекстным меню (`Escape` закрывает только меню; смена цели сбрасывает `copies`/`hoverCopy`/`position`). Кнопка `transferQueued` объединяет текущий черновик со списком по `editKey()` (до 16 правок) и сохраняет пользовательские `acceptance_checks` в `strict`-режиме.
- **`features/projects/ProjectPanel.tsx`**:
  - В блоке «Изображения» на каждой миниатюре есть кнопка-крестик удаления ассета (`deleteAsset` → `DELETE /api/projects/{project_key}/assets?path=...`, стилизована через `var(--theme-...)` для обеих тем).
- **`features/tasks/FreeChat.tsx` и `TaskBoard.tsx` (Свободный vs Строгий):**
  - **Свободный режим (`FreeChat.tsx`):** живой диалог с ИИ-консультантом (бейдж `Свободный чат`), кнопка «Редактор сайта» вынесена в шапку как опциональный визуальный инструмент; сводка готового черновика в чате показывает цветной индикатор и позволяет дальше корректировать детали текстом.
  - **Строгий режим (`TaskBoard.tsx`):** бейдж `Строгое ТЗ`, 4-пунктный чеклист готовности (`Цель на сайте`, `Поля ТЗ`, `Критерии`, `Вопросы`) и сразу раскрытая секция «Название и детали задачи + Критерии проверки *» (`open={isStrict || !checks.length || undefined}`).
  - Главный экран `Landing` (`App.tsx`) не добавляет лишних полей при смене режимов «Свободный» ↔ «Строгий» (без прыжков верстки), меняя только описание, плейсхолдер и подпись кнопки отправки.
- **`features/projects/SiteActionsMenu.tsx`** и `App.tsx`:
  - На десктопе кнопки «Открыть сайт», «Журнал и древо» и «Обзор сайта» сгруппированы в выпадающую шестерёнку справа сверху (дубль «Журнал проекта» из верхней шапки убран).
  - В списке чатов слева (`ChatRow`) и шапке карточки (`.task-header .state`) статусы задач подсвечиваются через `data-status` и токены `--theme-warning/-soft`, `--theme-danger/-soft`, `--theme-info`, `--theme-success/-soft` (обе темы).
  - Переключение темы использует `document.startViewTransition` + `flushSync` с учётом `prefers-reduced-motion` (`src/styles/theme.css`).
- **`shared/api.ts`**:
  - Используйте `safeRandomId()` вместо прямого `crypto.randomUUID()` (для работы на не-HTTPS LAN-адресах Orange Pi), `readJsonSafe()` при обработке ответов `fetch` и `modelLabel(mode)` для отображения текущей LLM (поддерживает `qwen-api`, `gemini-api`, `local-*`, `test`).
  - `Edit.operation` включает `'form'` (`signup.html` в `previewUrl` и «Упрощение формы» в `TaskBoard.tsx`).
- **`features/review/PreviewPair.tsx`** + `backend/app/preview_scripts/compare.js`:
  - Канал `channel: 'compare'`, синхронный скролл и синхронные переходы по внутренним ссылкам (`navigate`) с сохранением `?compare=1`.
- **`features/projects/Journal.tsx`**:
  - Полноэкранная вкладка уровня проекта («Древо версий» `/journal` + `/diff/{hash}` и «Журнал проекта» `/events` с зелёным стилем Админа и синим ИИ), с адаптивным лэйаутом `<=960px` / `<=600px` (`display: block`) без наложения панелей и поддержкой `prefers-reduced-motion`.
- **Анимации и мобильная шторка (`styles/integration.css`, `features/projects/SiteFolders.css`):**
  - Все анимации оборачивайте в `@media (prefers-reduced-motion: no-preference)` (или отключайте при `reduce`).
  - У `dialog.tasks-drawer` внутри `@supports (transition-behavior: allow-discrete)` сохраняйте `z-index: 1100` (выше `.folder-menu`), чтобы при закрытии в Safari/Firefox шторка не проваливалась под `<main>`.
- **ESLint (`react-hooks/set-state-in-effect`):**
  - Не вызывайте `setState` синхронно в теле `useEffect` — используйте производное состояние или коллбэки асинхронных промисов.
- **QA-импорты:** если переносите `attempt-comparison`, `conversation`, `customer-report` или `styles/*.css`, обновите соответствующие импорты в `qa/`.

## 4. Проверка

```sh
npm run lint && npm run build
node --test qa/attempt-comparison/compare.test.mjs
node --test qa/customer-report/logic.mjs
node --check backend/app/preview_scripts/picker.js
node --check backend/app/preview_scripts/compare.js
node --check backend/app/preview_scripts/measure.js
```
