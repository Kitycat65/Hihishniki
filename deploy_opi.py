"""One-command deploy script for Open City on Orange Pi 3 LTS (Armbian / Linux).

Usage:
  python deploy_opi.py                         # Build dist/, pull origin/main on Orange Pi, restart services
  python deploy_opi.py --host root@192.168.0.43
  python deploy_opi.py --push                  # Push local main to origin first, then deploy
  python deploy_opi.py --local-backend         # Also upload local uncommitted backend/ files
  python deploy_opi.py --sync-env              # Merge local backend/.env into Orange Pi (keeps remote token)
  python deploy_opi.py --restart-tunnel        # Also restart Cloudflare tunnel (changes public URL)
  python deploy_opi.py --setup-key             # Install SSH key on Orange Pi (no more password prompts)

Optional local config (git-ignored): create .deploy.env in repo root with:
  OPI_HOST=root@192.168.0.43
  OPI_DIR=/opt/hihishniki
"""
from __future__ import annotations

import argparse
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent
DIST_DIR = ROOT / "dist"
BACKEND_DIR = ROOT / "backend"
DEPLOY_ENV = ROOT / ".deploy.env"
IS_WIN = os.name == "nt"


def step(msg: str) -> None:
    print(f"[Deploy OPI] {msg}", flush=True)


def load_deploy_env() -> dict[str, str]:
    data: dict[str, str] = {}
    if not DEPLOY_ENV.is_file():
        return data
    for raw in DEPLOY_ENV.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        data[k.strip()] = v.strip().strip('"').strip("'")
    return data


def run(cmd: list[str], *, cwd: Path = ROOT, check: bool = True, input_bytes: bytes | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, cwd=str(cwd), input=input_bytes)
    if check and proc.returncode != 0:
        raise SystemExit(f"Ошибка команды (код {proc.returncode}): {' '.join(cmd)}")
    return proc


def npm_exe() -> str:
    for name in ("npm.cmd", "npm") if IS_WIN else ("npm",):
        found = shutil.which(name)
        if found:
            return found
    raise SystemExit("Не найден npm. Установите Node.js 20+ или передайте --skip-build.")


def ssh_base_opts() -> list[str]:
    return [
        "-o", "StrictHostKeyChecking=accept-new",
        "-o", "ConnectTimeout=10",
    ]


def setup_ssh_key(host: str) -> None:
    ssh_dir = Path.home() / ".ssh"
    ssh_dir.mkdir(parents=True, exist_ok=True)
    pub_key = None
    for name in ("id_ed25519.pub", "id_rsa.pub"):
        candidate = ssh_dir / name
        if candidate.is_file():
            pub_key = candidate
            break
    if pub_key is None:
        key_path = ssh_dir / "id_ed25519"
        step(f"Генерирую SSH-ключ {key_path}...")
        run(["ssh-keygen", "-t", "ed25519", "-N", "", "-f", str(key_path)])
        pub_key = ssh_dir / "id_ed25519.pub"
    pub_content = pub_key.read_text(encoding="utf-8").strip()
    step(f"Добавляю публичный ключ на {host} (введите пароль последний раз)...")
    remote_cmd = (
        "mkdir -p ~/.ssh && chmod 700 ~/.ssh && "
        "grep -qxF \"$(cat)\" ~/.ssh/authorized_keys 2>/dev/null || "
        "(cat >> ~/.ssh/authorized_keys) && chmod 600 ~/.ssh/authorized_keys"
    )
    # Simpler single-pass approach using stdin safely
    script = (
        "set -e; mkdir -p ~/.ssh; chmod 700 ~/.ssh; "
        "KEY=$(cat); "
        "touch ~/.ssh/authorized_keys; chmod 600 ~/.ssh/authorized_keys; "
        "grep -qxF \"$KEY\" ~/.ssh/authorized_keys || printf '%s\\n' \"$KEY\" >> ~/.ssh/authorized_keys; "
        "echo 'SSH_KEY_INSTALLED'"
    )
    run(["ssh", *ssh_base_opts(), host, script], input_bytes=(pub_content + "\n").encode("utf-8"))
    step("Готово! Теперь deploy_opi.py и ssh будут работать без пароля.")


