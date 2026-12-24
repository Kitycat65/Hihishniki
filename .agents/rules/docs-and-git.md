---
trigger: glob
globs: "**/AGENTS.md, CLAUDE.md, README.md, docs/**/*.md, .agents/**, .github/workflows/*.yml"
description: Documentation synchronization, Git hygiene, and repository structure rules
---

При работе с документацией, правилами или CI:

- Всегда держите `AGENTS.md`, локальные `*/AGENTS.md` и `docs/agents/` синхронными с фактическими путями файлов и контрактами API.
- Не дублируйте подробные детали бэкенда в корневом `AGENTS.md` — корневой файл остаётся компактным маршрутизатором.
- Никогда не добавляйте в документацию или коммиты реальные ключи API, пароли SSH, файлы `.env` / `.deploy.env` или личные ссылки с `#<access_token>`.
- Не коммитьте мусор IDE (`.vs/`, `.idea/`) и временные директории (`.worktrees/`, `dist/`, `backend/.venv/`).
