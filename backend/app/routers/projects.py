from __future__ import annotations

from collections import Counter
from pathlib import Path
import re
import secrets
from typing import Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Header, HTTPException, Query, UploadFile
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Attempt, AuditLog, Project, Task
from app.schemas import ProjectCreate, ProjectOut, ProjectStats, RejectionReason
from app.seed import reset_project_site_to_original
from app.services.agent_bridge import sandbox
from app.services.fsm import log_audit
from app.services.git_sandbox import SandboxError, git as run_sandbox_git, tracked_files
from app.services.git_utils import get_git_log, get_head_commit
from app.services.site_archive import MAX_ARCHIVE_BYTES, LegacyNames, read_site_archive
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
    legacy_encoding: Literal["cp866", "cp437"] | None = Form(default=None),
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> ProjectOut:
    if extension(file.filename or "") != ".zip":
        raise HTTPException(status_code=415, detail="Загрузите ZIP-архив статического сайта.")
    if file.size is not None and file.size > MAX_ARCHIVE_BYTES:
        raise HTTPException(status_code=413, detail="ZIP превышает 16 МБ.")
    try:
        files = read_site_archive(file.file.read(MAX_ARCHIVE_BYTES + 1), legacy_encoding=legacy_encoding)
    except LegacyNames as exc:
        raise HTTPException(status_code=409, detail={"code": "zip_encoding", **exc.choices}) from exc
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
            if details.get("attempt_id") not in attempts_with_comments:
                add_reason(details.get("reason"))
        elif details.get("attempt_id") not in attempts_with_comments:
            add_reason(details.get("comment"))
            if details.get("attempt_id") is not None:
                attempts_with_comments.add(details["attempt_id"])

    attempts = (db.query(Task.status, func.count(Attempt.id))
                .join(Attempt, Attempt.task_id == Task.id)
                .filter(Task.project_id == project.id)
                .group_by(Task.id, Task.status).all())
    awaiting = sum(bool(t.unresolved_critical_questions) for t in
                   db.query(Task).filter_by(project_id=project.id, status="draft"))
    return ProjectStats(
        first_try=sum(status == "accepted" and n == 1 for status,n in attempts),
        average_attempts=round(sum(n for _,n in attempts)/len(attempts), 2) if attempts else None,
        awaiting_answers=awaiting,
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
        entries = sandbox.journal(project.slug)
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc

    repo = Path(project.repo_path)
    head_commit = get_head_commit(repo)
    live_url = serialize_project(project).live_preview_url

    # Map numeric task IDs to their titles and source_message_id so journal clearly shows origin
    tasks_by_id = {
        t.id: t for t in db.query(Task).filter(Task.project_id == project.id).all()
    }

    enriched: list[dict[str, Any]] = []
    for entry in entries:
        item = dict(entry)
        commit_hash = str(item.get("commit_hash") or item.get("commit") or "")
        target_hash = str(item.get("reverted_commit") or item.get("reverts") or item.get("target") or "")
        raw_task_id = str(item.get("task_id") or "")
        m = re.search(r"(\d+)", raw_task_id)
        num_task_id = int(m.group(1)) if m else None
        task_obj = tasks_by_id.get(num_task_id) if num_task_id is not None else None

        if task_obj:
            src_tag = f" ({task_obj.source_message_id})" if task_obj.source_message_id else ""
            origin = f"Задача #{task_obj.id}{src_tag}: {task_obj.title or task_obj.source_message[:60]}"
        elif commit_hash:
            origin = f"Проект «{project.name}» (исходное состояние)"
        else:
            origin = f"Проект «{project.name}»"

        item["is_current"] = bool(commit_hash and head_commit and commit_hash.startswith(head_commit[:7]))
        item["short_commit"] = commit_hash[:7] if commit_hash else ""
        item["short_target"] = target_hash[:7] if target_hash else ""
        item["task_numeric_id"] = num_task_id
        item["source_origin"] = origin
        item["links"] = {
            "task_url": f"/api/tasks/{num_task_id}" if num_task_id is not None else None,
            "task_anchor": f"#task-{num_task_id}" if num_task_id is not None else None,
            "commit_anchor": f"#commit-{commit_hash[:7]}" if commit_hash else None,
            "target_commit_anchor": f"#commit-{target_hash[:7]}" if target_hash else None,
            "diff_vs_current_url": f"/api/projects/{project.slug}/diff/{commit_hash}" if commit_hash else None,
            "live_preview_url": live_url,
        }
        enriched.append(item)
    return enriched


@router.get("/{project_key}/diff/{commit_hash}")
def diff_commit_against_current(
    project_key: str,
    commit_hash: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Сравнивает выбранную историческую версию (коммит) с текущей версией сайта (HEAD)."""
    if not re.fullmatch(r"[0-9a-fA-F]{7,40}", commit_hash):
        raise HTTPException(status_code=400, detail="Некорректный хеш коммита.")
    project = resolve_project(db, project_key)
    repo = Path(project.repo_path)
    head_commit = get_head_commit(repo)
    try:
        full_commit = run_sandbox_git(repo, "rev-parse", "--verify", f"{commit_hash}^{{commit}}").stdout.decode("utf-8").strip()
        diff_text = run_sandbox_git(repo, "-c", "core.quotePath=false", "diff", f"{full_commit}..HEAD").stdout.decode("utf-8", errors="replace")
        names_raw = run_sandbox_git(repo, "diff", "--name-only", "-z", f"{full_commit}..HEAD").stdout.decode("utf-8", errors="replace")
    except SandboxError as exc:
        raise HTTPException(status_code=404, detail=f"Коммит {commit_hash} не найден в истории проекта.") from exc

    changed_files = [name for name in names_raw.split("\0") if name]
    return {
        "project_slug": project.slug,
        "commit_hash": full_commit,
        "short_commit": full_commit[:7],
        "head_commit": head_commit,
        "short_head": head_commit[:7] if head_commit else "",
        "is_identical": not bool(changed_files),
        "changed_files": changed_files,
        "diff": diff_text,
        "live_preview_url": serialize_project(project).live_preview_url,
    }


@router.get("/{project_key}/events")
def get_project_events(
    project_key: str,
    limit: int = 250,
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    """Единый журнал всех событий проекта с разделением на действия админа и ответы ИИ."""
    project = resolve_project(db, project_key)
    tasks_by_id = {
        t.id: t for t in db.query(Task).filter(Task.project_id == project.id).all()
    }
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.project_id == project.id)
        .order_by(AuditLog.id.desc())
        .limit(max(1, min(limit, 500)))
        .all()
    )
    ai_types = {
        "questions_suggested", "model_review", "agent_run_started",
        "attempt_generated", "attempt_created", "agent_failed",
        "sandbox_violation", "interrupted",
    }
    skip_types = {"request_mode", "scope"}

    events: list[dict[str, Any]] = []
    for row in rows:
        et = row.event_type or ""
        if et in skip_types:
            continue
        details = row.details
        t_obj = tasks_by_id.get(row.task_id) if row.task_id is not None else None
        task_title = (t_obj.title or t_obj.source_message[:60]) if t_obj else ""
        task_status = t_obj.status if t_obj else ""
        created = row.created_at.isoformat() if row.created_at else ""
        linked_id = details.get("linked_task_id")

        if et == "dialogue":
            resp = str(details.get("response") or "").strip()
            msg = str(details.get("message") or "").strip()
            if resp:
                events.append({
                    "id": f"{row.id}-ai",
                    "role": "ai",
                    "actor_label": "ИИ-агент",
                    "event_type": "dialogue_ai",
                    "summary": resp,
                    "task_id": row.task_id,
                    "task_title": task_title,
                    "task_status": task_status,
                    "linked_task_id": linked_id,
                    "created_at": created,
                })
            if msg:
                events.append({
                    "id": f"{row.id}-admin",
                    "role": "admin",
                    "actor_label": "Админ",
                    "event_type": "dialogue_admin",
                    "summary": msg,
                    "task_id": row.task_id,
                    "task_title": task_title,
                    "task_status": task_status,
                    "linked_task_id": linked_id,
                    "created_at": created,
                })
            continue

        actor_low = (row.actor or "").casefold()
        is_ai = (
            et in ai_types
            or any(k in actor_low for k in ("agent", "qwen", "ai", "bot", "llm", "model"))
            or (et == "draft_saved" and any(k in (row.summary or "").casefold() for k in ("по диалогу", "определены по заявке")))
        )
        events.append({
            "id": str(row.id),
            "role": "ai" if is_ai else "admin",
            "actor_label": "ИИ-агент" if is_ai else "Админ",
            "event_type": et,
            "summary": row.summary or et,
            "task_id": row.task_id,
            "task_title": task_title,
            "task_status": task_status,
            "linked_task_id": linked_id,
            "created_at": created,
        })
    return events


@router.get("/{project_key}/git-log")
def get_project_git_history(
    project_key: str,
    limit: int = 30,
    db: Session = Depends(get_db),
) -> list[dict[str, str]]:
    proj = resolve_project(db, project_key)
    return get_git_log(Path(proj.repo_path), limit=limit)


@router.post("/{project_key}/assets", status_code=201)
def upload_project_asset(
    project_key: str,
    file: UploadFile,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Загружает картинку (.png/.jpg/.jpeg/.webp/.gif/.svg) в папку assets/ проекта, чтобы агент мог вставить её на сайт."""
    allowed_img = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"}
    orig_name = Path(file.filename or "image.png").name
    ext = extension(orig_name)
    if ext not in allowed_img:
        raise HTTPException(
            status_code=415,
            detail=f"Поддерживаются только изображения: {', '.join(sorted(allowed_img))}",
        )
    raw = file.file.read(4 * 1024 * 1024 + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="Файл изображения пуст.")
    if len(raw) > 4 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Размер изображения не должен превышать 4 МБ.")

    safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", Path(orig_name).stem).strip("_") or "image"
    rel_path = f"assets/{safe_stem[:60]}-{secrets.token_hex(5)}{ext}"
    proj = resolve_project(db, project_key)
    try:
        head_commit = sandbox.add_asset(proj.slug, rel_path, raw)
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail="Не удалось добавить изображение.") from exc
    log_audit(
        db,
        event_type="asset_uploaded",
        actor=x_actor,
        project_id=proj.id,
        summary=f"Загружено изображение {rel_path} в проект «{proj.name}»",
        details={"path": rel_path, "size_bytes": len(raw), "commit_hash": head_commit},
    )
    db.commit()
    return {
        "project_slug": proj.slug,
        "path": rel_path,
        "size_bytes": len(raw),
        "commit_hash": head_commit,
        "preview_url": f"/preview/live/{proj.slug}/{rel_path}",
    }


@router.delete("/{project_key}/assets")
def delete_project_asset(
    project_key: str,
    path: str = Query(..., min_length=1, max_length=255),
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    proj = resolve_project(db, project_key)
    try:
        head_commit = sandbox.delete_asset(proj.slug, path)
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    normalized = "/".join(part for part in path.replace("\\", "/").split("/") if part)
    log_audit(
        db,
        event_type="asset_deleted",
        actor=x_actor,
        project_id=proj.id,
        summary=f"Удалено изображение {normalized} из проекта «{proj.name}»",
        details={"path": normalized, "commit_hash": head_commit},
    )
    db.commit()
    return {
        "project_slug": proj.slug,
        "path": normalized,
        "commit_hash": head_commit,
    }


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