def check_git_state(branch: str, do_push: bool) -> None:
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    dirty = [line for line in status.stdout.splitlines() if line.strip()]
    if dirty:
        step(f"Внимание: есть незакоммиченные локальные файлы ({len(dirty)} шт.).")
        step("На Orange Pi приедет код из GitHub (или используйте --local-backend для локальных правок backend/).")

    if do_push:
        step(f"Отправляю локальную ветку {branch} на GitHub (git push origin {branch})...")
        run(["git", "push", "origin", branch])
    else:
        ahead = subprocess.run(
            ["git", "rev-list", "--count", f"origin/{branch}..HEAD"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        count = ahead.stdout.strip()
        if ahead.returncode == 0 and count.isdigit() and int(count) > 0:
            step(f"Подсказка: локально есть {count} неотправленных коммита(ов). Добавьте --push чтобы сначала запушить их.")


def build_frontend() -> None:
    npm = npm_exe()
    if not (ROOT / "node_modules").is_dir():
        step("Устанавливаю зависимости фронтенда (npm ci)...")
        run([npm, "ci"])
    step("Собираю фронтенд (npm run build)...")
    run([npm, "run", "build"])
    if not (DIST_DIR / "index.html").is_file():
        raise SystemExit("Сборка не создала dist/index.html.")


def pack_bundle(*, include_backend: bool, include_env: bool) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for path in sorted(DIST_DIR.rglob("*")):
            if path.is_file():
                rel = path.relative_to(ROOT).as_posix()
                tar.add(path, arcname=rel)
        if include_backend:
            skip_dirs = {".venv", "__pycache__", "storage", ".pytest_cache"}
            for path in sorted(BACKEND_DIR.rglob("*")):
                if any(part in skip_dirs for part in path.parts):
                    continue
                if path.name == ".env" or path.suffix in (".pyc", ".db", ".sqlite", ".sqlite3"):
                    continue
                if path.is_file():
                    rel = path.relative_to(ROOT).as_posix()
                    tar.add(path, arcname=rel)
        if include_env:
            env_file = BACKEND_DIR / ".env"
            if not env_file.is_file():
                raise SystemExit("Не найден локальный файл backend/.env для --sync-env.")
            tar.add(env_file, arcname="_sync_backend.env")
    return buf.getvalue()


def main() -> None:
    cfg = load_deploy_env()
    parser = argparse.ArgumentParser(description="Быстрый деплой «Открытого города» на Orange Pi.")
    parser.add_argument("--host", default=os.getenv("OPI_HOST") or cfg.get("OPI_HOST") or "",
                        help="SSH-адрес платы, например root@192.168.0.43 (можно сохранить в .deploy.env).")
    parser.add_argument("--remote-dir", default=os.getenv("OPI_DIR") or cfg.get("OPI_DIR") or "/opt/hihishniki",
                        help="Каталог проекта на Orange Pi (по умолчанию /opt/hihishniki).")
    parser.add_argument("--branch", default="main", help="Ветка GitHub для обновления (по умолчанию main).")
    parser.add_argument("--push", action="store_true", help="Сначала выполнить git push origin <branch>.")
    parser.add_argument("--skip-build", action="store_true", help="Не пересобирать dist/ (взять текущий).")
    parser.add_argument("--local-backend", action="store_true", help="Загрузить локальные файлы backend/ поверх git.")
    parser.add_argument("--sync-env", action="store_true", help="Обновить backend/.env на плате (сохранив токен доступа).")
    parser.add_argument("--restart-tunnel", action="store_true", help="Перезапустить Cloudflare-туннель (сменит HTTPS-адрес).")
    parser.add_argument("--setup-key", action="store_true", help="Настроить вход по SSH-ключу без пароля и выйти.")
    args = parser.parse_args()

    host = args.host.strip()
    if not host:
        if sys.stdin.isatty():
            host = input("SSH-адрес Orange Pi [root@192.168.0.43]: ").strip() or "root@192.168.0.43"
        else:
            host = "root@192.168.0.43"

    if args.setup_key:
        setup_ssh_key(host)
        return

    check_git_state(args.branch, args.push)

    if not args.skip_build:
        build_frontend()
    elif not (DIST_DIR / "index.html").is_file():
        raise SystemExit("Нет dist/index.html. Запустите без --skip-build.")

    step("Упаковываю dist/" + (" + backend/" if args.local_backend else "") + (" + .env" if args.sync_env else "") + "...")
    bundle = pack_bundle(include_backend=args.local_backend, include_env=args.sync_env)
    step(f"Размер пакета: {len(bundle) / 1024:.1f} КБ.")

    remote_dir = args.remote_dir.rstrip("/")
    restart_tunnel_flag = "1" if args.restart_tunnel else "0"
    local_backend_flag = "1" if args.local_backend else "0"
    sync_env_flag = "1" if args.sync_env else "0"

    remote_script = f"""set -euo pipefail
APP_DIR="{remote_dir}"
BRANCH="{args.branch}"
STAGE="/tmp/open-city-deploy-$$"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "$STAGE"
tar -xzf - -C "$STAGE"

if [ ! -d "$APP_DIR/.git" ]; then
  echo "[OPI] Клонирую репозиторий в $APP_DIR..."
  git clone --depth 10 https://github.com/Kitycat65/Hihishniki.git "$APP_DIR"
fi

echo "[OPI] Обновляю код с GitHub (origin/$BRANCH)..."
git -C "$APP_DIR" fetch origin "$BRANCH" --depth 10
git -C "$APP_DIR" reset --hard "origin/$BRANCH"
git -C "$APP_DIR" log -n 2 --oneline

if [ "{local_backend_flag}" = "1" ] && [ -d "$STAGE/backend" ]; then
  echo "[OPI] Накладываю локальные файлы backend/..."
  cp -r "$STAGE/backend/." "$APP_DIR/backend/"
fi

if [ "{sync_env_flag}" = "1" ] && [ -f "$STAGE/_sync_backend.env" ]; then
  echo "[OPI] Обновляю backend/.env (сохраняю OPEN_CITY_ACCESS_TOKEN)..."
  OLD_TOKEN=""
  if [ -f "$APP_DIR/backend/.env" ]; then
    OLD_TOKEN=$(grep -E '^OPEN_CITY_ACCESS_TOKEN=' "$APP_DIR/backend/.env" | head -n1 || true)
  fi
  cp "$STAGE/_sync_backend.env" "$APP_DIR/backend/.env"
  if [ -n "$OLD_TOKEN" ] && ! grep -q '^OPEN_CITY_ACCESS_TOKEN=' "$APP_DIR/backend/.env"; then
    printf '\\n%s\\n' "$OLD_TOKEN" >> "$APP_DIR/backend/.env"
  fi
  chmod 600 "$APP_DIR/backend/.env"
fi

echo "[OPI] Атомарно обновляю dist/..."
rm -rf "$APP_DIR/dist.new" "$APP_DIR/dist.old"
mv "$STAGE/dist" "$APP_DIR/dist.new"
if [ -d "$APP_DIR/dist" ]; then
  mv "$APP_DIR/dist" "$APP_DIR/dist.old"
fi
mv "$APP_DIR/dist.new" "$APP_DIR/dist"
rm -rf "$APP_DIR/dist.old"

REQ_FILE="$APP_DIR/backend/requirements.txt"
REQ_HASH_FILE="$APP_DIR/backend/.venv/.requirements.sha256"
CUR_HASH=$(sha256sum "$REQ_FILE" | awk '{{print $1}}')
OLD_HASH=$(cat "$REQ_HASH_FILE" 2>/dev/null || true)
if [ ! -x "$APP_DIR/backend/.venv/bin/python" ] || [ "$CUR_HASH" != "$OLD_HASH" ]; then
  echo "[OPI] Обновляю Python-окружение..."
  if [ ! -x "$APP_DIR/backend/.venv/bin/python" ]; then
    python3 -m venv "$APP_DIR/backend/.venv"
  fi
  PIP_PROXY=""
  if ss -tln 2>/dev/null | grep -q '127.0.0.1:10809'; then
    PIP_PROXY="--proxy http://127.0.0.1:10809"
  fi
  "$APP_DIR/backend/.venv/bin/pip" install $PIP_PROXY -q -r "$REQ_FILE"
  printf '%s\\n' "$CUR_HASH" > "$REQ_HASH_FILE"
fi

echo "[OPI] Перезапускаю сервисы..."
systemctl restart open-city-gemini open-city-test
if [ "{restart_tunnel_flag}" = "1" ] || ! systemctl is-active --quiet open-city-tunnel; then
  systemctl restart open-city-tunnel
fi

H8786="000"
H8787="000"
for _ in $(seq 1 20); do
  H8786=$(curl -sS -o /dev/null -w '%{{http_code}}' http://127.0.0.1:8786/ 2>/dev/null || echo 000)
  H8787=$(curl -sS -o /dev/null -w '%{{http_code}}' http://127.0.0.1:8787/ 2>/dev/null || echo 000)
  if [ "$H8786" = "200" ] && [ "$H8787" = "200" ]; then
    break
  fi
  sleep 1
done
echo "[OPI] Healthcheck: 8786=$H8786, 8787=$H8787"
if [ "$H8786" != "200" ] || [ "$H8787" != "200" ]; then
  echo "[OPI] ВНИМАНИЕ: один из сервисов не ответил 200. Последние логи:"
  journalctl -u open-city-gemini -u open-city-test -n 20 --no-pager || true
  exit 1
fi
echo ""
if [ -x /usr/local/bin/opencity-url ]; then
  /usr/local/bin/opencity-url
fi
"""

    step(f"Выгружаю на {host} ({remote_dir}) одним SSH-соединением...")
    # Write remote script to a single command passed via ssh argv so stdin carries the tar.gz bundle!
    with tempfile.NamedTemporaryFile(prefix="opi_bundle_", suffix=".tar.gz", delete=False) as tmp:
        tmp.write(bundle)
        tmp_path = Path(tmp.name)

    try:
        # Pass tar.gz on stdin; execute remote script via base64-decoded bash so Windows ssh quoting never breaks.
        import base64
        encoded = base64.b64encode(remote_script.encode("utf-8")).decode("ascii")
        remote_entry = f"bash -c \"$(echo '{encoded}' | base64 -d)\""
        with tmp_path.open("rb") as fh:
            proc = subprocess.run(
                ["ssh", *ssh_base_opts(), host, remote_entry],
                stdin=fh,
            )
        if proc.returncode != 0:
            raise SystemExit(f"Деплой завершился с ошибкой (код {proc.returncode}).")
    finally:
        tmp_path.unlink(missing_ok=True)

    step("Деплой успешно завершён!")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nДеплой отменён.")
        raise SystemExit(130)
