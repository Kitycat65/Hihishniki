# Тестирование и проверка проекта

Перед любым PR или деплоем на Orange Pi проверяйте все контуры, затронутые вашими изменениями.

## 1. Фронтенд (ESLint + TypeScript + Vite)

Из корня репозитория:
```sh
npm run lint
npm run build
```
Оба шага должны завершиться с кодом `0` (0 ошибок и 0 предупреждений ESLint).

## 2. Юнит- и интеграционные тесты бэкенда (`unittest`)

Из каталога `backend/`:
```sh
# Основной набор (139 тестов: API, GitSandbox, визуальный редактор, T3 форма, T7/off_topic, переключение живых моделей, откаты, безопасность)
python -m unittest discover -s tests -p "test_*.py" -v

# Тесты ИИ-агента (19 тестов: валидация карточек, JSON-транспорт, демо)
python -m unittest discover -s agent/tests -p "test_*.py" -v
```

> На Windows без режима разработчика (Developer Mode) тест `agent/tests/test_agent.py::test_symlink` автоматически пропускается (`skipTest` при `WinError 1314`). В GitHub Actions CI (Ubuntu) проходят 100% тестов обоих наборов.

## 3. Быстрые QA юнит-тесты и синтаксис превью-скриптов (Node.js)

Из корня репозитория:
```sh
node --test qa/attempt-comparison/compare.test.mjs
node --test qa/customer-report/logic.mjs
node --check backend/app/preview_scripts/picker.js
node --check backend/app/preview_scripts/compare.js
node --check backend/app/preview_scripts/measure.js
```

## 4. Проверка лаунчера и окружения

```sh
python run.py --check
```

## 5. E2E smoke-тест (Playwright, при необходимости)

```sh
node qa/smoke.cjs --edge
```

## 6. GitHub Actions CI (`.github/workflows/ci.yml`)

Запускается автоматически на каждый `push` и `pull_request` в `main`:
1. `frontend`: `npm ci` → `npm run lint` → `npm run build` → `node --test qa/attempt-comparison/compare.test.mjs` → `node --test qa/customer-report/logic.mjs` → `node --check backend/app/preview_scripts/{picker,compare,measure}.js`
2. `backend`: сборка `dist/` → `pip install -r backend/requirements.txt` → `python run.py --check` → `unittest discover -s tests` → `unittest discover -s agent/tests`
