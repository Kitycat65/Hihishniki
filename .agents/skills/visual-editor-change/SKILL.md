---
name: visual-editor-change
description: Safe modification workflow for the visual editor, preview scripts, and version comparison (VisualPicker.tsx, BlockEditor.tsx, PreviewPair.tsx, visual.py, picker.js, compare.js).
---

# Visual Editor Change

The editor connects 4 layers: `VisualPicker.tsx` / `BlockEditor.tsx` <-> `postMessage` <-> `backend/app/preview_scripts/*.js` <-> `backend/app/services/visual.py`.

1. **`postMessage` contract:**
   - Every message carries `channel: 'visual'` (`picker.js`) or `channel: 'compare'` (`compare.js`).
   - Document any new `postMessage` key in `docs/agents/api-contracts.md`.
2. **`picker.js` & `compare.js` invariants:**
   - Clear highlight attributes (`data-chosen`, `data-queued`, `data-copy-chosen`, `data-copy-hover`, `data-review-mark`) on every re-render / re-`init`, and toggle `data-page-frame` via `toggleAttribute` on `nextQueued`.
   - In `picker.js`, keep `queuedStyle` before `preview` (`sheet, queuedStyle, preview`), call `restoreQueued()` before `querySelectorAll(t.selector)` on a clean DOM, keep `allById` for all page targets, enforce vertical bounds on cursor drag, and preserve `stayingInline` during continuous inline typing.
   - Never apply `!important` over CSS `@keyframes` animations (it kills pulsing).
   - Guard `document.querySelectorAll(selector)` and `LESSONS` accesses (scripts also run on uploaded ZIP sites without `catalog.js`).
   - Always check syntax with `node --check backend/app/preview_scripts/*.js`.
3. **`visual.py` invariants:**
   - Disallow `<`, `>`, `{`, `}`, `\x00` in catalog text edits (`catalog.js` and `index.html` button template).
   - Support `copies` (with `approved_targets`) for both `content` and `style` (`background`/`text`/`frame`), plus image `before`/`after`/`replace`, `align`, `width`, and drag offsets.
   - Preserve card `context` for duplicate buttons and accurate selector rebasing in `compile_visual_batch`.
4. **`VisualPicker.tsx` invariants:**
   - Keep exactly 6 universal tabs (`style`, `move`, `content`, `image`, `background-image`, `block`); map legacy hints onto `content`/`style`.
   - Keep the `iframe` mounted across tab switches (`key={pageRef(currentPage)}`), isolate drafts per mode, reset page scope on page switch, keep edits fresh after asset uploads, pass `queuedPreview` / `queuedIds`, and merge `pendingDraft` in `transferQueued` (preserving `acceptance_checks` in `strict` mode).
   - Keep unified `Single card / All N` + `More matches` behavior identical for `content` and `style`.
   - Reset `copies`, `hoverCopy`, and `position` on every target switch (both left-click and right-click).
   - `Escape` while the context menu is open must close only the menu (`capture: true`, `stopPropagation`), not the entire `<dialog>`.
5. **Mandatory verification:** `npm run lint`, `npm run build`, `node --check backend/app/preview_scripts/*.js`, and `python -m unittest tests.test_mvp -v` (including `test_visual_*` and `test_targets_include_card_context_for_duplicate_buttons`).
