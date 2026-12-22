from __future__ import annotations

from typing import Any
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Attempt, AuditLog, Project, Task
from app.schemas import AuditLogOut
from app.seed import load_case_messages, load_task_template

router = APIRouter(prefix="/api/case", tags=["Case Materials & Analytics"])


def serialize_audit(entry: AuditLog) -> AuditLogOut:
    return AuditLogOut(
        id=entry.id,
        project_id=entry.project_id,
        task_id=entry.task_id,
        event_type=entry.event_type,
        actor=entry.actor,
        summary=entry.summary,
        details=entry.details,
        created_at=entry.created_at,
    )


@router.get("/messages")
def get_case_messages() -> list[dict[str, Any]]:
    """Returns the 8 reference customer messages (T1..T8) from messages.json."""
    return load_case_messages()


@router.get("/template")
def get_case_task_template() -> dict[str, Any]:
    """Returns the official task_template.json structure, statuses, and rules."""
    return load_task_template()


@router.get("/audit", response_model=list[AuditLogOut])
def list_global_audit_logs(
    project_id: int | None = Query(default=None),
    task_id: int | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    query = db.query(AuditLog)
    if project_id is not None:
        query = query.filter(AuditLog.project_id == project_id)
    if task_id is not None:
        query = query.filter(AuditLog.task_id == task_id)
    rows = query.order_by(AuditLog.id.desc()).limit(limit).all()
    return [serialize_audit(r) for r in rows]


@router.get("/stats")
def get_service_stats(db: Session = Depends(get_db)) -> dict[str, Any]:
    """Aggregated statistics for advanced-level dashboard."""
    status_rows = (
        db.query(Task.status, func.count(Task.id)).group_by(Task.status).all()
    )
    by_status = {status: count for status, count in status_rows}

    decision_rows = (
        db.query(Attempt.decision, func.count(Attempt.id)).group_by(Attempt.decision).all()
    )
    attempts_by_decision = {dec: count for dec, count in decision_rows}

    total_projects = db.query(func.count(Project.id)).scalar() or 0
    total_tasks = db.query(func.count(Task.id)).scalar() or 0
    total_attempts = db.query(func.count(Attempt.id)).scalar() or 0
    blocked_handovers = (
        db.query(func.count(AuditLog.id))
        .filter(AuditLog.event_type == "handover_blocked")
        .scalar()
        or 0
    )

    return {
        "total_projects": total_projects,
        "total_tasks": total_tasks,
        "tasks_by_status": by_status,
        "total_attempts": total_attempts,
        "attempts_by_decision": attempts_by_decision,
        "blocked_handovers_count": blocked_handovers,
    }
