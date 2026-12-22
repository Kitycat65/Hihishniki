"""Local JSON API and isolated site previews for the Git sandbox."""

import argparse
import json
import logging
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .git_sandbox import GitSandbox, SandboxError


CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
}
CSP = (
    "sandbox allow-scripts; default-src 'none'; script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'none'; "
    "form-action 'none'; base-uri 'none'"
)
BODY_LIMIT = 12 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    def _valid_host(self):
        port = self.server.server_port
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        return host in allowed and (origin is None or origin == f"http://{host}")

    def _send(self, status, contents, content_type, *, preview=False):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(contents)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if preview:
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(contents)

    def _json(self, status, data):
        self._send(status, json.dumps(data, ensure_ascii=True).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _body(self):
        if self.headers.get_content_type() != "application/json":
            raise SandboxError("Отправьте Content-Type: application/json.", 415)
        raw_size = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"[0-9]{1,9}", raw_size):
            raise SandboxError("Некорректный Content-Length.")
        size = int(raw_size)
        if not 0 < size <= BODY_LIMIT:
            raise SandboxError("Недопустимый размер запроса.", 413)
        try:
            body = json.loads(self.rfile.read(size).decode("utf-8"))
        except (ValueError, RecursionError) as error:
            raise SandboxError("Некорректный JSON.") from error
        if not isinstance(body, dict):
            raise SandboxError("Тело запроса должно быть JSON-объектом.")
        return body

    def do_GET(self):
        try:
            if not self._valid_host():
                raise SandboxError("Недопустимый Host или Origin.", 403)
            path = unquote(urlsplit(self.path).path)
            match = re.fullmatch(r"/(site|preview)/([^/]+)/([^/]+)", path)
            if not match:
                raise SandboxError("Маршрут не найден.", 404)
            route, owner_id, name = match.groups()
            contents = self.server.engine.read_site_file(
                "live" if route == "site" else "preview", owner_id, name,
            )
            self._send(200, contents, CONTENT_TYPES[Path(name).suffix], preview=True)
        except SandboxError as error:
            self._json(error.status, {"error": str(error)})

    def do_POST(self):
        try:
            if not self._valid_host():
                raise SandboxError("Недопустимый Host или Origin.", 403)
            status, data = self._dispatch(urlsplit(self.path).path)
            self._json(status, data)
        except SandboxError as error:
            self._json(error.status, {"error": str(error)})
        except Exception:
            logging.exception("Ошибка обработки POST")
            self._json(500, {"error": "Внутренняя ошибка сервиса. Подробности в журнале."})

    def _dispatch(self, path):
        engine = self.server.engine
        if path == "/api/projects":
            project = engine.init_project(self._body().get("project_id"))
            return 201, {**project, "site_url": f"/site/{project['project_id']}/index.html"}
        match = re.fullmatch(
            r"/api/projects/([^/]+)/(attempts|apply|rollback/preview|rollback/confirm)", path,
        )
        if not match:
            raise SandboxError("Маршрут не найден.", 404)
        project_id, action = match.groups()
        body = self._body()
        if action == "attempts":
            return 201, engine.create_staging(
                project_id, body.get("task_id"), body.get("title"),
                body.get("page"), body.get("files", []), body.get("changed_files"),
            )
        if action == "apply":
            return 200, engine.apply_staging(project_id, body.get("stage_id"))
        if action == "rollback/preview":
            return 201, engine.preview_rollback(
                project_id, body.get("task_id"), body.get("commit_hash"),
                body.get("page", "index.html"),
            )
        return 200, engine.confirm_rollback(project_id, body.get("stage_id"))


def create_server(data_dir, port):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.engine = GitSandbox(data_dir)
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path(".sandbox"))
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    with create_server(args.data_dir, args.port) as server:
        print(f"Git sandbox API: http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
