"""Воспроизводимый пример работы модуля app.services.conversations на временной базе SQLite."""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def main() -> None:
    backend_dir = Path(__file__).resolve().parents[2] / "backend"
    sys.path.insert(0, str(backend_dir))

    with tempfile.TemporaryDirectory() as tmp:
        os.environ["STORAGE_DIR"] = tmp
        os.environ["CASE_ZIP_PATH"] = str(Path(tmp) / "missing.zip")

        from app.database import Base
        from app.models import Project, Task
        from app.services import conversations as conv

        db_path = Path(tmp) / "demo.db"
        engine = create_engine(
            f"sqlite:///{db_path.as_posix()}",
            connect_args={"check_same_thread": False},
            future=True,
        )
        try:
            Base.metadata.create_all(bind=engine)
            conv.ensure_schema(engine)
            Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

            with Session() as db:
                proj = Project(slug="demo-site", name="Открытый город", repo_path=str(Path(tmp) / "repo"))
                db.add(proj)
                db.flush()
                task = Task(project_id=proj.id, source_message="Добавьте таблицу расписания", title="Таблица расписания")
                db.add(task)
                db.commit()

                conversation = conv.create_conversation(db, proj.id, "Расписание занятий")
                m1 = conv.append_message(
                    db,
                    proj.id,
                    conversation["id"],
                    role="user",
                    text="Нужно добавить таблицу расписания на сайт",
                    kind="chat",
                    client_id="demo-001",
                )
                m2 = conv.append_message(
                    db,
                    proj.id,
                    conversation["id"],
                    role="assistant",
                    text="На какой странице разместить таблицу?",
                    kind="clarification",
                    client_id="demo-002",
                )
                m3 = conv.append_message(
                    db,
                    proj.id,
                    conversation["id"],
                    role="assistant",
                    text="Создана карточка задачи №1",
                    kind="task_link",
                    task_id=task.id,
                    client_id="demo-003",
                )
                db.commit()

                page = conv.get_messages(db, proj.id, conversation["id"], limit=2)
                older = conv.get_messages(db, proj.id, conversation["id"], before_seq=page["next_before_seq"], limit=2)
                context = conv.get_context(db, proj.id, conversation["id"], max_messages=20, max_chars=6000)

                print("=== Conversation ===")
                print(json.dumps(conv.get_conversation(db, proj.id, conversation["id"]), ensure_ascii=False, indent=2))
                print("\n=== Latest Message (task_link) ===")
                print(json.dumps(m3, ensure_ascii=False, indent=2))
                print("\n=== MessagePage (limit=2) ===")
                print(json.dumps(page, ensure_ascii=False, indent=2))
                print("\n=== Previous MessagePage ===")
                print(json.dumps(older, ensure_ascii=False, indent=2))
                print("\n=== Context ===")
                print(json.dumps(context, ensure_ascii=False, indent=2))
                assert m1["seq"] == 1 and m2["seq"] == 2 and m3["seq"] == 3
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
