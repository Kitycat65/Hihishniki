"""One private instance, one explicitly selected editor. Never passes the key to JS."""
import argparse
import getpass
import http.client
import json
import os
from pathlib import Path
import runpy
import secrets
import socket
import subprocess
import sys
import time
import warnings

from agent.editors import Ollama, Qwen, TestEditor
from agent.examples import demo_messages
from mac_keychain import KeychainError, MacKeychain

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


def cable_settings():
    folder = ROOT.parent / "Материалы" / "04 Qwen"
    network = runpy.run_path(str(folder / "Сеть ТУСУРа без ключа.command"))
    config = network["config"]
    return folder, network, f'https://{config["HOST"]}:{config["PORT"]}/v1'


def cable_api():
    """Check the pinned certificate and cable before accessing the stored key."""
    folder, network, base = cable_settings()
    config = network["config"]
    try:
        context = config["tls_context"]()
    except config["Problem"] as exc:
        raise SystemExit(str(exc)) from None
    device = network["ethernet"]()
    if not device:
        raise SystemExit("Нет активного USB Ethernet с IPv4. Подключите кабель ТУСУРа и повторите запуск.")
    if not network["check"](context, device):
        raise SystemExit("Нет доступа к Qwen по кабелю ТУСУРа. Ключ и задания не отправлены.")
    return base, folder / config["CERT"], network["cable_connection"](device)


