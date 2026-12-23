from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Header, HTTPException, UploadFile
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Attempt, AuditLog, Project, Task
from app.schemas import ProjectCreate, ProjectOut, ProjectStats, RejectionReason
from app.seed import reset_project_site_to_original
from app.services.agent_bridge import sandbox
from app.services.fsm import log_audit
from app.services.git_sandbox import SandboxError, tracked_files
from app.services.git_utils import get_git_log, get_head_commit
from app.services.site_archive import MAX_ARCHIVE_BYTES, read_site_archive
from app.services.site_files import TEXT_TYPES, extension, site_entry

router = APIRouter(prefix="/api/projects", tags=["Projects"])


def resolve_project(db: Session, project_key: str) -> Project:
    if project_key.isdigit():
        proj = db.query(Project).filter(Project.id == int(project_key)).first()
    else:
        proj = db.query(Project).filter(Project.slug == project_key).first()
    if not proj:
        raise HTTPException(status_code=404, detail=f"Проект {project_key!r} не найден")
    return proj


def serialize_project(proj: Project) -> ProjectOut:
    repo_dir = Path(proj.repo_path)
    initialized = (repo_dir / ".git").is_dir()
    files = tracked_files(repo_dir) if initialized else []
    head_commit = get_head_commit(repo_dir) if initialized else ""
    return ProjectOut(
        id=proj.id,
        slug=proj.slug,
        name=proj.name,
        description=proj.description,
        files=files,
        head_commit=head_commit,
        live_preview_url=f"/preview/live/{proj.slug}/{quote(site_entry(files) or 'index.html')}",
        created_at=proj.created_at,
    )


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)) -> list[ProjectOut]:
    projects = db.query(Project).order_by(Project.id.asc()).all()
    return [serialize_project(p) for p in projects]


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(
    payload: ProjectCreate,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> ProjectOut:
    return _create_project(db, payload.slug, payload.name, payload.description, x_actor)


@router.post("/upload", response_model=ProjectOut, status_code=201)
def upload_project(
    file: UploadFile,
    slug: str = Form(min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$"),
    name: str = Form(default="", max_length=255),
    description: str = Form(default=""),
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> ProjectOut:
    if extension(file.filename or "") != ".zip":
        raise HTTPException(status_code=415, detail="Загрузите ZIP-архив статического сайта.")
    if file.size is not None and file.size > MAX_ARCHIVE_BYTES:
        raise HTTPException(status_code=413, detail="ZIP превышает 16 МБ.")
    try:
        files = read_site_archive(file.file.read(MAX_ARCHIVE_BYTES + 1))
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    return _create_project(db, slug, name.strip() or slug, description, x_actor, files=files)


def _create_project(db, slug, name, description, actor, *, files=None):
    db.execute(text("BEGIN IMMEDIATE"))
    if db.query(Project.id).filter(Project.slug == slug).first():
        raise HTTPException(status_code=409, detail=f"Проект со slug {slug!r} уже существует")

    try:
        init_info = sandbox.init_project(slug, files)
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc

    repo_dir = sandbox._project(slug)
    proj = Project(
        slug=slug,
        name=name,
        description=description,
        repo_path=str(repo_dir),
        original_path="" if files is not None else str(Path(__file__).resolve().parent.parent.parent / "site_seed"),
    )
    try:
        db.add(proj)
        db.flush()
        log_audit(
            db,
            event_type="project_uploaded" if files is not None else "project_created",
            actor=actor,
            project_id=proj.id,
            summary=f"Создан новый проект «{proj.name}» ({proj.slug}) в GitSandbox",
            details={"slug": proj.slug, "initial_commit": init_info["commit_hash"]},
        )
        db.commit()
    except Exception:
        if files is not None:
            sandbox.discard_import(slug, init_info["commit_hash"])
        raise
    db.refresh(proj)
    return serialize_project(proj)


@router.get("/{project_key}", response_model=ProjectOut)
def get_project(project_key: str, db: Session = Depends(get_db)) -> ProjectOut:
    proj = resolve_project(db, project_key)
    return serialize_project(proj)


@router.get("/{project_key}/files/{file_path:path}")
def read_project_file(
    project_key: str,
    file_path: str,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    proj = resolve_project(db, project_key)
    if extension(file_path) not in TEXT_TYPES:
        raise HTTPException(status_code=415, detail="Ресурсы доступны по адресу предпросмотра.")
    try:
        raw_bytes = sandbox.read_site_file("live", proj.slug, file_path)
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc

    return {
        "project_slug": proj.slug,
        "path": file_path,
        "content": raw_bytes.decode("utf-8", errors="replace"),
    }


@router.get("/{project_key}/stats", response_model=ProjectStats)
def get_project_stats(project_key: str, db: Session = Depends(get_db)) -> ProjectStats:
    project = resolve_project(db, project_key)
    statuses = dict(db.query(Task.status, func.count(Task.id))
                    .filter(Task.project_id == project.id).group_by(Task.status).all())
    counts: Counter[str] = Counter()
    labels = {}

    def add_reason(comment):
        if comment and (label := " ".join(comment.split())):
            key = label.casefold()
            counts[key] += 1
            labels.setdefault(key, label)

    attempts_with_comments = set()
    rejected_attempts = (
        db.query(Attempt.id, Attempt.comment).join(Task)
        .filter(Task.project_id == project.id, Attempt.decision == "rejected")
        .order_by(Attempt.id).all()
    )
    for attempt_id, comment in rejected_attempts:
        if comment and comment.strip():
            attempts_with_comments.add(attempt_id)
            add_reason(comment)

    audits = (
        db.query(AuditLog)
        .filter(AuditLog.project_id == project.id,
                AuditLog.event_type.in_(("attempt_rejected", "task_declined")))
        .order_by(AuditLog.id)
    )
    for audit in audits:
        details = audit.details
        if audit.event_type == "task_declined":
            add_reason(details.get("reason"))
        elif details.get("attempt_id") not in attempts_with_comments:
            add_reason(details.get("comment"))
            if details.get("attempt_id") is not None:
                attempts_with_comments.add(details["attempt_id"])

    return ProjectStats(
        project_slug=project.slug, total_tasks=sum(statuses.values()),
        accepted=statuses.get("accepted", 0),
        rejected=statuses.get("rejected", 0) + statuses.get("declined", 0),
        rolled_back=statuses.get("rolled_back", 0),
        top_rejection_reasons=[
            RejectionReason(reason=labels[key], count=counts[key])
            for key in sorted(counts, key=lambda key: (-counts[key], key))[:5]
        ],
    )


@router.get("/{project_key}/journal")
def get_change_journal(project_key: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    project = resolve_project(db, project_key)
    try:
        return sandbox.journal(project.slug)
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc


@router.get("/{project_key}/git-log")
def get_project_git_history(
    project_key: str,
    limit: int = 30,
    db: Session = Depends(get_db),
) -> list[dict[str, str]]:
    proj = resolve_project(db, project_key)
    return get_git_log(Path(proj.repo_path), limit=limit)


@router.post("/{project_key}/reset")
def reset_project(
    project_key: str,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    proj = resolve_project(db, project_key)
    try:
        head_hash = reset_project_site_to_original(proj)
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc

    log_audit(
        db,
        event_type="site_reset",
        actor=x_actor,
        project_id=proj.id,
        summary=f"Рабочая копия сайта «{proj.name}» сброшена к эталонному исходному состоянию",
        details={"head_commit": head_hash},
    )
    db.commit()
    return {
        "status": "ok",
        "project_slug": proj.slug,
        "head_commit": head_hash,
        "live_preview_url": serialize_project(proj).live_preview_url,
    }
