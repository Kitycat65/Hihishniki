from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.config import CASE_DATA_DIR, CASE_ZIP_PATH
from app.models import AuditLog, Project
from app.services.agent_bridge import sandbox

DEFAULT_PROJECT_SLUG = "open-city"
DEFAULT_PROJECT_NAME = "Центр «Открытый город»"
DEFAULT_PROJECT_DESC = (
    "Учебный статический сайт городского центра из кейса Notamedia "
    "(index.html, lesson.html, signup.html, about.html, styles.css, catalog.js)."
)


def extract_case_metadata(zip_path: Path, case_data_dir: Path) -> bool:
    if not zip_path.exists():
        return False

    case_data_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            raw_name = info.filename.replace("\\", "/")
            if "__MACOSX" in raw_name or "/._" in raw_name or raw_name.endswith(".DS_Store"):
                continue
            parts = [p for p in raw_name.split("/") if p]
            if parts and parts[-1] in ("messages.json", "task_template.json", "README.md"):
                (case_data_dir / parts[-1]).write_bytes(zf.read(info))
    return True


def seed_initial_data(db: Session) -> Project | None:
    if not (CASE_DATA_DIR / "messages.json").exists():
        extract_case_metadata(CASE_ZIP_PATH, CASE_DATA_DIR)

    init_info = sandbox.init_project(DEFAULT_PROJECT_SLUG)
    repo_dir = sandbox._project(DEFAULT_PROJECT_SLUG)

    existing = db.query(Project).filter(Project.slug == DEFAULT_PROJECT_SLUG).first()
    if existing:
        if existing.repo_path != str(repo_dir):
            existing.repo_path = str(repo_dir)
            db.commit()
        return existing

    project = Project(
        slug=DEFAULT_PROJECT_SLUG,
        name=DEFAULT_PROJECT_NAME,
        description=DEFAULT_PROJECT_DESC,
        repo_path=str(repo_dir),
        original_path=str(Path(__file__).resolve().parent.parent / "site_seed"),
    )
    db.add(project)
    db.flush()

    audit = AuditLog(
        project_id=project.id,
        task_id=None,
        event_type="project_seeded",
        actor="system",
        summary=f"Инициализирован учебный проект «{project.name}» в GitSandbox ({init_info['commit_hash'][:7]})",
        details_json=json.dumps(
            {
                "slug": project.slug,
                "repo_path": project.repo_path,
                "initial_commit": init_info["commit_hash"],
            },
            ensure_ascii=False,
        ),
    )
    db.add(audit)
    db.commit()
    db.refresh(project)
    return project


def reset_project_site_to_original(project: Project) -> str:
    res = sandbox.reset_project(project.slug)
    return res["commit_hash"]


def load_case_messages() -> list[dict[str, Any]]:
    path = CASE_DATA_DIR / "messages.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def load_task_template() -> dict[str, Any]:
    path = CASE_DATA_DIR / "task_template.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))
