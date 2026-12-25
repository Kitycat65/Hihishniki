"""Run the Open City cabinet backed by Gemini's OpenAI-compatible API.

Reads GEMINI_API_KEY or LLM_API_KEY from environment or local backend/.env
(never stored in Git). Supports --defense and --open-browser.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import getpass
import json
import os
from pathlib import Path
import secrets
import socket
import sys
import threading
import time
import webbrowser

import httpx
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
BACKEND = Path(__file__).resolve().parent
HOST = "127.0.0.1"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
DEFAULT_MODEL = "gemini-3.5-flash-lite"


def load_env_config() -> tuple[str, str, str]:
    api_key = (os.environ.get("GEMINI_API_KEY") or os.environ.get("LLM_API_KEY") or "").strip()
    model = (os.environ.get("GEMINI_MODEL") or os.environ.get("LLM_MODEL") or "").strip()
    access_token = (os.environ.get("OPEN_CITY_ACCESS_TOKEN") or "").strip()
    env_file = BACKEND / ".env"
    if env_file.is_file():
        for raw_line in env_file.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key, val = key.strip(), val.strip().strip('"').strip("'")
            if not api_key and key in ("GEMINI_API_KEY", "LLM_API_KEY") and val:
                api_key = val
            elif not model and key in ("GEMINI_MODEL", "LLM_MODEL") and val:
                model = val
            elif not access_token and key == "OPEN_CITY_ACCESS_TOKEN" and val:
                access_token = val
    if not api_key and sys.stdin.isatty():
        api_key = getpass.getpass("Gemini API key (ввод скрыт, можно сохранить в backend/.env как LLM_API_KEY=...) > ").strip()
    if not api_key:
        raise SystemExit(
            "Не найден ключ Gemini API.\n"
            "Добавьте строку LLM_API_KEY=<ваш_ключ> в файл backend/.env (он в .gitignore) и повторите запуск."
        )
    return api_key, model or DEFAULT_MODEL, access_token


def _parse_retry_after(header: str | None) -> float | None:
    if not header:
        return None
    raw = header.strip()
    try:
        val = float(raw)
        if val >= 0:
            return val
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (dt - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError):
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Запуск кабинета с Gemini API (из backend/.env).")
    parser.add_argument("--defense", action="store_true", help="Отдельный чистый профиль только с учебным сайтом.")
    parser.add_argument("--open-browser", action="store_true", help="Открыть личную ссылку в браузере.")
    parser.add_argument("--bind", default=HOST, help="IP-интерфейс прослушивания (по умолчанию 127.0.0.1).")
    parser.add_argument("--port", type=int, default=None, help="Порт сервера (по умолчанию 8786 / 8796).")
    parser.add_argument(
        "--public-host",
        action="append",
        default=[],
        help="Разрешённый внешний Host (можно несколько или через запятую, например 192.168.0.43:8786,*.trycloudflare.com).",
    )
    args = parser.parse_args()

    if not (ROOT / "dist/index.html").is_file():
        raise SystemExit("Сначала соберите фронтенд командой npm run build.")

    api_key, model_name, env_token = load_env_config()
    port = args.port or (8796 if args.defense else 8786)
    bind_host = args.bind.strip() or HOST
    raw_hosts = [*args.public_host, *(os.environ.get("OPEN_CITY_PUBLIC_HOSTS", "").split(","))]
    allowed_hosts = [item.strip() for chunk in raw_hosts for item in chunk.split(",") if item.strip()]
    if bind_host not in ("127.0.0.1", "0.0.0.0"):
        allowed_hosts.append(f"{bind_host}:{port}")
    if str(BACKEND) not in sys.path:
        sys.path.insert(0, str(BACKEND))

    from agent.examples import resolve_storage_dir, seed_case_messages

    data_dir = "Library/Application Support/OpenCityMVP" if sys.platform == "darwin" else ".open-city-mvp"
    storage = resolve_storage_dir(Path.home() / data_dir, mode="gemini", picker=True, defense=args.defense)
    storage.mkdir(mode=0o700, parents=True, exist_ok=True)

    os.environ.update(
        STORAGE_DIR=str(storage),
        CASE_ZIP_PATH=str(storage / "unused.zip"),
        PYTHON_DOTENV_DISABLED="1",
    )

    from agent.editors import EditorHTTPError, IncompleteReply, Ollama, parse_proposal, unique_keys
    from app.config import CASE_DATA_DIR
    from app.moderator import create_app

    class GeminiEditor(Ollama):
        mode = "gemini-api"
        model = model_name
        attempt_limit = 3

        def __init__(self, key: str):
            self._key = key

        def generate(self, system, data, keys):
            payload = {
                "model": self.model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
                ],
            }
            headers = {
                "Authorization": f"Bearer {self._key}",
                "Content-Type": "application/json",
            }
            try:
                with httpx.Client(timeout=90.0) as client:
                    resp = client.post(GEMINI_URL, headers=headers, json=payload)
            except httpx.TimeoutException as exc:
                raise TimeoutError("Gemini API request timed out") from exc
            except httpx.TransportError as exc:
                raise ConnectionResetError(f"Gemini API transport error: {type(exc).__name__}") from exc
            if resp.status_code != 200:
                retry_after = _parse_retry_after(resp.headers.get("retry-after"))
                raise EditorHTTPError(resp.status_code, retry_after=retry_after)
            try:
                body = json.loads(resp.text, object_pairs_hook=unique_keys)
            except json.JSONDecodeError as exc:
                raise IncompleteReply("Неполный JSON-ответ Gemini.") from exc
            choice = body["choices"][0]
            if choice.get("finish_reason") not in (None, "stop"):
                raise IncompleteReply("Генерация Gemini не завершена.")
            try:
                result = parse_proposal(choice["message"]["content"])
            except ValueError as exc:
                raise IncompleteReply(str(exc)) from exc
            if (not isinstance(result, dict) or set(result) != set(keys)
                    or not all(isinstance(s, str) for s in result.values())):
                raise ValueError("Проверьте поля ответа Gemini.")
            return result

    seed_case_messages(CASE_DATA_DIR / "messages.json", defense=args.defense)

    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((bind_host, port))
        except OSError:
            raise SystemExit(f"Порт {port} занят. Остановите предыдущий запуск через Ctrl+C.")

        access = env_token if len(env_token) >= 24 else secrets.token_urlsafe(32)
        app = create_app(
            GeminiEditor(api_key),
            access,
            port,
            defense=args.defense,
            allowed_hosts=allowed_hosts or None,
        )
        url = f"http://{HOST}:{port}/#{access}"
        print(f"Редактор — Gemini API ({model_name})", flush=True)
        print("Личная ссылка на кабинет. Не пересылайте её и не показывайте на записи.", flush=True)
        print(url, flush=True)
        for pub in allowed_hosts:
            if not pub.startswith("*."):
                scheme = "http" if ":" in pub else "https"
                print(f"{scheme}://{pub}/#{access}", flush=True)
        print("Для остановки нажмите Control + C в этом окне.", flush=True)

        server = uvicorn.Server(
            uvicorn.Config(
                app,
                host=bind_host,
                port=port,
                proxy_headers=bool(allowed_hosts),
                access_log=False,
                log_level="warning",
            )
        )
        if args.open_browser:
            def open_when_ready():
                for _ in range(80):
                    if server.started:
                        webbrowser.open(url)
                        return
                    time.sleep(0.1)
            threading.Thread(target=open_when_ready, daemon=True).start()
        server.run(sockets=[sock])


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
