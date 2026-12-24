# Репетиция защиты «Открытого города»

Запускайте из корня ветки `codex/vlad-defense`. Сценарий открывает отдельный профиль `--defense --picker` со свежей SQLite и копией учебного сайта. Автоматический прогон имитирует клики модератора, включая подтверждение карточки и приёмку после сравнения. Файл [t2.test-data.json](t2.test-data.json) содержит только синтетические ответы для проверки.

## Windows PowerShell · проверено в Edge

```powershell
npm.cmd ci
npm.cmd run build
py -3 -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
$qaTools = Join-Path $env:TEMP ('defense-tools-' + [guid]::NewGuid().ToString())
npm.cmd install --prefix $qaTools playwright-core@1.66.1
$env:NODE_PATH = Join-Path $qaTools node_modules
node qa/defense/run.cjs test
node qa/defense/run.cjs test
```

## macOS · команды подготовлены для проверки

```sh
npm ci
npm run build
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
qa_tools=$(mktemp -d)
npm install --prefix "$qa_tools" playwright-core@1.66.1
"$qa_tools/node_modules/.bin/playwright-core" install chromium
export NODE_PATH="$qa_tools/node_modules"
node qa/defense/run.cjs test
node qa/defense/run.cjs test
```

## Живая модель и показ

- `node qa/defense/run.cjs local` запускает те же проверки через уже работающую Ollama с `qwen3:8b` по адресу `127.0.0.1:11434`. Запуск с моделью использует `--defense --picker --running-ollama`. Проверьте наличие модели через `ollama list`.
- `node qa/defense/run.cjs test --manual` открывает отдельное окно браузера. Для живой модели замените `test` на `local`. В этом режиме человек вводит ответы заказчика, проверяет карточку, сравнивает версии и сам принимает решения. Завершите показ закрытием окна или нажмите Ctrl+C в терминале.
- Порты кабинета `8797` для `test` и `8794` для `local`. При занятом порте запуск останавливается с сообщением. При штатном завершении временная папка удаляется.
- Код выхода `0` означает успешный прогон, `1` — сбой, `2` — живой прогон пропущен из-за отсутствия Ollama или нужной модели. Подмены редактора нет.

[План показа на 3–5 минут](DEMO.md) · [Результаты прогонов](REPORT.md)
