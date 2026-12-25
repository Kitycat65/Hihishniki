"""One-command launcher for Open City (Windows / macOS / Linux).

Usage:
  python run.py              # Test mode (no AI/keys needed, port 8787)
  python run.py local        # Local Ollama qwen3:8b (port 8784)
  python run.py tusur        # TUSUR Qwen API (port 8785)
  python run.py defense      # Clean defense demo (port 8797)
  python run.py local --defense
  python run.py --rebuild    # Force frontend rebuild before launch
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"
VENV = BACKEND / ".venv"
IS_WIN = os.name == "nt"
VENV_PY = VENV / ("Scripts/python.exe" if IS_WIN else "bin/python")
DIST_INDEX = ROOT / "dist" / "index.html"


def step(msg: str) -> None:
    print(f"[Открытый город] {msg}", flush=True)


def run_cmd(cmd: list[str], cwd: Path = ROOT) -> None:
    result = subprocess.run(cmd, cwd=str(cwd))
    if result.returncode != 0:
        raise SystemExit(f"Ошибка при выполнении команды: {' '.join(cmd)}")


def npm_exe() -> str:
    for name in ("npm.cmd", "npm") if IS_WIN else ("npm",):
        found = shutil.which(name)
        if found:
            return found
    raise SystemExit("Не найден Node.js / npm. Установите Node.js 20+ и повторите запуск.")


def src_is_newer_than_dist() -> bool:
    if not DIST_INDEX.is_file():
        return True
    dist_mtime = DIST_INDEX.stat().st_mtime
    for folder in (ROOT / "src",):
        if not folder.is_dir():
            continue
        for item in folder.rglob("*"):
            if item.is_file() and item.stat().st_mtime > dist_mtime:
                return True
    return False


def ensure_frontend(force_rebuild: bool) -> None:
    if not force_rebuild and not src_is_newer_than_dist():
        return
    npm = npm_exe()
    if not (ROOT / "node_modules").is_dir():
        step("Устанавливаю зависимости фронтенда (npm ci)...")
        run_cmd([npm, "ci"], cwd=ROOT)
    step("Собираю фронтенд (npm run build)...")
    run_cmd([npm, "run", "build"], cwd=ROOT)


def ensure_backend_venv() -> Path:
    if not VENV_PY.is_file():
        step("Создаю Python-окружение backend/.venv...")
        run_cmd([sys.executable, "-m", "venv", str(VENV)], cwd=ROOT)
    check = subprocess.run(
        [str(VENV_PY), "-c", "import fastapi, uvicorn, sqlalchemy, httpx"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    if check.returncode != 0:
        step("Устанавливаю зависимости бэкенда (requirements.txt)...")
        run_cmd([str(VENV_PY), "-m", "pip", "install", "-q", "-r", str(BACKEND / "requirements.txt")], cwd=ROOT)
    return VENV_PY


def port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def ollama_running() -> bool:
    return port_in_use(11434)


def main() -> None:
    parser = argparse.ArgumentParser(description="Быстрый запуск кабинета «Открытый город».")
    parser.add_argument(
        "mode",
        nargs="?",
        default="test",
        choices=("test", "local", "tusur", "defense", "gemini"),
        help="Режим запуска: test (по умолчанию), local (Ollama), tusur (Qwen ТУСУР), defense (защита), gemini (Gemini API из backend/.env).",
    )
    parser.add_argument("--defense", action="store_true", help="Отдельный чистый профиль только с учебным сайтом.")
    parser.add_argument("--rebuild", action="store_true", help="Принудительно пересобрать фронтенд перед запуском.")
    parser.add_argument("--no-browser", action="store_true", help="Не открывать браузер автоматически.")
    parser.add_argument("--menu", action="store_true", help="Показать простое меню выбора режима.")
    parser.add_argument("--check", action="store_true", help="Только проверить и подготовить окружение без запуска сервера.")
    args = parser.parse_args()

    mode = args.mode
    menu_defense = False
    if args.menu and not args.check:
        print("=====================================================")
        print("  Открытый город — быстрый запуск сервера")
        print("=====================================================")
        print("  [1] Qwen ТУСУРа (qwen4-35b-a3b, порт 8785) [Enter]")
        print("  [2] Qwen ТУСУРа — режим защиты (--defense, порт 8795)")
        print("  [3] Локальный Qwen через Ollama (порт 8784)")
        print("  [4] Тест без ИИ и ключей (порт 8787)")
        print("  [5] Gemini API — локальные тесты (порт 8786)")
        print("=====================================================")
        try:
            choice = input("Выберите режим [1-5, Enter = 1]: ").strip() or "1"
        except EOFError:
            choice = "1"
        if choice == "2":
            mode = "tusur"
            menu_defense = True
        else:
            mode = {"1": "tusur", "3": "local", "4": "test", "5": "gemini"}.get(choice, "tusur")

    defense = args.defense or menu_defense or mode == "defense"
    mvp_mode = "test" if mode == "defense" else mode

    ensure_frontend(args.rebuild)
    py = ensure_backend_venv()

    if args.check:
        step("Окружение полностью готово к запуску.")
        return

    port_table = (
        {"local": 8794, "tusur": 8795, "gemini": 8796, "test": 8797}
        if defense
        else {"local": 8784, "tusur": 8785, "gemini": 8786, "test": 8787}
    )
    port = port_table[mvp_mode]
    if port_in_use(port):
        raise SystemExit(
            f"Порт {port} уже занят (возможно, сервер уже запущен).\n"
            f"Закройте предыдущее окно сервера (Ctrl+C) и запустите снова."
        )

    if mvp_mode == "gemini":
        cmd = [str(py), "-B", str(BACKEND / "start_gemini.py")]
    else:
        cmd = [str(py), "-B", str(BACKEND / "start_mvp.py"), mvp_mode, "--picker"]
    if defense:
        cmd.append("--defense")
    if mvp_mode == "local" and ollama_running():
        cmd.append("--running-ollama")
    if not args.no_browser:
        cmd.append("--open-browser")

    env = dict(os.environ, PYTHONUTF8="1")
    step(f"Запускаю сервер ({mvp_mode}{', защита' if defense else ''}) на порту {port}...")
    try:
        raise SystemExit(subprocess.call(cmd, cwd=str(ROOT), env=env))
    except KeyboardInterrupt:
        step("Сервер остановлен.")


if __name__ == "__main__":
    main()
