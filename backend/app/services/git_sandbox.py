"""Versioned staging for static site projects.

Integrated from teammate's branch `backend/git-sandbox-review` (`backend-staging/backend/git_sandbox.py`).
"""

import base64
import difflib
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
import uuid
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import quote

from app.services.git_utils import resolve_git_executable
from app.services.site_files import (
    MAX_FILE_BYTES, TEXT_TYPES, SandboxError, decode_file, extension, file_limit, path_parts,
    site_entry,
)
SEED = Path(__file__).resolve().parent.parent.parent / "site_seed"


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", value):
        raise SandboxError("Используйте идентификатор из строчных латинских букв, цифр, '-' и '_'.")
    if re.fullmatch(r"con|prn|aux|nul|com[0-9]|lpt[0-9]", value):
        raise SandboxError("Зарезервированный идентификатор.")
    return value


def safe_path(root, *parts):
    path = root
    for part in parts:
        if part in {"", ".", ".."} or any(char in part for char in "/\\:"):
            raise SandboxError("Недопустимый путь.")
        path = path / part
        if path.is_symlink() or path.is_junction():
            raise SandboxError("Ссылки и точки подключения в песочнице запрещены.")
    if not path.resolve().is_relative_to(root.resolve()):
        raise SandboxError("Путь находится вне песочницы.")
    return path


def git(repo, *args, check=True):
    # Commands come from the engine. Content from proposals is only written as data.
    git_bin = resolve_git_executable()
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
    result = subprocess.run(
        [
            git_bin, "-c", "core.hooksPath=" + os.devnull, "-c", "core.autocrlf=false",
            "-c", "commit.gpgsign=false", "-c", "user.name=Site Sandbox",
            "-c", "user.email=sandbox@example.invalid", "-C", str(repo), *args,
        ],
        env=env, capture_output=True, timeout=30,
    )
    if check and result.returncode:
        raise SandboxError(result.stderr.decode("utf-8", errors="replace").strip()
                           or "Операция Git завершилась ошибкой.", 500)
    return result


def tracked_files(repo):
    raw = git(repo, "ls-tree", "-r", "--name-only", "-z", "HEAD").stdout
    return [name for name in raw.decode("utf-8").split("\0") if name]


def site_contents(root, names=None, *, conflict_preview=False):
    if not root.is_dir():
        raise SandboxError("Копия сайта отсутствует.", 404)
    if names is None:
        if (root / ".git").exists():
            names = tracked_files(root)
        else:
            names = [
                p.relative_to(root).as_posix()
                for p in sorted(root.rglob("*"))
                if p.is_file() and ".git" not in p.relative_to(root).parts
            ]
    files = {}
    for name in names:
        path = safe_path(root, *path_parts(name))
        if conflict_preview and not path.exists():
            continue
        if not path.is_file() or path.stat().st_size > file_limit(name):
            raise SandboxError(f"Файл отсутствует или слишком велик: {name}.")
        files[name] = decode_file(name, path.read_bytes(), conflict_preview=conflict_preview)
    return files


def write_snapshot(root, files):
    for name, contents in files.items():
        path = safe_path(root, *path_parts(name))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents.encode("utf-8") if isinstance(contents, str) else contents)


