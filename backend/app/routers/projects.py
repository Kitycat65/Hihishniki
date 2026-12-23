from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Project
from app.schemas import ProjectCreate, ProjectOut
from app.seed import reset_project_site_to_original
from app.services.agent_bridge import sandbox
from app.services.fsm import log_audit
from app.services.git_sandbox import SandboxError
from app.services.git_utils import get_git_log, get_head_commit, list_site_files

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
    head_commit = get_head_commit(repo_dir) if (repo_dir / ".git").exists() else ""
    return ProjectOut(
        id=proj.id,
        slug=proj.slug,
        name=proj.name,
        description=proj.description,
        files=list_site_files(repo_dir),
        head_commit=head_commit,
        live_preview_url=f"/preview/live/{proj.slug}/index.html",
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
    exists = db.query(Project).filter(Project.slug == payload.slug).first()
    if exists:
        raise HTTPException(status_code=409, detail=f"Проект со slug {payload.slug!r} уже существует")

    try:
        init_info = sandbox.init_project(payload.slug)
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc

    repo_dir = sandbox._project(payload.slug)
    proj = Project(
        slug=payload.slug,
        name=payload.name,
        description=payload.description,
        repo_path=str(repo_dir),
        original_path=str(Path(__file__).resolve().parent.parent.parent / "site_seed"),
    )
    db.add(proj)
    db.flush()

    log_audit(
        db,
        event_type="project_created",
        actor=x_actor,
        project_id=proj.id,
        summary=f"Создан новый проект «{proj.name}» ({proj.slug}) в GitSandbox",
        details={"slug": proj.slug, "initial_commit": init_info["commit_hash"]},
    )
    db.commit()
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
    try:
        raw_bytes = sandbox.read_site_file("live", proj.slug, file_path)
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc

    return {
        "project_slug": proj.slug,
        "path": file_path,
        "content": raw_bytes.decode("utf-8", errors="replace"),
    }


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
        "live_preview_url": f"/preview/live/{proj.slug}/index.html",
    }
