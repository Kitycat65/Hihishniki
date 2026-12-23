# Общая сборка на своём ноутбуке

Фронтенд и бэкенд лежат в одном репозитории. Запускается один сервер, он же отдаёт собранный интерфейс. Задачи, загруженные сайты и история у каждого свои. Установка новой версии кода не синхронизирует базы.

## Сообщение для Codex после публикации ветки

> Открой https://github.com/Kitycat65/Hihishniki, ветку codex/unified-editor. Сохрани мою текущую работу. Склонируй эту ветку в отдельную папку, если в ней ещё нет копии. Проверь наличие TEAM_START.md и последний коммит. Собери кабинет по инструкции TEAM_START.md. Проверь Git, Node.js, Python и доступность локальной Ollama с qwen3:8b. Если модели нет, предупреди перед загрузкой. Запусти local --picker --running-ollama --open-browser, проверь, что кабинет открылся с Qwen. Не меняй main и ничего не отправляй в GitHub. Если моя машина не тянет модель, запусти test --picker и сообщи мне об этом.

## Первый запуск

Если получили архив, распакуйте в отдельную папку и откройте терминал в ней. Готовая папка dist позволяет пропустить npm ci и npm run build. Для исходников из GitHub нужны обе команды. Нужны Git в PATH, Python 3.10+ и, для сборки из исходников, Node.js с npm. На Mac проверено с Node.js 24.

Для GitHub после публикации используйте свободное имя каталога.

```sh
git clone --branch codex/unified-editor --single-branch https://github.com/Kitycat65/Hihishniki.git Hihishniki-preview
cd Hihishniki-preview
git log -1 --oneline
```

Запустите Ollama на своём компьютере. Проверьте `ollama list`. Если qwen3:8b нет, для её загрузки потребуется интернет и несколько гигабайт места. Команда загрузки — `ollama pull qwen3:8b`. Личный ключ Влада не нужен.

### Windows PowerShell

```powershell
npm.cmd ci
npm.cmd run build
py -3 -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\backend\.venv\Scripts\python.exe -B backend/start_mvp.py local --picker --running-ollama --open-browser
```

### macOS и Linux

```sh
npm ci
npm run build
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
backend/.venv/bin/python -B backend/start_mvp.py local --picker --running-ollama --open-browser
```

При повторном запуске достаточно последней команды. Порт 8784, индикатор «Qwen3 8B · на Mac» на Mac или «Qwen3 8B · локально» в остальных системах. Для теста без Ollama замените `local --picker --running-ollama` на `test --picker` (8787). Для показа только учебного сайта добавьте `--defense` (8794 для локальной Qwen, 8797 для теста). В каждом профиле своя история. Личная ссылка на кабинет содержит временный код. Не пересылайте её.

## Обновление отдельной копии

Остановите сервер через Control + C. Проверьте `git status -sb`. В чистой копии ветки codex/unified-editor выполните `git pull --ff-only`, повторите установку зависимостей, сборку и запуск. При расхождении веток или несохранённых изменениях используйте другую папку. Для просмотра не требуется слияние в main.
