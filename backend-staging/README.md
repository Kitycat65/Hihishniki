# Git-песочница учебного сайта

Пункты 1 и 3 задания. Сервис принимает готовое предложение в JSON, показывает правку в staging и изменяет рабочий сайт по отдельному запросу на принятие. Подключение Qwen пропущено.

Нужны Python 3.12+ и Git в `PATH`. Дополнительные пакеты устанавливать не нужно.

## Запуск

Из корня проекта в PowerShell:

```powershell
python -m backend.server --port 8000
```

Сервис слушает `127.0.0.1:8000`. По умолчанию данные записываются в `.sandbox/`. Рабочий Git-репозиторий проекта находится в `.sandbox/projects/<project_id>/site/`, а предпросмотры в `.sandbox/staging/<stage_id>/site/`. Оригинал в `site_seed/` служит источником для новых проектов.

## Ручная проверка

Оставьте сервер запущенным. Во втором окне PowerShell создайте новый проект и подготовьте правку T1:

```powershell
$base = 'http://127.0.0.1:8000'
$project = 'demo-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$api = "$base/api/projects/$project"

function Send-SandboxJson($url, $data) {
    $json = ConvertTo-Json -InputObject $data -Depth 10
    Invoke-RestMethod -Uri $url -Method Post -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($json))
}

$created = Send-SandboxJson "$base/api/projects" @{ project_id = $project }
$live = $base + $created.site_url
$before = [IO.File]::ReadAllText((Resolve-Path 'site_seed/index.html').Path)
$attempt = Send-SandboxJson "$api/attempts" @{
    task_id = 't1'
    title = 'Изменить подпись кнопки'
    page = 'index.html'
    files = @('index.html')
    changed_files = @{ 'index.html' = $before.Replace('Далее', 'Открыть карточку') }
}
$attempt.changes[0].unified_diff
$live
$base + $attempt.preview_url
```

Откройте обе напечатанные ссылки. На рабочем сайте кнопка всё ещё «Далее». В предпросмотре кнопка «Открыть карточку» и ведёт на прежнюю страницу занятия.

```powershell
$accepted = Send-SandboxJson "$api/apply" @{ stage_id = $attempt.stage_id }
$accepted.commit_hash
$rollback = Send-SandboxJson "$api/rollback/preview" @{
    task_id = 't1'
    commit_hash = $accepted.commit_hash
}
$rollback.has_conflicts
$base + $rollback.preview_url
```

Обновите рабочий сайт. На нём уже видна надпись «Открыть карточку». В предпросмотре отката снова «Далее». `has_conflicts` равен `False`.

```powershell
Send-SandboxJson "$api/rollback/confirm" @{ stage_id = $rollback.stage_id }
git -C ".sandbox/projects/$project/site" log -3 --oneline
```

После обновления рабочего сайта кнопка снова «Далее». В Git сверху вниз видны `Revert Task #t1`, `Task #t1: Изменить подпись кнопки` и `Initial site`.

Автоматический прогон:

```powershell
python -m unittest discover -s tests -v
```

## Контракт для интеграции

Все операции принимают JSON по POST. Пути в таблице, кроме первого, идут после `/api/projects/{project_id}`. Ссылки `site_url` и `preview_url` открываются по GET.

| Путь | Поля JSON | Ответ |
| --- | --- | --- |
| `/api/projects` | `project_id` | `commit_hash`, `site_url` |
| `/attempts` | `task_id`, `title`, `page`, `files`, `changed_files` | `stage_id`, `preview_url`, `changes`, `warnings`, `out_of_scope_files` |
| `/apply` | `stage_id` попытки | `commit_hash` |
| `/rollback/preview` | `task_id`, `commit_hash`, необязательный `page` | `stage_id`, `preview_url`, `changes`, `has_conflicts`, `conflict_files`, `conflict_details` |
| `/rollback/confirm` | `stage_id` предпросмотра отката | `commit_hash` |

`changed_files` сопоставляет имя существующего файла и его полный новый текст. Каждый элемент `changes` содержит `path`, `before`, `after`, `unified_diff`, `lines_added` и `lines_removed`. `files` берётся из карточки задачи. При пустом списке предупреждения рассчитываются относительно `page`.

Для принятия и подтверждения отката интерфейс вызывает соответствующий маршрут после действия человека. При конфликте отката или изменении рабочего коммита после подготовки staging сервер возвращает HTTP 409. API предназначен для локального запуска. Для браузерной интеграции фронтенд может проксировать маршруты API и предпросмотра через свой сервер.
