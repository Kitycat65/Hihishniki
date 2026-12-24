# src/AGENTS.md — Правила и архитектура фронтенда

Стек: **React 19**, **TypeScript 6**, **Vite 8**, **ESLint 10**, иконки `lucide-react` (без `framer-motion` — анимации на чистом CSS). Собранный бандл `dist/` раздаётся бэкендом.

## 1. Структура `src/` (Feature-First)

- `main.tsx`, `App.tsx` — точка входа и оболочка приложения.
- `styles/` — дизайн-токены и глобальные стили: `theme.css`, `index.css`, `app.css`, `integration.css`.
- `shared/` — общий API-клиент и утилиты: `api.ts`, `previewViewport.ts`, `blockText.ts`, `toolHints.ts`, `hooks/{useDictation,usePastedPhoto}.ts`.
- `features/editor/` — интерактивный редактор сайта: `VisualPicker.tsx/.css`, `BlockEditor.tsx`, `ToolChoice.tsx`.
- `features/review/` — проверка изменений «Было / Стало»: `Result.tsx`, `PreviewPair.tsx/.css`, `PageCheck.tsx/.css`, `attempt-comparison/`.
- `features/tasks/` — карточка задачи, свободный чат, фото по `Ctrl+V`, уточнение и расширение области: `TaskBoard.tsx`, `FreeChat.tsx`, `ChatPhoto.tsx/.css`, `ClarifyScope.tsx/.css`, `scope-extension/`.
- `features/projects/` — проекты, папки, журнал/древо версий и клиентский отчёт: `ProjectPanel.tsx`, `SiteFolders.tsx/.css`, `Journal.tsx/.css`, `customer-report/`.
- `features/conversation/` — компоненты истории диалогов (`ConversationPanel`, `Thread`).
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
  - Общение с sandboxed `iframe` (`origin === 'null'`) идёт через `postMessage` (`channel: 'visual'`).
  - Вкладка `Текст страницы` поддерживает inline-редактирование (`contentEditable="plaintext-only"`): передавайте `caption` без `.trim()` в live-превью, чтобы не сбрасывать курсор на пробелах.
  - ПКМ внутри `iframe` перехвачен кастомным контекстным меню; поддерживается список мульти-правок (`visual_edits`, до 16 шт.) и выбор конкретных страниц/занятий (`lesson.html?id=N`).
- **`features/review/PreviewPair.tsx`** + `backend/app/preview_scripts/compare.js`:
  - Канал `channel: 'compare'`, синхронный скролл и синхронные переходы по внутренним ссылкам (`navigate`) с сохранением `?compare=1`.
- **`features/projects/Journal.tsx`**:
  - Полноэкранная вкладка уровня проекта («Древо версий» `/journal` + `/diff/{hash}` и «Журнал проекта» `/events` с зелёным стилем Админа и синим ИИ).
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
```
