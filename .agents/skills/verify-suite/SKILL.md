---
name: verify-suite
description: Точечный и полный прогон проверок репозитория (lint, build, QA unit tests, preview_scripts syntax, backend/agent unittest, run.py --check) перед коммитом или PR.
---

# Verify Suite

Запускай только затронутые контуры (или всё перед релизом / мержем в `main`):

1. **Фронтенд (`src/**`, `index.html`, `package.json`):**
   - `npm run lint` (0 ошибок)
   - `npm run build` (`tsc -b && vite build`, код 0)
   - `node --test qa/attempt-comparison/compare.test.mjs`
   - `node --test qa/customer-report/logic.mjs`
2. **Скрипты превью (`backend/app/preview_scripts/*.js`):**
   - `node --check backend/app/preview_scripts/picker.js`
   - `node --check backend/app/preview_scripts/compare.js`
   - `node --check backend/app/preview_scripts/measure.js`
3. **Бэкенд (`backend/app/**`, `backend/start_*.py`):**
   - Из `backend/`: `python -m unittest discover -s tests -p "test_*.py"` (для быстрой итерации — точечный тест, перед PR — полный прогон).
4. **ИИ-агент (`backend/agent/**`):**
   - Из `backend/`: `python -m unittest discover -s agent/tests -p "test_*.py"` (`test_symlink` автоматически пропускается на Windows без Developer Mode).
5. **Лаунчеры и инфраструктура (`run.py`, `START.bat`, `start.sh`):**
   - `python run.py --check`
6. **Правило:** никогда не заявляй об успехе без свежего вывода команд после последней правки кода.