def read_key():
    if not sys.stdin.isatty():
        raise SystemExit("Для ввода ключа нужен Терминал.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass("Ключ ТУСУРа без слова Bearer (ввод скрыт) > ").strip()


class KeyRejected(Exception):
    pass


def authenticate(base, ca, factory, key):
    editor = Qwen(base, ca, key, connection_factory=factory)
    conn = factory(editor.host, editor.port, context=editor.context, timeout=10)
    try:
        conn.request("GET", "/v1/models", headers={"Authorization": "Bearer " + key})
        response = conn.getresponse()
        status = response.status
        if status in (401, 403):
            raise KeyRejected()
        if status != 200:
            raise SystemExit(f"ТУСУР вернул HTTP {status}. Повторите запуск позже.")
        listing = json.loads(response.read(1024 * 1024))
        if editor.model not in [row.get("id") for row in listing.get("data", [])]:
            raise SystemExit("В списке ТУСУРа нет выбранной модели. Уточните её название у преподавателя.")
    finally:
        conn.close()
    return editor


def wired_editor(*, remember=False, replace=False):
    base, ca, factory = cable_api()
    store = None
    if remember or replace:
        try:
            store = MacKeychain(base)
            if not replace:
                saved = store.get()
                if saved is not None:
                    try:
                        cached = saved.decode("ascii")
                        if not cached or not cached.isprintable() or " " in cached:
                            raise KeyRejected()
                        editor = authenticate(base, ca, factory, cached)
                    except (KeyRejected, UnicodeDecodeError):
                        print("Сохранённый ключ не принят. Введите новый для проверки.")
                    else:
                        print("Ключ из связки ключей проверен. Модель ТУСУРа доступна.")
                        return editor
        except KeychainError as exc:
            if replace:
                raise
            print(exc, "Ключ будет действовать только до остановки кабинета.")
            store = None
    if store is not None:
        print("После успешной проверки ключ сохранится в связке ключей этого Mac.")
    key = read_key()
    try:
        editor = authenticate(base, ca, factory, key)
    except KeyRejected:
        raise SystemExit("ТУСУР не принял ключ. Запись в связке ключей не изменена.") from None
    if store is not None:
        try:
            store.save(key.encode("ascii"))
        except KeychainError as exc:
            if replace:
                raise
            print(exc, "Ключ не сохранён. Кабинет продолжит работу до остановки.")
        else:
            print("Ключ ТУСУРа сохранён в связке ключей macOS.")
    return editor


def manage_key():
    print("Ключ ТУСУРа для запуска 08. Работающий кабинет продолжит использовать текущий ключ.")
    choice = input("1 — сохранить или заменить, 2 — удалить, Enter — отмена > ").strip()
    if choice == "1":
        wired_editor(replace=True)
    elif choice == "2":
        if input("Для удаления ключа запуска 08 введите УДАЛИТЬ > ").strip() == "УДАЛИТЬ":
            _, _, base = cable_settings()
            print("Запись удалена." if MacKeychain(base).forget() else "Сохранённого ключа нет.")
    else:
        print("Изменений нет.")


def _load_local_env() -> dict[str, str]:
    env_path = Path(__file__).resolve().parent / ".env"
    values: dict[str, str] = {}
    if not env_path.is_file():
        return values
    for raw in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def university():
    file_env = _load_local_env()
    base = (os.getenv("QWEN_BASE_URL") or file_env.get("QWEN_BASE_URL") or "").strip()
    ca = (os.getenv("QWEN_CA_FILE") or file_env.get("QWEN_CA_FILE") or "").strip()
    key = (os.getenv("QWEN_API_KEY") or file_env.get("QWEN_API_KEY") or "").strip()
    if not base:
        if not sys.stdin.isatty():
            raise SystemExit("Задайте QWEN_BASE_URL в backend/.env или запустите в Терминале.")
        base = input("HTTPS-адрес API из инструкции ТУСУРа > ").strip()
    if not ca:
        if not sys.stdin.isatty():
            raise SystemExit("Задайте QWEN_CA_FILE в backend/.env или запустите в Терминале.")
        ca = input("Путь к файлу сертификата ТУСУРа > ").strip()
    ca_path = Path(ca).expanduser()
    if not ca_path.is_absolute():
        ca_path = (Path(__file__).resolve().parent / ca_path).resolve()
    # Check the operator-supplied server and CA without sending any credential.
    probe = Qwen(base, ca_path, "probe")
    conn = http.client.HTTPSConnection(probe.host, probe.port, context=probe.context, timeout=8)
    try:
        conn.request("GET", "/v1/models")
        if conn.getresponse().status not in (200, 401):
            raise SystemExit("Проверьте адрес сервера ТУСУРа. Задание не отправлено.")
    finally:
        conn.close()
    if not key:
        if not sys.stdin.isatty():
            raise SystemExit("Для ввода ключа нужен Терминал или QWEN_API_KEY в backend/.env.")
        key = read_key()
    return Qwen(base, ca_path, key)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["local", "tusur", "test"])
    parser.add_argument("--open-browser", action="store_true")
    parser.add_argument("--running-ollama", action="store_true", help="Подключиться к своей запущенной Ollama")
    parser.add_argument("--picker-demo", action="store_true", help="Отдельный тестовый кабинет для примерки")
    parser.add_argument("--picker", action="store_true", help="Отдельный профиль визуального редактора")
    parser.add_argument("--cable", action="store_true", help="Только через проводной адаптер ТУСУРа")
    parser.add_argument("--keychain", choices=["auto", "manage"], help="Ключ запуска 08 в связке macOS")
    parser.add_argument("--defense", action="store_true", help="Отдельный профиль учебного сайта без ZIP")
    parser.add_argument("--bind", default=HOST, help="IP-интерфейс прослушивания (по умолчанию 127.0.0.1)")
    parser.add_argument("--port", type=int, default=None, help="Переопределить порт сервера")
    parser.add_argument("--public-host", action="append", default=[], help="Разрешённый внешний Host")
    args = parser.parse_args()
    if args.defense and args.picker_demo:
        parser.error("--defense нельзя сочетать с --picker-demo")
    if args.keychain:
        if not (sys.platform == "darwin" and args.mode == "tusur" and args.cable and args.picker):
            parser.error("--keychain доступен только на Mac с tusur --picker --cable")
        if args.keychain == "manage":
            manage_key()
            return
    if args.cable and args.mode != "tusur":
        parser.error("--cable доступен только в режиме tusur")
    if args.picker_demo and args.mode != "test":
        parser.error("--picker-demo доступен только в режиме test")
    if args.running_ollama and args.mode != "local":
        parser.error("--running-ollama доступен только в режиме local")
    port = 8766 if args.mode == "test" else 8765
    os.umask(0o077)
    profile = "team-test" if args.mode == "test" else args.mode
    data = "Library/Application Support/OpenCityMVP" if sys.platform == "darwin" else ".open-city-mvp"
    storage = Path.home() / data / profile
    if args.picker_demo:
        port, storage = 8776, Path.home() / data / "picker-demo"
    elif args.picker:
        port = {"local": 8784, "tusur": 8785, "test": 8787}[args.mode]
        storage = Path.home() / data / ("unified-" + args.mode)
    if args.defense:
        port = {"local": 8794, "tusur": 8795, "test": 8797}[args.mode]
        storage = Path.home() / data / ("defense-" + args.mode)
    if args.port:
        port = args.port
    bind_host = args.bind.strip() or HOST
    raw_hosts = [*args.public_host, *(os.environ.get("OPEN_CITY_PUBLIC_HOSTS", "").split(","))]
    allowed_hosts = [item.strip() for chunk in raw_hosts for item in chunk.split(",") if item.strip()]
    if bind_host not in ("127.0.0.1", "0.0.0.0"):
        allowed_hosts.append(f"{bind_host}:{port}")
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
            sock.bind((bind_host, port))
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
                editor = wired_editor(remember=args.keychain == "auto") if args.cable else university()
            else:
                editor = TestEditor()
            if args.mode != "test":
                editor.attempt_limit = 3
            env_token = (os.environ.get("OPEN_CITY_ACCESS_TOKEN") or "").strip()
            access = env_token if len(env_token) >= 24 else secrets.token_urlsafe(32)
            app = create_app(editor, access, port, defense=args.defense, allowed_hosts=allowed_hosts or None)
            url = f"http://{HOST}:{port}/#{access}"
            print("Редактор —", editor.mode, flush=True)
            print("Личная ссылка на кабинет. Не пересылайте её и не показывайте на записи.", flush=True)
            print(url, flush=True)
            for pub in allowed_hosts:
                if not pub.startswith("*."):
                    scheme = "http" if ":" in pub else "https"
                    print(f"{scheme}://{pub}/#{access}", flush=True)
            print("Для остановки нажмите Control + C в этом окне.",flush=True)
            server = uvicorn.Server(uvicorn.Config(app, host=bind_host, port=port, proxy_headers=bool(allowed_hosts),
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
    except KeychainError as exc:
        sys.exit(str(exc))
    except (OSError, http.client.HTTPException, ValueError, EOFError, getpass.GetPassWarning) as exc:
        sys.exit(f"Проверьте режим, подключение и сертификат. {type(exc).__name__}")
