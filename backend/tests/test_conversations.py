"""Полный набор тестов для модуля хранения диалогов app.services.conversations."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker


def _detach_app():
    names = [n for n in list(sys.modules) if n == "app" or n.startswith("app.")]
    return {n: sys.modules.pop(n) for n in names}


class ConversationStoreTests(unittest.TestCase):
    def setUp(self):
        self._prev_modules = _detach_app()
        self.tmp = tempfile.TemporaryDirectory()
        self.db_file = Path(self.tmp.name) / "conv_test.db"
        self.env = patch.dict(
            os.environ,
            STORAGE_DIR=self.tmp.name,
            CASE_ZIP_PATH=str(Path(self.tmp.name) / "missing.zip"),
        )
        self.env.start()

        from app.database import Base
        from app.models import Attempt, Project, Task

        self.Base = Base
        self.Project = Project
        self.Task = Task
        self.Attempt = Attempt

        self.engine = self._make_engine(self.db_file)
        # Создаём сначала ТОЛЬКО старую схему с данными (до импорта/инициализации conversations)
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False, future=True)

        with self.Session() as db:
            p1 = Project(slug="proj-1", name="Открытый город", repo_path=str(Path(self.tmp.name) / "p1"))
            p2 = Project(slug="proj-2", name="Музей", repo_path=str(Path(self.tmp.name) / "p2"))
            db.add_all([p1, p2])
            db.flush()
            t1 = Task(project_id=p1.id, source_message="Старая задача 1", title="Задача 1", status="draft")
            t2 = Task(project_id=p2.id, source_message="Задача проекта 2", title="Задача 2", status="draft")
            db.add_all([t1, t2])
            db.commit()
            self.p1_id, self.p2_id = p1.id, p2.id
            self.t1_id, self.t2_id = t1.id, t2.id

        # Импорт НЕ должен автоматически создавать таблицы conversations
        import app.services.conversations as conv

        self.conv = conv
        conv.ensure_schema(self.engine)
        # Повторный вызов ensure_schema безопасен и идемпотентен
        conv.ensure_schema(self.engine)

    def tearDown(self):
        self.engine.dispose()
        self.env.stop()
        _detach_app()
        sys.modules.update(self._prev_modules)
        self.tmp.cleanup()

    @staticmethod
    def _make_engine(db_path: Path):
        eng = create_engine(
            f"sqlite:///{db_path.as_posix()}",
            connect_args={"check_same_thread": False, "timeout": 15},
            future=True,
        )

        @event.listens_for(eng, "connect")
        def _set_sqlite_pragmas(dbapi_conn, _):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA busy_timeout=10000")
            cur.close()

        return eng

    def test_old_data_preserved_and_persists_across_reopen(self):
        with self.Session() as db:
            c = self.conv.create_conversation(db, self.p1_id, "Расписание занятий")
            self.assertEqual(c["last_seq"], 0)
            self.assertTrue(c["updated_at"].endswith("Z"))
            m = self.conv.append_message(
                db,
                self.p1_id,
                c["id"],
                role="user",
                text="Привет 🚀\nНужна таблица расписания",
                kind="chat",
                client_id="reopen-001",
            )
            db.commit()
            cid, mid = c["id"], m["id"]

        # Закрываем engine и открываем файл БД заново
        self.engine.dispose()
        self.engine = self._make_engine(self.db_file)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False, future=True)

        with self.Session() as db:
            # Старая задача на месте, новых задач и попыток переписка не создала
            self.assertEqual(db.execute(select(func.count(self.Task.id))).scalar_one(), 2)
            self.assertEqual(db.execute(select(func.count(self.Attempt.id))).scalar_one(), 0)

            got_c = self.conv.get_conversation(db, self.p1_id, cid)
            self.assertEqual(got_c["last_seq"], 1)
            page = self.conv.get_messages(db, self.p1_id, cid)
            self.assertEqual(len(page["items"]), 1)
            self.assertEqual(page["items"][0]["id"], mid)
            self.assertEqual(page["items"][0]["text"], "Привет 🚀\nНужна таблица расписания")
            # Проверяем строгую JSON-сериализуемость и ключи по договору
            json.dumps(got_c, ensure_ascii=False)
            json.dumps(page, ensure_ascii=False)
            self.assertEqual(
                set(got_c.keys()), {"id", "project_id", "title", "updated_at", "last_seq"}
            )
            self.assertEqual(
                set(page["items"][0].keys()),
                {"id", "conversation_id", "seq", "role", "text", "kind", "task_id", "created_at", "client_id"},
            )

    def test_empty_conversation_and_equal_timestamps_ordering(self):
        fixed_ts = datetime(2026, 12, 24, 10, 0, 0, tzinfo=timezone.utc)
        with self.Session() as db:
            c1 = self.conv.create_conversation(db, self.p1_id, "Первый")
            c2 = self.conv.create_conversation(db, self.p1_id, "Второй")
            c3 = self.conv.create_conversation(db, self.p1_id, "Третий")
            # Выставляем одинаковое updated_at — при равенстве больший id идёт первым
            for rec in db.query(self.conv.ConversationRecord).all():
                rec.updated_at = fixed_ts
            db.commit()

            listed = self.conv.list_conversations(db, self.p1_id)
            self.assertEqual([x["id"] for x in listed], [c3["id"], c2["id"], c1["id"]])
            self.assertEqual(listed[0]["updated_at"], "2026-12-24T10:00:00Z")

            empty_page = self.conv.get_messages(db, self.p1_id, c1["id"])
            self.assertEqual(empty_page, {"items": [], "has_more": False, "next_before_seq": None})
            empty_ctx = self.conv.get_context(db, self.p1_id, c1["id"])
            self.assertEqual(empty_ctx, {"items": [], "truncated": False})

    def test_two_projects_isolation_and_task_link_checks(self):
        with self.Session() as db:
            c1 = self.conv.create_conversation(db, self.p1_id, "Чат проекта 1")
            c2 = self.conv.create_conversation(db, self.p2_id, "Чат проекта 2")

            # Ссылка на задачу своего проекта разрешена
            m_ok = self.conv.append_message(
                db,
                self.p1_id,
                c1["id"],
                role="assistant",
                text="Создана задача №1",
                kind="task_link",
                task_id=self.t1_id,
                client_id="link-1",
            )
            self.assertEqual(m_ok["task_id"], self.t1_id)
            db.commit()

            # Ссылка на задачу ЧУЖОГО проекта запрещена
            with self.assertRaises(self.conv.ConversationNotFoundError):
                self.conv.append_message(
                    db,
                    self.p1_id,
                    c1["id"],
                    role="assistant",
                    text="Чужая задача",
                    kind="task_link",
                    task_id=self.t2_id,
                    client_id="link-foreign",
                )

            # Доступ к чужому диалогу с корректным id не раскрывает его существование
            with self.assertRaises(self.conv.ConversationNotFoundError) as err_foreign:
                self.conv.get_conversation(db, self.p1_id, c2["id"])
            with self.assertRaises(self.conv.ConversationNotFoundError) as err_missing:
                self.conv.get_conversation(db, self.p1_id, 999999)
            self.assertEqual(str(err_foreign.exception), str(err_missing.exception))

            # Другой диалог может использовать тот же client_id
            m_same_cid = self.conv.append_message(
                db,
                self.p2_id,
                c2["id"],
                role="user",
                text="Тот же client_id в другом диалоге",
                client_id="link-1",
            )
            self.assertEqual(m_same_cid["seq"], 1)
            db.commit()

    def test_pagination_125_messages_with_mid_pagination_insert_and_context_limits(self):
        with self.Session() as db:
            c = self.conv.create_conversation(db, self.p1_id, "Длинная переписка")
            for i in range(1, 126):
                self.conv.append_message(
                    db,
                    self.p1_id,
                    c["id"],
                    role="user" if i % 2 else "assistant",
                    text=f"Реплика №{i} · кириллица и эмодзи ✅",
                    kind="clarification" if i % 5 == 0 else "chat",
                    client_id=f"msg-{i:03d}",
                )
            db.commit()

            # Листаем страницы по 30 сообщений назад, и посередине вставляем сообщение №126
            collected: list[int] = []
            p1 = self.conv.get_messages(db, self.p1_id, c["id"], limit=30)
            self.assertTrue(p1["has_more"])
            self.assertEqual([m["seq"] for m in p1["items"]], list(range(96, 126)))
            self.assertEqual(p1["next_before_seq"], 96)
            collected = [m["seq"] for m in p1["items"]] + collected

            # Новая вставка №126 во время пагинации не ломает next_before_seq
            self.conv.append_message(
                db, self.p1_id, c["id"], role="user", text="Новая реплика 126", client_id="msg-126"
            )
            db.commit()

            before = p1["next_before_seq"]
            while before is not None:
                pg = self.conv.get_messages(db, self.p1_id, c["id"], before_seq=before, limit=30)
                seqs = [m["seq"] for m in pg["items"]]
                self.assertEqual(seqs, sorted(seqs))
                collected = seqs + collected
                before = pg["next_before_seq"]

            # Ни одного пропуска и ни одного дубля для 1..125
            self.assertEqual(collected, list(range(1, 126)))

            # Контекст: лимит по max_messages
            ctx_m = self.conv.get_context(db, self.p1_id, c["id"], max_messages=5, max_chars=10000)
            self.assertTrue(ctx_m["truncated"])
            self.assertEqual([m["seq"] for m in ctx_m["items"]], [122, 123, 124, 125, 126])

            # Контекст: лимит по max_chars
            ctx_c = self.conv.get_context(db, self.p1_id, c["id"], max_messages=20, max_chars=60)
            self.assertTrue(ctx_c["truncated"])
            self.assertTrue(sum(len(m["text"]) for m in ctx_c["items"]) <= 60)
            self.assertGreaterEqual(len(ctx_c["items"]), 1)

            # Последняя реплика одна длиннее max_chars -> пустой список и truncated=True
            self.conv.append_message(
                db, self.p1_id, c["id"], role="user", text="А" * 120, client_id="msg-long"
            )
            db.commit()
            ctx_over = self.conv.get_context(db, self.p1_id, c["id"], max_messages=10, max_chars=50)
            self.assertEqual(ctx_over, {"items": [], "truncated": True})

    def test_validation_and_client_id_idempotency_and_conflict(self):
        with self.Session() as db:
            c = self.conv.create_conversation(db, self.p1_id, "Валидация")
            db.commit()

            # Ошибки валидации
            with self.assertRaises(self.conv.ConversationValidationError):
                self.conv.create_conversation(db, self.p1_id, "   ")
            with self.assertRaises(self.conv.ConversationValidationError):
                self.conv.create_conversation(db, self.p1_id, "Я" * 121)
            with self.assertRaises(self.conv.ConversationValidationError):
                self.conv.append_message(db, self.p1_id, c["id"], role="system", text="hi", client_id="v1")
            with self.assertRaises(self.conv.ConversationValidationError):
                self.conv.append_message(db, self.p1_id, c["id"], role="user", text="   \n  ", client_id="v2")
            with self.assertRaises(self.conv.ConversationValidationError):
                self.conv.append_message(db, self.p1_id, c["id"], role="user", text="x" * 4001, client_id="v3")
            with self.assertRaises(self.conv.ConversationValidationError):
                self.conv.append_message(
                    db, self.p1_id, c["id"], role="user", text="ok", kind="chat", task_id=self.t1_id, client_id="v4"
                )
            with self.assertRaises(self.conv.ConversationValidationError):
                self.conv.append_message(
                    db, self.p1_id, c["id"], role="assistant", text="ok", kind="task_link", task_id=None, client_id="v5"
                )

            # Идемпотентный повтор client_id: не меняет id, seq, last_seq и updated_at
            m1 = self.conv.append_message(
                db, self.p1_id, c["id"], role="user", text="Первое сообщение", client_id="idem-1"
            )
            db.commit()
            conv_before = self.conv.get_conversation(db, self.p1_id, c["id"])

            m1_repeat = self.conv.append_message(
                db, self.p1_id, c["id"], role="user", text="Первое сообщение", client_id="idem-1"
            )
            db.commit()
            conv_after = self.conv.get_conversation(db, self.p1_id, c["id"])
            self.assertEqual(m1_repeat, m1)
            self.assertEqual(conv_after["last_seq"], conv_before["last_seq"])
            self.assertEqual(conv_after["updated_at"], conv_before["updated_at"])

            # Повтор с другим текстом / ролью / видом -> ConversationConflictError
            with self.assertRaises(self.conv.ConversationConflictError):
                self.conv.append_message(
                    db, self.p1_id, c["id"], role="user", text="Другой текст", client_id="idem-1"
                )
            with self.assertRaises(self.conv.ConversationConflictError):
                self.conv.append_message(
                    db, self.p1_id, c["id"], role="assistant", text="Первое сообщение", client_id="idem-1"
                )

    def test_concurrent_sessions_and_rollback_recovery(self):
        with self.Session() as db:
            c = self.conv.create_conversation(db, self.p1_id, "Параллельная запись")
            db.commit()
            cid = c["id"]

        # 1. Восстановление после отката транзакции вызывающего кода
        with self.Session() as db:
            m_rolled = self.conv.append_message(
                db, self.p1_id, cid, role="user", text="Будет откачено", client_id="rb-1"
            )
            self.assertEqual(m_rolled["seq"], 1)
            db.rollback()

        with self.Session() as db:
            self.assertEqual(self.conv.get_conversation(db, self.p1_id, cid)["last_seq"], 0)
            m_real = self.conv.append_message(
                db, self.p1_id, cid, role="user", text="После отката", client_id="rb-2"
            )
            db.commit()
            self.assertEqual(m_real["seq"], 1)

        # 2. Параллельная запись из двух независимых сессий и потоков
        barrier = threading.Barrier(2)
        results: list[int] = []
        errors: list[Exception] = []
        lock = threading.Lock()

        def worker(prefix: str):
            try:
                barrier.wait(timeout=5)
                for i in range(10):
                    with self.Session() as s:
                        msg = self.conv.append_message(
                            s,
                            self.p1_id,
                            cid,
                            role="user",
                            text=f"{prefix}-{i}",
                            client_id=f"{prefix}-{i}",
                        )
                        s.commit()
                        with lock:
                            results.append(msg["seq"])
            except Exception as exc:
                with lock:
                    errors.append(exc)

        t_a = threading.Thread(target=worker, args=("sessionA",))
        t_b = threading.Thread(target=worker, args=("sessionB",))
        t_a.start()
        t_b.start()
        t_a.join(timeout=15)
        t_b.join(timeout=15)

        self.assertEqual(errors, [])
        self.assertEqual(len(results), 20)
        self.assertEqual(sorted(results), list(range(2, 22)))

        with self.Session() as db:
            final_conv = self.conv.get_conversation(db, self.p1_id, cid)
            self.assertEqual(final_conv["last_seq"], 21)


if __name__ == "__main__":
    unittest.main()
