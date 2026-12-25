---
trigger: glob
globs: src/**/*.ts, src/**/*.tsx, src/**/*.css
description: Frontend Feature-First layout, dual theme tokens, unified preview viewport, animations, and ESLint rules
---

При работе с файлами в `src/` обязательно соблюдайте правила из `src/AGENTS.md`:

- Все цвета в CSS/TSX пишите через `var(--theme-..., #dark-fallback)` из `src/styles/theme.css`. Светлая тема проекта — бирюзовая (`--theme-accent: #006a5f`), поэтому никаких захардкоженных тёмных или оранжевых hex-цветов!
- Окна предпросмотра (`VisualPicker`, `PreviewPair`, `TaskBoard`) обязаны использовать общий `src/shared/previewViewport.ts` (`1280px` по умолчанию).
- В `VisualPicker.tsx` держите `iframe` смонтированным между вкладками (`key={pageRef(currentPage)}`, не по `mode`), разделяйте черновики по режимам и не возвращайте дублирующие legacy-вкладки в тулбар (только 6 универсальных инструментов).
- Новые фичи кладите в `src/features/<domain>/`, общие утилиты/хуки — в `src/shared/`, глобальные стили — в `src/styles/`.
- Все CSS-анимации оборачивайте в `@media (prefers-reduced-motion: no-preference)`. У `dialog.tasks-drawer` внутри `@supports (transition-behavior: allow-discrete)` сохраняйте `z-index: 1100`.
- Не вызывайте `setState` синхронно в теле `useEffect` (требование `react-hooks/set-state-in-effect`).
- При переносе модулей проверяйте импорты в `qa/` и прогоняйте `npm run lint && npm run build && node --test qa/attempt-comparison/compare.test.mjs && node --test qa/customer-report/logic.mjs`.
