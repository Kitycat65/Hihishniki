# Запуск общей сборки (`main`) на своём ноутбуке

Фронтенд и бэкенд лежат в одном репозитории. Актуальная ветка команды — **`main`**. Запускается один сервер, который раздаёт собранный интерфейс и API кабинета. Задачи, загруженные сайты и история хранятся локально у каждого пользователя и не синхронизируются через Git.

## Быстрый запуск в 1 клик (рекомендуется)

Нужны **Git** в `PATH`, **Python 3.10+** и **Node.js 20+** с `npm`. Лаунчер `run.py` сам проверит и соберёт `dist/`, создаст `backend/.venv`, поставит зависимости и откроет кабинет в браузере.

### Клонирование актуального `main`

```sh
git clone --branch main https://github.com/Kitycat65/Hihishniki.git Hihishniki-main
cd Hihishniki-main
```

### Windows
- **Двойной клик по `START.bat`** в корне репозитория и выбор режима в меню (`Enter` = режим `1` без ИИ и ключей).
- Или одной командой в PowerShell:
  ```powershell
  py -3 run.py            # Тест без ИИ (порт 8787)
  py -3 run.py local      # Локальный Qwen через Ollama (порт 8784)
  py -3 run.py tusur      # Qwen ТУСУРа (порт 8785)
  py -3 run.py defense    # Режим защиты — чистый учебный сайт (порт 8797)
  py -3 run.py gemini     # Gemini API из локального backend/.env (порт 8786)
  ```

### macOS и Linux

```sh
./start.sh              # Тест без ИИ (порт 8787)
./start.sh local        # Локальный Qwen через Ollama (порт 8784)
./start.sh tusur        # Qwen ТУСУРа (порт 8785)
./start.sh defense      # Режим защиты — чистый учебный сайт (порт 8797)
./start.sh gemini       # Gemini API из локального backend/.env (порт 8786)
```

Для режима `local` предварительно запустите Ollama и проверьте `ollama list` (при отсутствии модели: `ollama pull qwen3:8b`).
Для режима `gemini` добавьте `LLM_API_KEY=<ваш_ключ>` в локальный `backend/.env` (файл в `.gitignore`, в Git не попадает).

## Промпт для ИИ-агента при первом развёртывании

> Открой https://github.com/Kitycat65/Hihishniki, ветку `main`. Прочитай `AGENTS.md` и `docs/TEAM_START.md`. Склонируй `main` в отдельную папку, если копии ещё нет. Проверь Git, Node.js, Python и наличие локальной Ollama с `qwen3:8b`. Запусти `python run.py local` (или `python run.py test`, если Ollama недоступна) и проверь, что кабинет открылся.

## Как вносить изменения в команде

1. Переключитесь на `main` и подтяните свежее состояние: `git checkout main && git pull --ff-only`.
2. Создайте короткую feature-ветку от `main` под одну задачу (`git checkout -b fix/...` или `feat/...`).
3. Перед пушем выполните проверки из [`docs/agents/testing.md`](agents/testing.md) (`npm run lint`, `npm run build`, QA-тесты Node и `node --check backend/app/preview_scripts/*.js`, `python run.py --check`, `unittest` для `backend/tests` и `backend/agent/tests`).
4. Откройте Pull Request в `main` — GitHub Actions автоматически проверит сборку и тесты; после мержа ветку можно удалить. Выкладка на Orange Pi — через `DEPLOY_OPI.bat` / `python deploy_opi.py`.
