---
name: commit-and-push
description: Быстрый и экономный по токенам коммит и пуш правок в Git (Conventional Commits, проверка секретов, rebase, 1 команда PowerShell). Использовать при запросах «коммитим», «пушим», «залей в main».
---

# Commit & Push (low-token)

Выполняй за **один** вызов `run_command` без лишних шагов и перепроверок.

1. **Безопасность:** проверь `git status -s`; никогда не добавляй `.env`, `.deploy.env`, `*.db`, `*.sqlite`, `dist/`, `node_modules/`, `.venv/`, `.vs/`, `.worktrees/`.
2. **Индексация:** добавляй только файлы текущей задачи (`git add <paths>`), не используй слепой `git add -A` при наличии посторонних untracked-файлов.
3. **Не перезапускай тесты**, если `lint`/`build`/тесты уже пройдены на текущем diff без последующих правок.
4. **Одна команда в Windows PowerShell 5.1** (без `&&`, проверка `$LASTEXITCODE`, всегда с телом коммита через второй `-m`):
   ```powershell
   cd "C:\Users\Alebar\Desktop\AnyProject\Hakaton\Hihishniki"; git add <files>; git commit -m "<type>(<scope>): <короткий заголовок> (T-XX)" -m "- <что изменено и зачем>`n- <ключевые детали/файлы>`n- Проверка: <lint/build/tests>"; $c=$LASTEXITCODE; if ($c -eq 0) { git pull --rebase origin main; $r=$LASTEXITCODE; if ($r -eq 0) { git push origin main; $p=$LASTEXITCODE } else { $p=-1 } } else { $r=-1; $p=-1 }; Write-Host "EXIT: c=$c r=$r p=$p"; git log -1 --oneline
   ```
5. **Формат сообщения коммита:**
   - **Заголовок:** Conventional Commits (`feat`, `fix`, `refactor`, `docs`, `chore`) до ~72 символов; при наличии номера задачи из Discord добавляй `(T-XX)` в конец.
   - **Описание (обязательно, второй `-m`):** 2–4 коротких пункта на русском (`- ...`): суть изменений, причина/эффект для пользователя и результат проверки (`lint`, `build`, тесты). Без воды и без секретов.
6. **Ответ пользователю:** максимум 2 строки — короткий SHA, заголовок коммита и ссылка на изменённые файлы. Без повторного пересказа diff.
