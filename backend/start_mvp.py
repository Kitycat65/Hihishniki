"""One private instance, one explicitly selected editor. Never passes the key to JS."""
import argparse
import getpass
import http.client
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import warnings

from agent.editors import Ollama, Qwen, TestEditor
from agent.examples import demo_messages

ROOT = Path(__file__).resolve().parents[1]
HOST = "127.0.0.1"
OLLAMA = Path.home() / "Applications/Ollama.app/Contents/Resources/ollama"


def available():
    client = http.client.HTTPConnection(HOST, 11434, timeout=2)
    try:
        client.request("GET", "/api/tags")
        res = client.getresponse()
        models = json.loads(res.read(262144))["models"]
        if not any(item["name"] == Ollama.model for item in models):
            raise SystemExit("В локальной библиотеке нет qwen3:8b.")
        return True
    except ConnectionRefusedError:
        return False
    finally:
        client.close()


def local_process():
    if available():
        raise SystemExit("Порт 11434 занят. Закройте другую Ollama и снова запустите кабинет.")
    if not OLLAMA.is_file():
        raise SystemExit("Запустите свою Ollama с qwen3:8b и добавьте --running-ollama.")
    env = dict(os.environ, OLLAMA_HOST=HOST + ":11434", OLLAMA_NO_CLOUD="1",
               OLLAMA_KV_CACHE_DISK_SIZE="0", OLLAMA_NUM_PARALLEL="1", OLLAMA_MAX_LOADED_MODELS="1")
    return subprocess.Popen([str(OLLAMA), "serve"], env=env, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)


def university():
    if not sys.stdin.isatty():
        raise SystemExit("Для ввода ключа нужен Терминал.")
    base = os.getenv("QWEN_BASE_URL") or input("HTTPS-адрес API из инструкции ТУСУРа > ").strip()
    ca = os.getenv("QWEN_CA_FILE") or input("Путь к файлу сертификата ТУСУРа > ").strip()
    # Check the operator-supplied server and CA without sending any credential.
    probe = Qwen(base, Path(ca).expanduser(), "probe")
    conn = http.client.HTTPSConnection(probe.host, probe.port, context=probe.context, timeout=8)
    try:
        conn.request("GET", "/v1/models")
        if conn.getresponse().status not in (200, 401):
            raise SystemExit("Проверьте адрес сервера ТУСУРа. Задание не отправлено.")
    finally:
        conn.close()
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        key = getpass.getpass("Ключ ТУСУРа (ввод скрыт) > ")
    return Qwen(base, Path(ca).expanduser(), key)



def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["local", "tusur", "test"])
    parser.add_argument("--open-browser", action="store_true")
    parser.add_argument("--running-ollama", action="store_true", help="Подключиться к своей запущенной Ollama")
    args = parser.parse_args()
    if args.running_ollama and args.mode != "local":
        parser.error("--running-ollama доступен только в режиме local")
    port = 8766 if args.mode == "test" else 8765
    os.umask(0o077)
    profile = "team-test" if args.mode == "test" else args.mode
    data = "Library/Application Support/OpenCityMVP" if sys.platform == "darwin" else ".open-city-mvp"
    storage = Path.home() / data / profile
    storage.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not (ROOT / "dist/index.html").is_file():
        raise SystemExit("Сначала соберите фронтенд из корня репозитория командой npm run build.")
    # Do not use any existing team database, untrusted case archives or remote endpoint.
    os.environ.update(STORAGE_DIR=str(storage), CASE_ZIP_PATH=str(storage/"unused.zip"),
                      PYTHON_DOTENV_DISABLED="1")
    import uvicorn
    from app.config import CASE_DATA_DIR
    from app.moderator import create_app
    examples = CASE_DATA_DIR / "messages.json"
    if not examples.is_file():
        examples.write_text(json.dumps(demo_messages(), ensure_ascii=False), encoding="utf-8")
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((HOST, port))
        except OSError:
            raise SystemExit(f"Порт {port} занят. Остановите предыдущий запуск через Control + C в его Терминале.")
        child = local_process() if args.mode == "local" and not args.running_ollama else None
        try:
            if args.mode == "local":
                for _ in range(60):
                    if child and child.poll() is not None:
                        raise SystemExit("Ollama остановилась при запуске.")
                    if available() and (child is None or child.poll() is None):
                        break
                    time.sleep(.25)
                else:
                    raise SystemExit("Ollama не успела запуститься.")
                editor = Ollama()
            elif args.mode == "tusur":
                editor = university()
            else:
                editor = TestEditor()
            access = secrets.token_urlsafe(32)
            app = create_app(editor, access, port)
            url = f"http://{HOST}:{port}/#{access}"
            print("Редактор —", editor.mode, flush=True)
            print("Личная ссылка на кабинет. Не пересылайте её и не показывайте на записи.", flush=True)
            print(url, flush=True)
            print("Для остановки нажмите Control + C в этом окне.",flush=True)
            server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=port, proxy_headers=False,
                                                  access_log=False, log_level="warning"))
            if args.open_browser:
                import threading, webbrowser
                def open_when_ready():
                    for _ in range(80):
                        if server.started:
                            webbrowser.open(url)
                            return
                        time.sleep(.1)
                threading.Thread(target=open_when_ready, daemon=True).start()
            server.run(sockets=[sock])
        finally:
            if child and child.poll() is None:
                child.terminate()
                child.wait(timeout=10)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, EOFError, getpass.GetPassWarning) as exc:
        sys.exit(f"Проверьте режим, подключение и сертификат. {type(exc).__name__}")
