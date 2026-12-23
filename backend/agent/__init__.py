"""Локальный модуль для доверенного Python-бэкенда."""
from contextlib import contextmanager, closing
from datetime import datetime, timezone
from difflib import unified_diff
import json
from pathlib import Path
import secrets
import sqlite3

from .cards import Blocked, draft, expected_html, filled, validate

SITE = ("index.html", "lesson.html", "signup.html", "about.html", "styles.css", "catalog.js")


def encode(value):
    return json.dumps(value, ensure_ascii=False)


def now():
    return datetime.now(timezone.utc).isoformat()


class Agent:
    """Одна база на рабочий сайт. Идентификаторы задач выдаёт SQLite."""

    def __init__(self, database, editor):
        self.database = database
        self.editor = editor
        with self._transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS site (version INTEGER, files TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS tasks (id INTEGER PRIMARY KEY, data TEXT)")

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def initialize(self, source):
        """Импорт только из доверенной локальной папки. Путь задаёт разработчик."""
        root = Path(source)
        files = {}
        for name in SITE:
            path = root / name
            if root.is_symlink() or path.is_symlink() or not path.is_file():
                raise Blocked(f"Нужен обычный файл {name}.")
            files[name] = path.read_bytes().decode("utf-8")
        with self._transaction() as db:
            if db.execute("SELECT 1 FROM site").fetchone():
                raise Blocked("Рабочая копия уже существует.")
            db.execute("INSERT INTO site VALUES (1, ?)", (encode(files),))

    @staticmethod
    def _site(db):
        row = db.execute("SELECT version, files FROM site").fetchone()
        if not row:
            raise Blocked("Сначала создайте рабочую копию.")
        return row[0], json.loads(row[1])

    def working_files(self):
        with self._transaction() as db:
            return self._site(db)[1]

    @staticmethod
    def _task(db, task_id):
        row = db.execute("SELECT data FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not row:
            raise Blocked("Задача не найдена.")
        return json.loads(row[0])

    def task(self, task_id):
        with self._transaction() as db:
            task = self._task(db, task_id)
            for attempt in task["attempts"]:
                for key in ("token", "snapshot", "html"):
                    attempt.pop(key, None)
            return task

    @staticmethod
    def _save(db, task_id, task, event):
        task["events"].append(dict(at=now(), event=event, attempt=len(task["attempts"])))
        db.execute("UPDATE tasks SET data=? WHERE id=?", (encode(task), task_id))

    def create(self, message, source_id=""):
        card = draft(message, source_id)
        task = dict(card=card, attempts=[], events=[dict(at=now(), event="created")])
        with self._transaction() as db:
            return db.execute("INSERT INTO tasks(data) VALUES (?)", (encode(task),)).lastrowid

    def confirm(self, task_id, card):
        """Вызывать только после явного решения модератора по этой карточке."""
        with self._transaction() as db:
            task = self._task(db, task_id)
            original = task["card"]
            if original["status"] != "draft" or set(original) != set(card):
                raise Blocked("Проверьте версию и поля карточки.")
            for key in ("source_message_id", "source_message", "questions"):
                if card[key] != original[key]:
                    raise Blocked("Исходное сообщение и вопросы нельзя подменять.")
            validate(card)
            expected_html(self._site(db)[1]["index.html"], card)
            task["card"] = dict(card, human_confirmed=True, status="confirmed")
            self._save(db, task_id, task, "confirmed")

    def propose(self, task_id):
        with self._transaction() as db:
            task = self._task(db, task_id)
            card = task["card"]
            if card["status"] not in ("confirmed", "rejected") or card["human_confirmed"] is not True:
                raise Blocked("Для запуска нужна подтверждённая задача.")
            validate(card)
            version, files = self._site(db)
            html = files["index.html"]
            expected = expected_html(html, card)
            attempts = task["attempts"]
            comment = next((a["comment"] for a in reversed(attempts)
                            if a["decision"] == "rejected"), "")
            number = len(attempts) + 1
            attempts.append(dict(number=number, created_at=now(), mode=self.editor.mode,
                                 version=version, decision="pending", comment="", diff="",
                                 changed_files=[]))
            card["status"] = "in_progress"
            self._save(db, task_id, task, "started")

        # Вызов без блокировки БД. Никаких путей к диску и функций для модели.
        error = None
        interrupted = False
        try:
            answer = self.editor.propose(card, {"index.html": html}, comment)
            if answer != {"index.html": expected}:
                error = "Ответ выходит за рамки задания или не содержит точной правки."
        except KeyboardInterrupt:
            interrupted = True
            error = "Запрос прерван оператором."
        except Exception:
            # Ответы сервера и исключения транспорта могут содержать секреты.
            error = "Не удалось получить ответ редактора. Проверьте подключение и формат ответа."

        with self._transaction() as db:
            task = self._task(db, task_id)
            attempt = self._latest(task, number, "in_progress")
            if version != self._site(db)[0]:
                error = "Рабочая версия изменилась. Повторите попытку."
            if error:
                attempt.update(decision="blocked", reason=error)
                task["card"]["status"] = "confirmed"
                self._save(db, task_id, task, "blocked")
            else:
                proposed = answer["index.html"]
                diff = "".join(unified_diff(html.splitlines(True), proposed.splitlines(True),
                                            fromfile="a/index.html", tofile="b/index.html"))
                attempt.update(html=proposed, snapshot=html, changed_files=["index.html"], diff=diff)
                task["card"]["status"] = "review"
                self._save(db, task_id, task, "proposed")
        if interrupted:
            raise KeyboardInterrupt
        if error:
            raise Blocked(error)
        return number

    @staticmethod
    def _latest(task, number, status):
        if (task["card"]["status"] != status or not task["attempts"]
                or task["attempts"][-1]["number"] != number):
            raise Blocked("Неверная попытка или состояние задачи.")
        return task["attempts"][-1]

    def review(self, task_id, number):
        with self._transaction() as db:
            task = self._task(db, task_id)
            attempt = self._latest(task, number, "review")
            version, files = self._site(db)
            if version != attempt["version"]:
                raise Blocked("Версия устарела. Верните попытку на доработку.")
            files["index.html"] = attempt["html"]
            attempt["token"] = secrets.token_urlsafe()
            self._save(db, task_id, task, "review_opened")
            return dict(token=attempt["token"], diff=attempt["diff"], files=files)

    def reject(self, task_id, number, comment):
        if not filled(comment):
            raise Blocked("Укажите причину возврата.")
        with self._transaction() as db:
            task = self._task(db, task_id)
            attempt = self._latest(task, number, "review")
            attempt.update(decision="rejected", comment=comment)
            task["card"]["status"] = "rejected"
            self._save(db, task_id, task, "rejected")

    def apply(self, task_id, number, token):
        with self._transaction() as db:
            task = self._task(db, task_id)
            attempt = self._latest(task, number, "review")
            if not token or token != attempt.get("token"):
                raise Blocked("Сначала откройте нужную версию для просмотра.")
            version, files = self._site(db)
            if version != attempt["version"] or files["index.html"] != attempt["snapshot"]:
                raise Blocked("Версия устарела. Верните попытку на доработку.")
            if expected_html(files["index.html"], task["card"]) != attempt["html"]:
                raise Blocked("Черновик не прошёл повторную проверку.")
            files["index.html"] = attempt["html"]
            db.execute("UPDATE site SET version=version+1, files=?", (encode(files),))
            attempt.update(decision="accepted", accepted_version=version + 1)
            task["card"]["status"] = "accepted"
            self._save(db, task_id, task, "accepted")

    def rollback(self, task_id, number):
        with self._transaction() as db:
            task = self._task(db, task_id)
            attempt = self._latest(task, number, "accepted")
            version, files = self._site(db)
            if version != attempt["accepted_version"] or files["index.html"] != attempt["html"]:
                raise Blocked("После приёмки сайт изменился. Откат остановлен.")
            files["index.html"] = attempt["snapshot"]
            db.execute("UPDATE site SET version=version+1, files=?", (encode(files),))
            task["card"]["status"] = "rolled_back"
            self._save(db, task_id, task, "rolled_back")
