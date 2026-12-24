---
name: theme-and-ui-check
description: Проверка UI/CSS изменений на совместимость с тёмной и светлой бирюзовой темами, prefers-reduced-motion, доступностью и мобильной вёрсткой (480px).
---

# Theme & UI Check

Используй при любых правках `src/**/*.tsx` и `src/**/*.css`:

1. **Обе темы (тёмная + `:root[data-theme='light']` бирюзовая):**
   - Никаких голых hex/rgb цветов вне `src/styles/theme.css`. Всегда используй `var(--theme-..., <dark-fallback>)`:
     - Фоны: `--theme-page`, `--theme-surface`, `--theme-surface-soft`, `--theme-surface-hover`
     - Акценты: `--theme-accent`, `--theme-accent-soft`, `--theme-accent-border`, `--theme-accent-shadow`
     - Статусы: `--theme-success*`, `--theme-warning*`, `--theme-danger*`, `--theme-info`
   - Проверь новый diff быстрым поиском на сырые `#` / `rgba(` без `var(--theme-`.
2. **Анимации и доступность:**
   - Все переходы/анимации (`@keyframes`, `startViewTransition`, `scrollIntoView({behavior: 'smooth'})`) учитывают `prefers-reduced-motion`.
   - У не-submit кнопок указывай `type="button"`.
   - Не вкладывай `<button>` внутрь кликабельных `<div role="button">` без проверки `e.target === e.currentTarget`.
   - Защита от дабл-кликов и зажатого `Enter`: `!e.repeat` + синхронный `ref` или блокировка через `busy`.
3. **Мобилка (`max-width: 480px`) и десктоп (`1280px`):**
   - Поповеры и модалки (`dialog.tasks-drawer`, `SiteActionsMenu`, `SiteFolders`) не перекрываются и имеют `Escape`/click-outside закрытие.
   - На главном экране переключение «Свободный» ↔ «Строгий» не должно вызывать прыжка верстки.
4. **Проверка:** `npm run lint` и `npm run build` (0 ошибок).
