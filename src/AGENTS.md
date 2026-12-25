# src/AGENTS.md — Frontend Rules & Architecture

Stack: **React 19**, **TypeScript 6**, **Vite 8**, **ESLint 10**, `lucide-react` icons (no `framer-motion` — animations are pure CSS). The production bundle in `dist/` is served by the backend.

## 1. `src/` Layout (Feature-First)

- `main.tsx`, `App.tsx` — entry point and application shell.
- `styles/` — design tokens and global stylesheets: `theme.css`, `index.css`, `app.css`, `integration.css`.
- `shared/` — shared API client and utilities: `api.ts`, `previewViewport.ts`, `blockText.ts`, `toolHints.ts`, `hooks/{useDictation,usePastedPhoto}.ts`.
- `features/editor/` — interactive visual site editor: `VisualPicker.tsx/.css`, `BlockEditor.tsx`, `ToolChoice.tsx`.
- `features/review/` — Before / After change review: `Result.tsx`, `PreviewPair.tsx/.css`, `PageCheck.tsx/.css`, `attempt-comparison/`.
- `features/tasks/` — task card, free chat, `Ctrl+V` photo paste, task decline, scope clarification, and scope extension: `TaskBoard.tsx`, `FreeChat.tsx`, `DiscardTask.tsx`, `ChatPhoto.tsx/.css`, `ClarifyScope.tsx/.css`, `scope-extension/`.
- `features/projects/` — projects, site folders, actions menu, version tree/journal, and customer report: `ProjectPanel.tsx`, `SiteFolders.tsx/.css`, `SiteActionsMenu.tsx/.css`, `Journal.tsx/.css`, `customer-report/`.
- `features/conversation/` — standalone conversation history components (`ConversationPanel`, `Thread`; currently used only in `qa/conversation-ui/`).
- `assets/` — static images (`logo_01.png`, `fon.png`).

## 2. Dual Themes — MANDATORY RULE

The app supports **two themes**: dark orange (default) and **light teal with grid** (`src/styles/theme.css`, `:root[data-theme='light']`).

- **Never hardcode raw colors** (neither dark `#18130e` nor orange `#ffe3bc`/`#ff9d24` in light mode) without CSS variables.
- Always use tokens from `src/styles/theme.css` with dark fallbacks:
  - surfaces: `var(--theme-page, ...)`, `var(--theme-surface, ...)`, `var(--theme-surface-soft, ...)`, `var(--theme-surface-hover, ...)`
  - text & borders: `var(--theme-text, ...)`, `var(--theme-text-muted, ...)`, `var(--theme-border, ...)`, `var(--theme-border-strong, ...)`
  - accents: `var(--theme-accent, ...)`, `var(--theme-accent-soft, ...)`, `var(--theme-accent-border, ...)`, `var(--theme-accent-shadow, ...)`
  - statuses: `var(--theme-success, ...)`, `var(--theme-info, ...)`, `var(--theme-danger, ...)`, `var(--theme-warning, ...)`.

## 3. Core Component Invariants

- **`shared/previewViewport.ts`** — unified preview width (`1280px` default, stored in `sessionStorage`), shared across `VisualPicker`, `PreviewPair`, and `TaskBoard` (`LivePreviewFrame`).
- **`features/editor/VisualPicker.tsx`** + `features/editor/BlockEditor.tsx` + `backend/app/preview_scripts/picker.js`:
  - The editor toolbar has **6 universal tabs** in exact order: `style` ("Оформление"), `move` ("Перемещение"), `content` ("Текст страницы"), `image` ("Картинка"), `background-image` ("Фото на фон"), `block` ("Новый блок"). If the tab bar changes, update `editorTabs` in `qa/smoke.cjs`. Edit count badges are not part of the tab label.
  - Communication with the sandboxed `iframe` (`origin === 'null'`) uses `postMessage` (`channel: 'visual'`).
  - Duplicate legacy tabs are removed; legacy tool hints (`label`/`filter`/`year`/`typo`) map onto `content`/`style`.
  - The `iframe` stays mounted across tab switches (`key={pageRef(currentPage)}`, never include `mode` in `key`), drafts are isolated per mode (`blockText`, `pictureFile`, `contentText`, `focusText`, `color`/`effect`, `position`), and queued edits render live via `queuedPreview` / `queuedIds` (`[data-queued]`) plus tab/element badges.
  - `content` tab supports inline editing (`contentEditable="plaintext-only"`): pass `caption` without `.trim()` to live preview so typing spaces does not reset the caret.
  - `image` edits support placement (`before` / `after` / `replace`), alignment (`align`), width (`width`), and drag offsets; `move` supports moving all elements with vertical bounds clamping; asset uploads keep queued edits fresh; switching pages resets page scope.
  - Unified `Single card / All N` selector and `More matches` list (up to 15 matches, card context, Select all / Clear all, `hoverCopy` highlight) work identically for `content` and `style`.
  - Right-click inside the `iframe` opens a custom context menu (`Escape` closes only the menu; switching target resets `copies`/`hoverCopy`/`position`). `transferQueued` merges the active draft with the edit list by `editKey()` (up to 16 edits) and preserves user `acceptance_checks` in `strict` mode.