def snapshot_hash(files):
    values = {
        name: contents if isinstance(contents, str) else {"base64": base64.b64encode(contents).decode("ascii")}
        for name, contents in files.items()
    }
    payload = json.dumps(values, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def compare(before, after):
    changes = []
    for name in sorted(before.keys() | after.keys()):
        if extension(name) not in TEXT_TYPES:
            continue
        old, new = before.get(name, ""), after.get(name, "")
        if old == new:
            continue
        old_lines, new_lines = old.splitlines(keepends=True), new.splitlines(keepends=True)
        diff_lines = difflib.unified_diff(
            old_lines, new_lines, fromfile=f"a/{name}", tofile=f"b/{name}",
        )
        unified = "".join(
            line if line.endswith("\n") else f"{line}\n\\ No newline at end of file\n"
            for line in diff_lines
        )
        blocks = difflib.SequenceMatcher(None, old_lines, new_lines).get_opcodes()
        changes.append({
            "path": name,
            "before": old,
            "after": new,
            "unified_diff": unified,
            "lines_added": sum(j2 - j1 for tag, _, _, j1, j2 in blocks if tag != "equal"),
            "lines_removed": sum(i2 - i1 for tag, i1, i2, _, _ in blocks if tag != "equal"),
        })
    return changes


class GitSandbox:
    def __init__(self, data_root, preview_base="/preview/staging"):
        self.root = Path(data_root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.projects = safe_path(self.root, "projects")
        self.staging = safe_path(self.root, "staging")
        self.projects.mkdir(exist_ok=True)
        self.staging.mkdir(exist_ok=True)
        self.preview_base = preview_base.rstrip("/")

    @contextmanager
    def _locked(self):
        # A local SQLite write lock also serializes two service processes.
        with closing(sqlite3.connect(safe_path(self.root, "lock.sqlite"), timeout=30)) as lock:
            lock.execute("BEGIN IMMEDIATE")
            yield

    def _project(self, project_id):
        return safe_path(self.root, "projects", identifier(project_id), "site")

    def _stage(self, stage_id):
        return safe_path(self.root, "staging", identifier(stage_id))

    @staticmethod
    def _head(repo):
        if not safe_path(repo, ".git").is_dir():
            raise SandboxError("Проект не найден.", 404)
        status = git(repo, "status", "--porcelain", "--untracked-files=all").stdout
        if status:
            raise SandboxError("Рабочая копия содержит несохранённые изменения.", 409)
        return git(repo, "rev-parse", "HEAD").stdout.decode("ascii").strip()

    def init_project(self, project_id, files=None):
        with self._locked():
            repo = self._project(project_id)
            if repo.exists():
                if files is not None:
                    raise SandboxError("Проект уже существует на диске.", 409)
                return {"project_id": project_id, "commit_hash": self._head(repo)}
            with tempfile.TemporaryDirectory(dir=self.projects) as folder:
                work = Path(folder) / "site"
                work.mkdir()
                if files is None:
                    files = site_contents(SEED, sorted(path.name for path in SEED.iterdir()))
                write_snapshot(work, files)
                git(work, "init", "--initial-branch=main")
                git(work, "add", "--", ".")
                git(work, "commit", "-m", "Initial site")
                head = self._head(work)
                repo.parent.mkdir(exist_ok=True)
                work.rename(repo)
            return {"project_id": project_id, "commit_hash": head}

    def discard_import(self, project_id, commit_hash):
        with self._locked():
            repo = self._project(project_id)
            if self._head(repo) == commit_hash:
                shutil.rmtree(repo)

    def reset_project(self, project_id):
        with self._locked():
            repo = self._project(project_id)
            base = self._head(repo)
            initial = git(repo, "log", "--first-parent", "--reverse", "--format=%H").stdout.splitlines()[0]
            initial = initial.decode("ascii")
            with tempfile.TemporaryDirectory(dir=self.staging) as folder:
                clone = self._clone(repo, folder)
                git(clone, "restore", "--source", initial, "--staged", "--worktree", "--", ".")
                if not git(clone, "diff", "--cached", "--name-only").stdout:
                    return {"project_id": project_id, "commit_hash": base}
                head = self._commit(clone, repo, folder, base, ["-m", "Reset site to initial snapshot"])
            return {"project_id": project_id, "commit_hash": head}

    def _publish_stage(self, metadata, before, after):
        stage_id = metadata["stage_id"]
        with tempfile.TemporaryDirectory(dir=self.staging) as folder:
            stage = Path(folder) / "stage"
            (stage / "site").mkdir(parents=True)
            write_snapshot(stage / "site", after)
            metadata["snapshot_hash"] = snapshot_hash(after)
            metadata["files"] = sorted(after)
            (stage / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
            stage.rename(self._stage(stage_id))
        page = metadata.get("page")
        if page not in after:
            page = site_entry(after)
        return {
            **{key: value for key, value in metadata.items() if key not in {"snapshot_hash", "files"}},
            "preview_url": f"{self.preview_base}/{stage_id}/{quote(page)}" if page else None,
            "changes": compare(before, after),
        }

    def edit_snapshot(self, project_id):
        with self._locked():
            repo = self._project(project_id)
            base = self._head(repo)
            names = tracked_files(repo)
            editable = [name for name in names if extension(name) in TEXT_TYPES]
            return base, names, site_contents(repo, editable)

    def create_staging(self, project_id, task_id, title, page, task_files, changed_files, *, expected_base=None):
        identifier(task_id)
        if (not isinstance(title, str) or not title.strip() or len(title) > 160
                or any(ord(char) < 32 or ord(char) == 127 for char in title)):
            raise SandboxError("Название задачи должно быть одной строкой до 160 символов.")
        if not isinstance(changed_files, dict) or not changed_files:
            raise SandboxError("changed_files должен содержать файлы и их полный новый текст.")

        with self._locked():
            repo = self._project(project_id)
            base = self._head(repo)
            if expected_base is not None and base != expected_base:
                raise SandboxError("Рабочая версия изменилась во время подготовки правки. Повторите попытку.", 409)
            names = tracked_files(repo)
            if page not in names or extension(page) not in {".html", ".htm"}:
                raise SandboxError("Укажите HTML-страницу проекта.")
            if not isinstance(task_files, list) or any(name not in names for name in task_files):
                raise SandboxError("files должен содержать имена файлов проекта.")
            before = site_contents(repo, names)
            after = before.copy()
            for name, contents in changed_files.items():
                if not isinstance(name, str) or name not in before:
                    raise SandboxError(f"Недопустимое имя файла: {name!r}.")
                if extension(name) not in TEXT_TYPES:
                    raise SandboxError(f"Ресурс доступен только для чтения: {name}.")
                if not isinstance(contents, str) or not contents.strip() or "\0" in contents:
                    raise SandboxError(f"Удаление и пустое или двоичное содержимое запрещены: {name}.")
                try:
                    size = len(contents.encode("utf-8"))
                except UnicodeEncodeError as error:
                    raise SandboxError(f"Файл должен быть в UTF-8: {name}.") from error
                if size > MAX_FILE_BYTES:
                    raise SandboxError(f"Файл слишком велик: {name}.")
                after[name] = contents
            modified = [name for name in before if before[name] != after[name]]
            if not modified:
                raise SandboxError("Предложение не содержит изменений.")
            out_of_scope = [name for name in modified if name not in (task_files or [page])]
            return self._publish_stage({
                "stage_id": f"attempt_{uuid.uuid4().hex}",
                "kind": "attempt", "project_id": project_id, "task_id": task_id,
                "title": title.strip(), "page": page, "base_commit": base,
                "out_of_scope_files": out_of_scope,
                "warnings": [f"Файл вне списка задачи: {name}." for name in out_of_scope],
            }, before, after)

    def add_asset(self, project_id, name, data):
        # Work on an isolated copy. Never replace a file referenced by the live page.
        with self._locked(), tempfile.TemporaryDirectory(dir=self.staging) as folder:
            repo = self._project(project_id)
            base = self._head(repo)
            clone = self._clone(repo, folder)
            target = safe_path(clone, *path_parts(name))
            if target.exists():
                raise SandboxError("Файл с таким именем уже существует.", 409)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as output:
                output.write(data)
            git(clone, "add", "--", name)
            return self._commit(clone, repo, folder, base, ["-m", "Upload asset " + name])

    def delete_asset(self, project_id, name):
        parts = path_parts(name)
        rel = "/".join(parts)
        if extension(rel) not in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}:
            raise SandboxError("Удалять можно только файлы изображений.", 422)
        with self._locked(), tempfile.TemporaryDirectory(dir=self.staging) as folder:
            repo = self._project(project_id)
            base = self._head(repo)
            if rel not in tracked_files(repo):
                raise SandboxError("Изображение не найдено в проекте.", 404)
            clone = self._clone(repo, folder)
            target = safe_path(clone, *parts)
            if not target.is_file():
                raise SandboxError("Изображение не найдено в проекте.", 404)
            git(clone, "rm", "--", rel)
            return self._commit(clone, repo, folder, base, ["-m", "Delete asset " + rel])

    def _clone(self, repo, folder):
        clone = Path(folder) / "repo"
        shutil.copytree(repo, clone, symlinks=True)
        return clone

    def _commit(self, clone, repo, folder, base, message):
        git(clone, "commit", *message)
        commit = self._head(clone)
        bundle = str(Path(folder) / "commit.bundle")
        git(clone, "bundle", "create", bundle, "HEAD", f"^{base}")
        git(repo, "bundle", "unbundle", bundle)
        git(repo, "merge", "--ff-only", commit)
        return commit

    @staticmethod
    def _history(repo):
        # Read both the original rollback format and new commits in chronological order.
        raw = git(repo, "log", "--reverse", "-z", "--format=%H%x00%aI%x00%B").stdout
        fields = raw.decode("utf-8").split("\0")
        for commit, created_at, message in zip(fields[::3], fields[1::3], fields[2::3]):
            subject = message.split("\n", 1)[0]
            accepted = re.match(r"Task #([a-z0-9_-]+): ", subject)
            reversal = re.fullmatch(r"(Revert|Restore) Task #([a-z0-9_-]+)", subject)
            if accepted:
                task_id = accepted[1]
                event, label, target = "accepted", "Принято", None
            elif reversal:
                link = re.search(r"^Reverts-Commit: ([0-9a-f]{40})$", message, re.MULTILINE)
                if not link:
                    continue
                task_id, target = reversal[2], link[1]
                if reversal[1] == "Revert":
                    event, label = "rolled_back", "Откачено"
                else:
                    event, label = "rollback_undone", "Откат отменён"
            else:
                continue
            yield {
                "task_id": task_id, "event": event, "label": label,
                "commit_hash": commit, "reverted_commit": target, "created_at": created_at,
            }

    def journal(self, project_id):
        with self._locked():
            repo = self._project(project_id)
            self._head(repo)
            return list(self._history(repo))

    def preview_rollback(self, project_id, task_id, commit_hash, page="index.html", *, undo=False):
        identifier(task_id)
        if not isinstance(commit_hash, str) or not re.fullmatch(r"[a-f0-9]{40}", commit_hash):
            raise SandboxError("Передайте полный хеш коммита задачи.")
        with self._locked():
            repo = self._project(project_id)
            base = self._head(repo)
            history = list(self._history(repo))
            target = next((e for e in history if e["commit_hash"] == commit_hash), None)
            if not target:
                raise SandboxError("Коммит задачи отсутствует в истории проекта.", 404)
            if target["task_id"] != task_id:
                raise SandboxError("Коммит не принадлежит указанной задаче.", 409)
            if undo != (target["event"] == "rolled_back"):
                raise SandboxError("Тип коммита не соответствует выбранной операции.", 409)
            if any(e["reverted_commit"] == commit_hash for e in history):
                raise SandboxError("Откат уже отменён." if undo else "Этот коммит уже откачен.", 409)
            kind = "undo_rollback" if undo else "rollback"
            names = tracked_files(repo)
            if page not in names or extension(page) not in {".html", ".htm"}:
                raise SandboxError("Укажите HTML-страницу проекта.")
            before = site_contents(repo, names)
            with tempfile.TemporaryDirectory(dir=self.staging) as folder:
                clone = self._clone(repo, folder)
                result = git(clone, "revert", "--no-commit", commit_hash, check=False)
                unmerged = git(clone, "diff", "--name-only", "--diff-filter=U", "-z").stdout
                conflicts = [name for name in unmerged.decode("utf-8").split("\0") if name]
                details = result.stderr.decode("utf-8", errors="replace").strip()
                if result.returncode and not conflicts:
                    raise SandboxError(details or "Git не смог подготовить откат.", 409)
                after = site_contents(clone, names, conflict_preview=bool(conflicts))
            if before == after and not conflicts:
                raise SandboxError("Откат не меняет рабочую версию сайта.", 409)
            return self._publish_stage({
                "stage_id": f"{kind}_{uuid.uuid4().hex}",
                "kind": kind, "project_id": project_id, "task_id": task_id,
                "page": page, "base_commit": base, "target_commit": commit_hash,
                "has_conflicts": bool(conflicts), "conflict_files": conflicts,
                "conflict_details": details if conflicts else "",
            }, before, after)

    def _apply(self, project_id, stage_id, kind, *, expected_task=None, expected_target=None):
        with self._locked():
            repo = self._project(project_id)
            stage = self._stage(stage_id)
            metadata_path = safe_path(stage, "metadata.json")
            if not metadata_path.is_file():
                raise SandboxError("Staging не найден.", 404)
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            if metadata["kind"] != kind or metadata["project_id"] != project_id:
                raise SandboxError("Staging не относится к этой операции или проекту.", 404)
            if expected_task is not None and metadata["task_id"] != expected_task:
                raise SandboxError("Предпросмотр относится к другой задаче.", 409)
            if expected_target is not None and metadata.get("target_commit") != expected_target:
                raise SandboxError("Предпросмотр относится к другому коммиту.", 409)
            if metadata.get("has_conflicts"):
                raise SandboxError("Откат с конфликтами нельзя подтвердить.", 409)
            base = self._head(repo)
            if metadata["base_commit"] != base:
                # Git can succeed just before the task database transaction fails.
                # Only the task API can retry the exact stage to finish its audit record.
                if expected_task is not None:
                    prior = git(
                        repo, "log", "-1", "--format=%H", f"--grep=^Sandbox-Stage: {stage_id}$",
                    ).stdout.decode("ascii").strip()
                    if prior:
                        return {"project_id": project_id, "task_id": expected_task, "commit_hash": prior}
                raise SandboxError("Рабочая версия изменилась. Подготовьте новый предпросмотр.", 409)
            names = tracked_files(repo)
            before = site_contents(repo, names)
            after = site_contents(safe_path(stage, "site"), names)
            if metadata["snapshot_hash"] != snapshot_hash(after):
                raise SandboxError("Файлы staging были изменены после подготовки.", 409)
            if after == before:
                raise SandboxError("Изменений для применения нет.", 409)

            task_id = metadata["task_id"]
            if kind == "attempt":
                message = ["-m", f"Task #{task_id}: {metadata['title']}"]
            else:
                verb = "Restore" if kind == "undo_rollback" else "Revert"
                message = ["-m", f"{verb} Task #{task_id}",
                           "-m", f"Reverts-Commit: {metadata['target_commit']}"]
            # Commit in a private local clone so a failed commit leaves the live site untouched.
            with tempfile.TemporaryDirectory(dir=self.staging) as folder:
                clone = self._clone(repo, folder)
                for name, contents in after.items():
                    if contents != before[name]:
                        write_snapshot(clone, {name: contents})
                git(clone, "add", "--update", "--", ".")
                commit = self._commit(clone, repo, folder, base, [*message, "-m", f"Sandbox-Stage: {stage_id}"])
            return {"project_id": project_id, "task_id": task_id, "commit_hash": commit}

    def apply_staging(self, project_id, stage_id, *, task_id=None):
        return self._apply(project_id, stage_id, "attempt", expected_task=task_id)

    def confirm_rollback(self, project_id, stage_id, *, undo=False, task_id=None, target=None):
        kind = "undo_rollback" if undo else "rollback"
        return self._apply(project_id, stage_id, kind, expected_task=task_id, expected_target=target)

    def read_site_file(self, kind, owner_id, name):
        with self._locked():
            if kind == "live":
                root = self._project(owner_id)
                if not root.is_dir() or name not in tracked_files(root):
                    raise SandboxError("Файл не найден.", 404)
            else:
                stage = self._stage(owner_id)
                metadata = safe_path(stage, "metadata.json")
                if not metadata.is_file():
                    raise SandboxError("Staging не найден.", 404)
                names = json.loads(metadata.read_text(encoding="utf-8")).get("files")
                if names is not None and name not in names:
                    raise SandboxError("Файл не найден.", 404)
                root = safe_path(stage, "site")
            path = safe_path(root, *path_parts(name))
            file_limit(name)
            if not path.is_file():
                raise SandboxError("Файл не найден.", 404)
            return path.read_bytes()
