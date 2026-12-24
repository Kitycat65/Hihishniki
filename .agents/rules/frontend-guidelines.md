---
trigger: glob
globs: src/**/*.ts, src/**/*.tsx, src/**/*.css
description: Frontend theme variables, unified preview viewport, and ESLint rules
---

При работе с файлами в `src/` обязательно соблюдайте правила из `src/AGENTS.md`:

- Все цвета в CSS/TSX пишите через `var(--theme-..., #dark-fallback)` из `src/theme.css`, чтобы не ломать светлую и тёмную темы.
- Окна предпросмотра (`VisualPicker`, `PreviewPair`, `TaskBoard`) должны использовать единый `src/previewViewport.ts` (`1280px` по умолчанию).
- Не вызывайте `setState` синхронно внутри `useEffect` (требование `react-hooks/set-state-in-effect` в `npm run lint`).
- Перед завершением проверяйте `npm run lint && npm run build`.