- **`features/projects/ProjectPanel.tsx`**:
  - In the Images section, each thumbnail has a delete button (`deleteAsset` -> `DELETE /api/projects/{project_key}/assets?path=...`, styled with `var(--theme-...)` for both themes).
- **`features/tasks/FreeChat.tsx` and `TaskBoard.tsx` (Free vs Strict Modes):**
  - **Free mode (`FreeChat.tsx`):** live dialogue with the AI consultant (free-chat badge); "Site editor" is an optional visual tool in the header; draft summaries display a color swatch and allow further text refinement.
  - **Strict mode (`TaskBoard.tsx`):** strict-spec badge, 4-item readiness checklist (target, spec fields, acceptance criteria, questions), open "Task title & details + Acceptance criteria *" section (`open={isStrict || !checks.length || undefined}`), strict-mode AI chat, dynamic clarifying questions, direct card editing, and full support for all visual site edits.
  - The `Landing` screen (`App.tsx`) must not add extra fields when toggling Free <-> Strict (zero layout shift) — only update description, placeholder, and submit button text.
- **`features/projects/SiteActionsMenu.tsx`** and `App.tsx`:
  - On desktop, "Open site", "Journal & tree", and "Site overview" are grouped under the top-right gear menu (no duplicate Journal button in the top bar).
  - Left sidebar rows (`ChatRow`) and card header status (`.task-header .state`) style task states via `data-status` and `--theme-warning/-soft`, `--theme-danger/-soft`, `--theme-info`, `--theme-success/-soft` (both themes).
  - Theme switching uses `document.startViewTransition` + `flushSync` while respecting `prefers-reduced-motion` (`src/styles/theme.css`).
- **`shared/api.ts`**:
  - Use `safeRandomId()` instead of direct `crypto.randomUUID()` (required on non-HTTPS LAN addresses such as Orange Pi), `readJsonSafe()` for `fetch` responses, and `modelLabel(mode)` for active LLM badges (`qwen-api`, `gemini-api`, `local-*`, `test`).
  - `Edit.operation` includes `'form'` (`signup.html` in `previewUrl` and form simplification in `TaskBoard.tsx`).
- **`features/review/PreviewPair.tsx`** + `backend/app/preview_scripts/compare.js`:
  - Uses `channel: 'compare'`, synchronized scrolling, and synchronized internal link navigation (`navigate`) preserving `?compare=1`.
- **`features/projects/Journal.tsx`**:
  - Full-screen project-level tab ("Version tree" `/journal` + `/diff/{hash}` and "Project journal" `/events` with green Admin / blue AI badges), responsive layout at `<=960px` / `<=600px` (`display: block`) with no overlapping panes and `prefers-reduced-motion` support.
- **Animations & mobile drawer (`styles/integration.css`, `features/projects/SiteFolders.css`):**
  - Wrap all animations in `@media (prefers-reduced-motion: no-preference)` (or disable on `reduce`).
  - Keep `z-index: 1100` on `dialog.tasks-drawer` inside `@supports (transition-behavior: allow-discrete)` (above `.folder-menu`) so the drawer does not sink behind `<main>` while closing in Safari/Firefox.
- **ESLint (`react-hooks/set-state-in-effect`):**
  - Never call `setState` synchronously in a `useEffect` body — use derived state or async callbacks.
- **QA imports:** if you move `attempt-comparison`, `conversation`, `customer-report`, or `styles/*.css`, update imports in `qa/`.

## 4. Verification

```sh
npm run lint && npm run build
node --test qa/attempt-comparison/compare.test.mjs
node --test qa/customer-report/logic.mjs
node --check backend/app/preview_scripts/picker.js
node --check backend/app/preview_scripts/compare.js
node --check backend/app/preview_scripts/measure.js
```
