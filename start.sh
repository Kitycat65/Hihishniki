#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if [ -x "backend/.venv/bin/python" ]; then
  PY="backend/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PY="python3"
elif command -v python >/dev/null 2>&1; then
  PY="python"
else
  echo "[ОШИБКА] Python 3 не найден. Установите Python 3.10+ и повторите запуск."
  exit 1
fi

exec "$PY" run.py "${@:-test}"
