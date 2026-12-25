---
trigger: glob
globs: src/**/*.ts, src/**/*.tsx, src/**/*.css
description: Frontend Feature-First layout, dual theme tokens, unified preview viewport, animations, and ESLint rules
---

When editing files under `src/`, strictly follow `src/AGENTS.md`:

- Express all CSS/TSX colors via `var(--theme-..., #dark-fallback)` from `src/styles/theme.css`. The light theme is teal (`--theme-accent: #006a5f`) — never hardcode dark or orange hex colors.
- All preview panes (`VisualPicker`, `PreviewPair`, `TaskBoard`) must share `src/shared/previewViewport.ts` (`1280px` default).
- In `VisualPicker.tsx`, keep the `iframe` mounted across tab switches (`key={pageRef(currentPage)}`, never key by `mode`), keep drafts separated per mode, reset page scope on page switch, and keep exactly 6 universal toolbar tools (no legacy duplicate tabs).
- Place new features under `src/features/<domain>/`, shared utilities/hooks under `src/shared/`, and global styles under `src/styles/`.
- Wrap all CSS animations in `@media (prefers-reduced-motion: no-preference)`. Keep `z-index: 1100` on `dialog.tasks-drawer` inside `@supports (transition-behavior: allow-discrete)`.
- Never call `setState` synchronously inside a `useEffect` body (`react-hooks/set-state-in-effect`).
- When moving modules, check `qa/` imports and run `npm run lint && npm run build && node --test qa/attempt-comparison/compare.test.mjs && node --test qa/customer-report/logic.mjs`.
