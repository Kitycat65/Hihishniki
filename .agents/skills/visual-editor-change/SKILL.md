---
name: visual-editor-change
description: Безопасное изменение визуального редактора, превью-скриптов и сравнения версий (VisualPicker.tsx, PreviewPair.tsx, visual.py, picker.js, compare.js).
---

# Visual Editor Change

Редактор связывает 4 слоя: `VisualPicker.tsx` ↔ `postMessage` ↔ `backend/app/preview_scripts/*.js` ↔ `backend/app/services/visual.py`.

1. **Контракт `postMessage`:**
   - Все сообщения помечены `channel: 'visual'` (`picker.js`) или `channel: 'compare'` (`compare.js`).
   - Любой новый ключ в `postMessage` синхронизируй в `docs/agents/api-contracts.md`.
2. **Инварианты `picker.js` и `compare.js`:**
   - Снимай атрибуты подсветки (`data-chosen`, `data-queued`, `data-copy-chosen`, `data-copy-hover`, `data-review-mark`) при каждом перерендере/повторном `init`, а `data-page-frame` переключай через `toggleAttribute` по `nextQueued`.
   - В `picker.js` слой `queuedStyle` должен идти до `preview` (`sheet, queuedStyle, preview`), `restoreQueued()` должен вызываться до `querySelectorAll(t.selector)` на чистом DOM, `allById` хранит все цели страницы, а при непрерывном inline-вводе сохраняется `stayingInline`.
   - Не используй `!important` поверх CSS-анимаций `@keyframes` (это убивает пульсацию).
   - Оборачивай `document.querySelectorAll(selector)` и обращение к `LESSONS` в безопасные проверки (скрипты работают и на загруженных ZIP-сайтах без `catalog.js`!).
   - Всегда проверяй синтаксис через `node --check backend/app/preview_scripts/*.js`.
3. **Инварианты `visual.py`:**
   - Не разрешай `<`, `>`, `{`, `}`, `\x00` в текстовых правках каталога (`catalog.js` и шаблона кнопок `index.html`).
   - Поддерживай `copies` (с `approved_targets`) как для `content`, так и для `style` (`background`/`text`/`frame`).
   - Сохраняй `context` карточек для дублирующихся кнопок и корректный rebase селекторов в `compile_visual_batch`.
4. **Инварианты `VisualPicker.tsx`:**
   - В тулбаре ровно 6 универсальных вкладок (`style`, `move`, `content`, `image`, `background-image`, `block`); legacy-подсказки маппятся на `content`/`style`.
   - Не размонтируй `iframe` при смене вкладок (`key={pageRef(currentPage)}`), разделяй черновики по режимам, передавай `queuedPreview` / `queuedIds` и объединяй `pendingDraft` со списком в `transferQueued` (с сохранением `acceptance_checks` в `strict`-режиме).
   - Единый блок `Одна карточка / Все N` + `Ещё совпадений` работает одинаково для `content` и `style`.
   - При переключении цели (ЛКМ и ПКМ!) сбрасывай `copies`, `hoverCopy`, `position`.
   - `Escape` при открытом контекстном меню должен закрывать только меню (`capture: true`, `stopPropagation`), а не весь `<dialog>`.
5. **Обязательная проверка:** `npm run lint`, `npm run build`, `node --check backend/app/preview_scripts/*.js`, `python -m unittest tests.test_mvp -v` (включая `test_visual_*` и `test_targets_include_card_context_for_duplicate_buttons`).
