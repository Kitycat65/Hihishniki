# src/AGENTS.md — Правила и архитектура фронтенда

Стек: **React 19**, **TypeScript**, **Vite**, иконки `lucide-react`. Собранный бандл `dist/` раздаётся бэкендом из корня проекта.

## 1. Темы оформления — ОБЯЗАТЕЛЬНОЕ ПРАВИЛО

В проекте работают **две темы**: тёмная (по умолчанию) и светлая бирюзовая с сеткой (`src/theme.css`, `:root[data-theme='light']`).

- **Никогда не хардкодьте голые тёмные цвета** (`#18130e`, `#fff6ea`, `#35291e` и т.п.) без CSS-переменных!
- Всегда пишите через `var(--theme-..., #dark-fallback)`, например:
  - фон: `var(--theme-page, ...)`, `var(--theme-surface, ...)`, `var(--theme-surface-soft, ...)`
  - текст: `var(--theme-text, ...)`, `var(--theme-text-muted, ...)`
  - границы и акценты: `var(--theme-border, ...)`, `var(--theme-accent, ...)`, `var(--theme-accent-soft, ...)`
  - статусы: `var(--theme-success, ...)`, `var(--theme-info, ...)`, `var(--theme-danger, ...)`, `var(--theme-warning, ...)`.

## 2. Ключевые компоненты и инварианты

- **`previewViewport.ts`** — единый формат ширины окон предпросмотра (`1280px` по умолчанию, `sessionStorage`). Используется одновременно в `VisualPicker.tsx`, `PreviewPair.tsx` и `TaskBoard.tsx` (`LivePreviewFrame`), чтобы вёрстка и пиксельное перемещение совпадали 1:1 во всех окнах.
- **`VisualPicker.tsx`** + `backend/app/picker.js`:
  - Общение с sandboxed `iframe` (`origin === 'null'`) идёт через `postMessage` по каналу `channel: 'visual'`.
  - Вкладка `Текст страницы` поддерживает **inline-редактирование прямо по элементу** (`contentEditable="plaintext-only"`): передавайте `caption` без `.trim()` в live-превью, чтобы не сбрасывать курсор при пробелах.
  - ПКМ внутри `iframe` перехвачен и открывает кастомное контекстное меню действий элемента.
  - В тулбаре редактора по умолчанию показываются только 5 универсальных инструментов (`Оформление`, `Перемещение`, `Текст страницы`, `Картинка`, `Новый блок`) + `Фильтр` для учебного сайта; одноразовые кейсовые пресеты не засоряют панель.
- **`PreviewPair.tsx`** + `backend/app/compare.js`:
  - Канал `channel: 'compare'`, синхронный скролл и синхронный переход по внутренним ссылкам (`navigate`) с сохранением `?compare=1`.
  - Подбор селекторов подсветки сначала ищет точный путь с query (`lesson.html?id=2`), затем имя файла (`index.html`).
- **`Journal.tsx` + `Journal.css`**:
  - Полноэкранная вкладка уровня проекта (не модалка): подвкладки **«Древо версий»** (`/journal` + `/diff/{hash}`) и **«Журнал проекта»** (`/events` с зелёным стилем Админа и синим ИИ-агента).
- **`App.tsx` + `SiteFolders.tsx`**:
  - Архивация чатов (`archived_tasks`), загрузка фото по `Ctrl+V` (`usePastedPhoto.ts`, `ChatPhoto.tsx`), мобильное выдвижное меню `<dialog className="tasks-drawer">` на `<= 480px`.
- **`api.ts::previewUrl`**:
  - Для визуальных правок `catalog.js` предпросмотр всегда открывает `index.html`, а не сырой JS-файл.

## 3. Проверка сборки

```sh
npm run build
```
