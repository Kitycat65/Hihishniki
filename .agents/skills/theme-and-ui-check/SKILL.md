---
name: theme-and-ui-check
description: Verify UI/CSS changes for dark and light teal theme compatibility, prefers-reduced-motion, accessibility, and mobile layout (480px).
---

# Theme & UI Check

Use for any edits to `src/**/*.tsx` and `src/**/*.css`:

1. **Both themes (dark orange + `:root[data-theme='light']` teal):**
   - No raw hex/rgb colors outside `src/styles/theme.css`. Always use `var(--theme-..., <dark-fallback>)`:
     - Surfaces: `--theme-page`, `--theme-surface`, `--theme-surface-soft`, `--theme-surface-hover`
     - Accents: `--theme-accent`, `--theme-accent-soft`, `--theme-accent-border`, `--theme-accent-shadow`
     - Statuses: `--theme-success*`, `--theme-warning*`, `--theme-danger*`, `--theme-info`
   - Scan the new diff for raw `#` / `rgba(` literals not wrapped in `var(--theme-`.
2. **Animations & accessibility:**
   - All transitions/animations (`@keyframes`, `startViewTransition`, `scrollIntoView({behavior: 'smooth'})`) must respect `prefers-reduced-motion`.
   - Always set `type="button"` on non-submit buttons.
   - Never nest `<button>` inside clickable `<div role="button">` without guarding `e.target === e.currentTarget`.
   - Prevent double-clicks and held `Enter`: `!e.repeat` plus a synchronous `ref` lock or `busy` guard.
3. **Mobile (`max-width: 480px`) & desktop (`1280px`):**
   - Popovers and drawers (`dialog.tasks-drawer`, `SiteActionsMenu`, `SiteFolders`) must not overlap and must close on `Escape` / click-outside.
   - Toggling Free <-> Strict on the landing screen must not cause layout shift.
4. **Verify:** `npm run lint` and `npm run build` (0 errors).
