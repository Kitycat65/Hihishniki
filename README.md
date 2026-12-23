# Открытый город

Кабинет модератора для проверки правок учебного сайта. Человек подтверждает карточку задачи, сравнивает предложенную версию с рабочей и отдельно решает, применять ли её. Журнал хранит исходное сообщение, версии карточки, попытки и решения.

## Быстрый старт без ключа и модели

Если нужно проверить агента из терминала, достаточно Python 3.10+ и Git. Из корня репозитория выполните

```sh
cd backend
python3 -m agent
```

В Windows вместо `python3` можно использовать `py -3`. Демо работает во временной папке и показывает сценарий T1 с тестовым редактором.

## Кабинет в браузере

Понадобятся Git, Python и Node.js с npm. Для локальной проверки использовались Python 3.14 и Node.js 24. Начните из корня репозитория.

### macOS и Linux

```sh
npm ci
npm run build
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
backend/.venv/bin/python -B backend/start_mvp.py test --open-browser
```

### Windows PowerShell

```powershell
npm.cmd ci
npm.cmd run build
py -3 -m venv backend/.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\backend\.venv\Scripts\python.exe -B backend\start_mvp.py test --open-browser
```

В первом запуске выберите T1, нажмите стрелку, проверьте карточку и нажмите «Подтвердить карточку» и «Выполнить тест». Сравните изменения кода и обе страницы. В тестовом режиме предложение формирует Python без обращения к модели. Кабинет работает на компьютере того, кто его запустил. Для остановки нажмите Ctrl+C в терминале.

Также поддерживаются загрузка сторонних статических сайтов из `.zip` (`POST /api/projects/upload`), статистика проекта (`GET /api/projects/{project_key}/stats`), откат и отмена отката в локальном Git, а также уточнение расплывчатых запросов (`POST /api/tasks/{task_id}/clarify`).

В кабинете уточнения до подтверждения работают по локальным правилам. Выбор элемента, перенос, загрузка картинок и обзор сайта описаны в [руководстве по редактору](VISUAL_PICKER.md).

[Возможности кабинета и режимы Qwen](TEAM_MVP.md) · [Модуль агента](backend/agent/README.md) · [Бэкенд](backend/README.md)
