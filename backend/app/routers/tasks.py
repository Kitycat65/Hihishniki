from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Attempt, AuditLog, Project, Task
from app.routers.case import serialize_audit
from app.schemas import (
    AttemptAcceptRequest,
    AttemptOut,
    AttemptRejectRequest,
    AuditLogOut,
    FileDiffItem,
    HandoverCheckOut,
    RollbackConfirmRequest,
    RollbackPreviewOut,
    RunAgentRequest,
    TaskClarifyOut,
    TaskClarifyRequest,
    TaskCreate,
    TaskDeclineRequest,
    TaskFromCaseMessage,
    TaskOut,
    TaskUpdate,
)
from app.seed import DEFAULT_PROJECT_SLUG, load_case_messages
from app.services.agent_bridge import (
    apply_attempt,
    confirm_rollback,
    preview_rollback,
    resolve_sandbox_page,
    run_agent,
    run_clarifier_agent,
)
from app.services.fsm import (
    build_draft_preset_for_case_message,
    evaluate_card_completeness,
    evaluate_handover,
    log_audit,
)
from app.services.git_sandbox import SandboxError, tracked_files

router = APIRouter(prefix="/api/tasks", tags=["Tasks & Human-in-the-Loop Workflow"])


def _get_project_or_default(db: Session, project_id: int | None) -> Project:
    if project_id is not None and project_id > 0:
        proj = db.query(Project).filter(Project.id == project_id).first()
    else:
        proj = db.query(Project).filter(Project.slug == DEFAULT_PROJECT_SLUG).first()
    if not proj:
        raise HTTPException(status_code=404, detail="Целевой проект не найден")
    return proj


def _get_task_or_404(db: Session, task_id: int) -> Task:
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail=f"Задача #{task_id} не найдена")
    return task


def serialize_attempt(attempt: Attempt, default_entry: str = "index.html") -> AttemptOut:
    preview_url = attempt.staging_path or (
        f"/preview/staging/{attempt.staging_name}/{quote(default_entry)}" if attempt.staging_name else None
    )
    return AttemptOut(
        id=attempt.id,
        number=attempt.number,
        stage_id=attempt.staging_name,
        mode=attempt.mode,
        summary=attempt.summary,
        changed_files=attempt.changed_files,
        diff=attempt.diff,
        file_diffs=[FileDiffItem(**fd) for fd in attempt.file_diffs],
        warnings=attempt.warnings,
        decision=attempt.decision,
        comment=attempt.comment,
        commit_hash=attempt.commit_hash,
        staging_preview_url=preview_url,
        created_at=attempt.created_at,
        decided_at=attempt.decided_at,
    )


def serialize_task(task: Task, files: list[str] | None = None) -> TaskOut:
    can_run, missing, reasons = evaluate_handover(task)
    if files is None:
        files = tracked_files(Path(task.project.repo_path))
    entry_html = resolve_sandbox_page(task.page, task.files, files)
    slug = task.project.slug if task.project else DEFAULT_PROJECT_SLUG
    live_url = f"/preview/live/{slug}/{quote(entry_html)}"

    attempts_out = [serialize_attempt(a, default_entry=entry_html) for a in task.attempts]
    latest_staging_url = attempts_out[-1].staging_preview_url if attempts_out else None

    return TaskOut(
        id=task.id,
        project_id=task.project_id,
        project_slug=slug,
        source_message_id=task.source_message_id,
        source_message=task.source_message,
        title=task.title,
        page=task.page,
        files=task.files,
        change=task.change,
        expected_result=task.expected_result,
        acceptance_checks=task.acceptance_checks,
        questions=task.questions,
        unresolved_critical_questions=task.unresolved_critical_questions,
        status=task.status,
        human_confirmed=task.human_confirmed,
        decline_reason=task.decline_reason,
        active_commit_hash=task.active_commit_hash,
        rollback_commit_hash=task.rollback_commit_hash,
        rollback_stage_id=task.rollback_staging_name,
        live_preview_url=live_url,
        latest_staging_preview_url=latest_staging_url,
        handover_check=HandoverCheckOut(
            can_run_agent=can_run,
            missing_required_fields=missing,
            blocking_reasons=reasons,
        ),
        attempts=attempts_out,
        created_at=task.created_at,
        updated_at=task.updated_at,
    )


@router.get("", response_model=list[TaskOut])
def list_tasks(
    project_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[TaskOut]:
    query = db.query(Task)
    if project_id is not None:
        query = query.filter(Task.project_id == project_id)
    if status is not None:
        query = query.filter(Task.status == status)
    tasks = query.order_by(Task.id.desc()).all()
    project_files: dict[int, list[str]] = {}
    results: list[TaskOut] = []
    for task in tasks:
        if task.project_id not in project_files:
            project_files[task.project_id] = tracked_files(Path(task.project.repo_path))
        results.append(serialize_task(task, project_files[task.project_id]))
    return results


@router.post("", response_model=TaskOut, status_code=201)
def create_task(
    payload: TaskCreate,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> TaskOut:
    project = _get_project_or_default(db, payload.project_id)
    task = Task(
        project_id=project.id,
        source_message_id=payload.source_message_id.strip(),
        source_message=payload.source_message,
        title=payload.title.strip(),
        page=payload.page.strip(),
        change=payload.change.strip(),
        expected_result=payload.expected_result.strip(),
        status="draft",
        human_confirmed=False,
    )
    task.files = payload.files
    task.acceptance_checks = payload.acceptance_checks
    task.questions = payload.questions
    task.unresolved_critical_questions = payload.unresolved_critical_questions

    db.add(task)
    db.flush()

    log_audit(
        db,
        event_type="task_created",
        actor=x_actor,
        project_id=project.id,
        task_id=task.id,
        summary=f"Создана карточка задачи #{task.id} (черновик)",
        details={
            "source_message_id": task.source_message_id,
            "source_message": task.source_message,
            "title": task.title,
        },
    )
    db.commit()
    db.refresh(task)
    return serialize_task(task)


@router.post("/from-case-message", response_model=TaskOut, status_code=201)
def create_task_from_case_message(
    payload: TaskFromCaseMessage,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> TaskOut:
    project = _get_project_or_default(db, payload.project_id)
    messages = load_case_messages()
    matched = next((m for m in messages if m.get("id") == payload.message_id), None)
    if not matched:
        raise HTTPException(
            status_code=404,
            detail=f"Сообщение {payload.message_id!r} не найдено в messages.json",
        )

    if payload.autofill_draft:
        draft = build_draft_preset_for_case_message(matched)
    else:
        draft = {
            "source_message_id": matched.get("id", ""),
            "source_message": matched.get("message", ""),
            "title": "",
            "page": "",
            "files": matched.get("files_hint") or [],
            "change": "",
            "expected_result": "",
            "acceptance_checks": [],
            "questions": [],
            "unresolved_critical_questions": [],
        }

    task = Task(
        project_id=project.id,
        source_message_id=draft["source_message_id"],
        source_message=draft["source_message"],
        title=draft["title"],
        page=draft["page"],
        change=draft["change"],
        expected_result=draft["expected_result"],
        status="draft",
        human_confirmed=False,
    )
    task.files = draft["files"]
    task.acceptance_checks = draft["acceptance_checks"]
    task.questions = draft["questions"]
    task.unresolved_critical_questions = draft["unresolved_critical_questions"]

    db.add(task)
    db.flush()

    log_audit(
        db,
        event_type="task_created",
        actor=x_actor,
        project_id=project.id,
        task_id=task.id,
        summary=f"Создана карточка задачи #{task.id} из сообщения заказчика {task.source_message_id}",
        details={"message_id": task.source_message_id, "autofill_draft": payload.autofill_draft},
    )
    db.commit()
    db.refresh(task)
    return serialize_task(task)


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: int, db: Session = Depends(get_db)) -> TaskOut:
    task = _get_task_or_404(db, task_id)
    return serialize_task(task)


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(
    task_id: int,
    payload: TaskUpdate,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> TaskOut:
    task = _get_task_or_404(db, task_id)
    if task.status in ("in_progress", "accepted"):
        raise HTTPException(
            status_code=409,
            detail=f"Нельзя редактировать карточку в статусе {task.status!r}",
        )

    updated_fields: list[str] = []
    data = payload.model_dump(exclude_unset=True)
    # По ТЗ исходный текст обращения заказчика сохраняется без изменений
    if task.source_message:
        data.pop("source_message", None)
    for field_name, value in data.items():
        if isinstance(value, str):
            value = value.strip()
        setattr(task, field_name, value)
        updated_fields.append(field_name)

    if updated_fields and task.status in ("confirmed", "declined"):
        task.human_confirmed = False
        task.status = "draft"

    log_audit(
        db,
        event_type="task_updated",
        actor=x_actor,
        project_id=task.project_id,
        task_id=task.id,
        summary=f"Обновлены поля карточки задачи #{task.id}: {', '.join(updated_fields)}",
        details={"updated_fields": updated_fields, "status": task.status},
    )
    db.commit()
    db.refresh(task)
    return serialize_task(task)


@router.post("/{task_id}/clarify", response_model=TaskClarifyOut)
def clarify_task_with_agent(
    task_id: int,
    payload: TaskClarifyRequest | None = None,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> TaskClarifyOut:
    """Агент-уточнитель: разбирает свободный/расплывчатый запрос, задаёт 2–4 вопроса или заполняет карточку задачи."""
    req = payload or TaskClarifyRequest()
    task = _get_task_or_404(db, task_id)
    if task.status in ("in_progress", "accepted"):
        raise HTTPException(
            status_code=409,
            detail=f"Нельзя уточнять карточку в статусе {task.status!r}",
        )

    available_files = tracked_files(Path(task.project.repo_path))
    current_card = {
        "title": task.title,
        "page": task.page,
        "files": task.files,
        "change": task.change,
        "expected_result": task.expected_result,
        "acceptance_checks": task.acceptance_checks,
        "questions": task.questions,
        "unresolved_critical_questions": task.unresolved_critical_questions,
    }
    try:
        res = run_clarifier_agent(
            source_message=task.source_message,
            current_card=current_card,
            user_reply=req.message.strip(),
            requested_mode=req.mode,
            available_files=available_files,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Ошибка агента-уточнителя: {exc}") from exc

    card = res.card
    if card.get("title"):
        task.title = card["title"]
    if card.get("page"):
        task.page = card["page"]
    if card.get("files"):
        task.files = card["files"]
    if card.get("change"):
        task.change = card["change"]
    if card.get("expected_result"):
        task.expected_result = card["expected_result"]
    if card.get("acceptance_checks"):
        task.acceptance_checks = card["acceptance_checks"]
    task.questions = card.get("questions") or []
    task.unresolved_critical_questions = card.get("unresolved_critical_questions") or []

    if task.status in ("confirmed", "declined"):
        task.human_confirmed = False
        task.status = "draft"

    log_audit(
        db,
        event_type="task_clarified",
        actor=x_actor,
        project_id=task.project_id,
        task_id=task.id,
        summary=(
            f"Агент-уточнитель ({res.mode}) обработал задачу #{task.id}: "
            f"{'требуются уточнения' if res.needs_clarification else 'карточка готова к проверке'}"
        ),
        details={
            "mode": res.mode,
            "user_reply": req.message.strip(),
            "needs_clarification": res.needs_clarification,
            "questions": task.unresolved_critical_questions,
        },
    )
    db.commit()
    db.refresh(task)
    return TaskClarifyOut(
        task=serialize_task(task, available_files),
        assistant_reply=res.assistant_reply,
        needs_clarification=res.needs_clarification,
        questions=task.unresolved_critical_questions,
        mode=res.mode,
    )


@router.post("/{task_id}/confirm", response_model=TaskOut)
def confirm_task_card(
    task_id: int,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> TaskOut:
    task = _get_task_or_404(db, task_id)
    if task.status not in ("draft", "confirmed", "rejected"):
        raise HTTPException(
            status_code=409,
            detail=f"Подтверждение карточки недоступно из статуса {task.status!r}",
        )

    missing, reasons = evaluate_card_completeness(task)
    if reasons:
        log_audit(
            db,
            event_type="handover_blocked",
            actor=x_actor,
            project_id=task.project_id,
            task_id=task.id,
            summary=f"Подтверждение карточки #{task.id} заблокировано правилом handover_rule",
            details={"missing_required_fields": missing, "reasons": reasons},
        )
        db.commit()
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Карточка задачи не прошла проверку handover_rule. Заполните обязательные поля и закройте критические вопросы.",
                "missing_required_fields": missing,
                "blocking_reasons": reasons,
            },
        )

    task.human_confirmed = True
    if task.status == "draft":
        task.status = "confirmed"

    log_audit(
        db,
        event_type="task_confirmed",
        actor=x_actor,
        project_id=task.project_id,
        task_id=task.id,
        summary=f"Человек подтвердил карточку задачи #{task.id} — передача ИИ-агенту разрешена",
        details={"title": task.title, "files": task.files},
    )
    db.commit()
    db.refresh(task)
    return serialize_task(task)


@router.post("/{task_id}/unconfirm", response_model=TaskOut)
def unconfirm_task_card(
    task_id: int,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> TaskOut:
    task = _get_task_or_404(db, task_id)
    if task.status == "accepted":
        raise HTTPException(status_code=409, detail="Принятую задачу нельзя вернуть в черновик без отката")
    task.human_confirmed = False
    task.status = "draft"
    log_audit(
        db,
        event_type="task_unconfirmed",
        actor=x_actor,
        project_id=task.project_id,
        task_id=task.id,
        summary=f"Подтверждение снято: задача #{task.id} возвращена в черновик (draft)",
    )
    db.commit()
    db.refresh(task)
    return serialize_task(task)


@router.post("/{task_id}/decline", response_model=TaskOut)
def decline_task(
    task_id: int,
    payload: TaskDeclineRequest,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> TaskOut:
    task = _get_task_or_404(db, task_id)
    if task.status == "accepted":
        raise HTTPException(status_code=409, detail="Задача уже принята — используйте откат (rollback)")
    if task.status not in ("draft", "confirmed", "review", "rejected"):
        raise HTTPException(status_code=409, detail="Задачу в этом статусе нельзя отменить.")

    reason = payload.reason.strip()
    if not 3 <= len(reason) <= 1500:
        raise HTTPException(status_code=409, detail="Укажите причину отмены от 3 до 1500 символов.")
    details = {"reason": reason}
    if task.status == "review":
        attempt = next((item for item in reversed(task.attempts) if item.decision == "pending"), None)
        if attempt:
            attempt.decision = "rejected"
            attempt.comment = reason
            attempt.decided_at = datetime.now(timezone.utc)
            details["attempt_id"] = attempt.id
            details["attempt_number"] = attempt.number
    task.status = "declined"
    task.human_confirmed = False
    task.decline_reason = reason

    log_audit(
        db,
        event_type="task_declined",
        actor=x_actor,
        project_id=task.project_id,
        task_id=task.id,
        summary=f"Задача #{task.id} забракована модератором. Причина — {reason}",
        details=details,
    )
    db.commit()
    db.refresh(task)
    return serialize_task(task)


@router.post("/{task_id}/run", response_model=TaskOut)
def run_agent_for_task(
    task_id: int,
    payload: RunAgentRequest | None = None,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> TaskOut:
    return execute_attempt(task_id, payload, x_actor, db, run_agent)


def execute_attempt(task_id, payload, x_actor, db, generate) -> TaskOut:
    req = payload or RunAgentRequest()
    task = _get_task_or_404(db, task_id)

    can_run, missing, reasons = evaluate_handover(task)
    if not can_run:
        log_audit(
            db,
            event_type="handover_blocked",
            actor=x_actor,
            project_id=task.project_id,
            task_id=task.id,
            summary=f"Попытка запуска ИИ-агента для задачи #{task.id} заблокирована (handover_rule)",
            details={"missing_required_fields": missing, "reasons": reasons},
        )
        db.commit()
        raise HTTPException(
            status_code=400,
            detail={
                "message": "Запуск агента запрещён правилом handover_rule.",
                "missing_required_fields": missing,
                "blocking_reasons": reasons,
            },
        )

    attempt_no = len(task.attempts) + 1
    previous_rejected: dict[str, Any] | None = None
    last = next((a for a in reversed(task.attempts) if a.decision == "rejected"), None)
    if last:
        previous_rejected = {
            "number": last.number,
            "comment": last.comment,
            "diff": last.diff,
            "changed_files": last.changed_files,
        }

    task.status = "in_progress"
    log_audit(
        db,
        event_type="agent_run_started",
        actor=x_actor,
        project_id=task.project_id,
        task_id=task.id,
        summary=f"Запущена попытка #{attempt_no} ИИ-агента по задаче #{task.id}",
        details={"attempt_number": attempt_no, "requested_mode": req.mode},
    )
    db.commit()

    task_payload = {
        "source_message_id": task.source_message_id,
        "source_message": task.source_message,
        "title": task.title,
        "page": task.page,
        "files": task.files,
        "change": task.change,
        "expected_result": task.expected_result,
        "acceptance_checks": task.acceptance_checks,
    }

    try:
        result = generate(
            project_slug=task.project.slug,
            task_id=task.id,
            task_payload=task_payload,
            previous_attempt=previous_rejected,
            requested_mode=req.mode,
            manual_files=[m.model_dump() for m in req.manual_files] if req.manual_files else None,
            manual_summary=req.manual_summary,
        )
    except SandboxError as exc:
        task.status = "rejected" if previous_rejected else "confirmed"
        log_audit(
            db,
            event_type="sandbox_violation",
            actor="ai_agent",
            project_id=task.project_id,
            task_id=task.id,
            summary=f"Защита GitSandbox заблокировала ответ агента: {exc}",
            details={"error": str(exc), "status": exc.status},
        )
        db.commit()
        http_code = 422 if exc.status == 400 else exc.status
        raise HTTPException(status_code=http_code, detail=f"Нарушение правил песочницы: {exc}") from exc
    except Exception as exc:
        task.status = "rejected" if previous_rejected else "confirmed"
        log_audit(
            db,
            event_type="agent_run_failed",
            actor="ai_agent",
            project_id=task.project_id,
            task_id=task.id,
            summary=f"Ошибка при выполнении попытки #{attempt_no}: {exc}",
            details={"error": str(exc)},
        )
        db.commit()
        raise HTTPException(status_code=502, detail=f"Ошибка вызова агента: {exc}") from exc

    attempt = Attempt(
        task_id=task.id,
        number=attempt_no,
        mode=result.mode,
        prompt_used=result.prompt_used,
        summary=result.summary,
        diff=result.diff,
        staging_name=result.stage_id,
        staging_path=result.preview_url or "",
        decision="pending",
    )
    attempt.changed_files = result.changed_files
    attempt.file_diffs = result.file_diffs
    attempt.warnings = result.warnings

    db.add(attempt)
    task.status = "review"
    db.flush()

    log_audit(
        db,
        event_type="agent_run_completed",
        actor="ai_agent",
        project_id=task.project_id,
        task_id=task.id,
        summary=(
            f"Попытка #{attempt_no} готова к проверке (режим: {result.mode}, "
            f"stage_id: {result.stage_id}, изменено файлов: {len(result.changed_files)})"
        ),
        details={
            "attempt_id": attempt.id,
            "attempt_number": attempt_no,
            "stage_id": result.stage_id,
            "mode": result.mode,
            "changed_files": result.changed_files,
            "warnings": result.warnings,
            "summary": result.summary,
        },
    )
    db.commit()
    db.refresh(task)
    return serialize_task(task)


@router.post("/{task_id}/attempts/{attempt_id}/accept", response_model=TaskOut)
def accept_attempt(
    task_id: int,
    attempt_id: int,
    payload: AttemptAcceptRequest | None = None,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> TaskOut:
    req = payload or AttemptAcceptRequest()
    db.execute(text("BEGIN IMMEDIATE"))
    task = _get_task_or_404(db, task_id)
    attempt = (
        db.query(Attempt)
        .filter(Attempt.id == attempt_id, Attempt.task_id == task.id)
        .first()
    )
    if not attempt:
        raise HTTPException(status_code=404, detail="Попытка не найдена")
    if task.status != "review" or attempt.decision != "pending":
        raise HTTPException(
            status_code=409,
            detail="Принять можно только активную попытку в статусе review / pending",
        )

    try:
        commit_hash = apply_attempt(
            project_slug=task.project.slug,
            stage_id=attempt.staging_name,
            task_id=task.id,
        )
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc

    now = datetime.now(timezone.utc)
    attempt.decision = "accepted"
    attempt.comment = req.comment.strip()
    attempt.commit_hash = commit_hash
    attempt.decided_at = now

    task.status = "accepted"
    task.active_commit_hash = commit_hash
    task.rollback_commit_hash = ""
    task.rollback_staging_name = ""

    log_audit(
        db,
        event_type="attempt_accepted",
        actor=x_actor,
        project_id=task.project_id,
        task_id=task.id,
        summary=f"Правка по задаче #{task.id} (попытка #{attempt.number}) ПРИНЯТА человеком и записана в Git ({commit_hash[:7]})",
        details={
            "attempt_id": attempt.id,
            "attempt_number": attempt.number,
            "stage_id": attempt.staging_name,
            "commit_hash": commit_hash,
            "changed_files": attempt.changed_files,
            "comment": attempt.comment,
        },
    )
    db.commit()
    db.refresh(task)
    return serialize_task(task)


@router.post("/{task_id}/attempts/{attempt_id}/reject", response_model=TaskOut)
def reject_attempt(
    task_id: int,
    attempt_id: int,
    payload: AttemptRejectRequest,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> TaskOut:
    task = _get_task_or_404(db, task_id)
    attempt = (
        db.query(Attempt)
        .filter(Attempt.id == attempt_id, Attempt.task_id == task.id)
        .first()
    )
    if not attempt:
        raise HTTPException(status_code=404, detail="Попытка не найдена")
    if task.status != "review" or attempt.decision != "pending":
        raise HTTPException(
            status_code=409,
            detail="Отклонить можно только активную попытку в статусе review / pending",
        )

    attempt.decision = "rejected"
    attempt.comment = payload.comment.strip()
    attempt.decided_at = datetime.now(timezone.utc)
    task.status = "rejected"

    log_audit(
        db,
        event_type="attempt_rejected",
        actor=x_actor,
        project_id=task.project_id,
        task_id=task.id,
        summary=f"Попытка #{attempt.number} по задаче #{task.id} ОТКЛОНЕНА на доработку: «{attempt.comment}»",
        details={
            "attempt_id": attempt.id,
            "attempt_number": attempt.number,
            "comment": attempt.comment,
        },
    )
    db.commit()
    db.refresh(task)
    return serialize_task(task)


def _reversal_target(task: Task, undo: bool) -> str:
    if undo:
        if task.status != "rolled_back" or not task.rollback_commit_hash:
            raise HTTPException(status_code=409, detail="Отменить можно только подтверждённый откат.")
        return task.rollback_commit_hash
    if task.status != "accepted" or not task.active_commit_hash:
        raise HTTPException(status_code=409, detail="Откат доступен только для принятой правки.")
    return task.active_commit_hash


@router.post("/{task_id}/rollback/undo/preview", response_model=RollbackPreviewOut)
def preview_undo_rollback(
    task_id: int,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> RollbackPreviewOut:
    return _preview_reversal(db, task_id, x_actor, undo=True)


@router.post("/{task_id}/rollback/preview", response_model=RollbackPreviewOut)
def preview_task_rollback(
    task_id: int,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> RollbackPreviewOut:
    return _preview_reversal(db, task_id, x_actor, undo=False)


def _preview_reversal(db: Session, task_id: int, actor: str, *, undo: bool) -> RollbackPreviewOut:
    db.execute(text("BEGIN IMMEDIATE"))
    task = _get_task_or_404(db, task_id)
    target = _reversal_target(task, undo)

    entry_html = resolve_sandbox_page(task.page, task.files, tracked_files(Path(task.project.repo_path)))
    try:
        preview = preview_rollback(
            project_slug=task.project.slug,
            task_id=task.id,
            commit_hash=target,
            page=entry_html,
            undo=undo,
        )
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc

    task.rollback_staging_name = preview.stage_id
    action = "отмены отката" if undo else "отката"

    log_audit(
        db,
        event_type="rollback_undo_previewed" if undo else "rollback_previewed",
        actor=actor,
        project_id=task.project_id,
        task_id=task.id,
        summary=(
            f"Сформирован предпросмотр {action} задачи #{task.id} "
            f"(stage_id: {preview.stage_id}, конфликты: {'да' if preview.has_conflicts else 'нет'})"
        ),
        details={
            "stage_id": preview.stage_id,
            "target_commit_hash": target,
            "can_rollback_cleanly": preview.can_rollback_cleanly,
            "has_conflicts": preview.has_conflicts,
            "conflict_files": preview.conflict_files,
            "conflict_details": preview.conflict_details,
            "rollback_preview_url": preview.preview_url,
        },
    )
    db.commit()

    return RollbackPreviewOut(
        task_id=task.id,
        stage_id=preview.stage_id,
        target_commit_hash=target,
        can_rollback_cleanly=preview.can_rollback_cleanly,
        has_conflicts=preview.has_conflicts,
        conflict_files=preview.conflict_files,
        conflict_details=preview.conflict_details,
        changed_files=preview.changed_files,
        diff=preview.diff,
        file_diffs=[FileDiffItem(**fd) for fd in preview.file_diffs],
        rollback_preview_url=preview.preview_url,
        live_preview_url=f"/preview/live/{task.project.slug}/{quote(entry_html)}",
    )


@router.post("/{task_id}/rollback/undo/confirm", response_model=TaskOut)
def confirm_undo_rollback(
    task_id: int,
    payload: RollbackConfirmRequest,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> TaskOut:
    if not payload.stage_id:
        raise HTTPException(status_code=400, detail="Укажите stage_id предпросмотра отмены отката.")
    return _confirm_reversal(db, task_id, x_actor, payload, undo=True)


@router.post("/{task_id}/rollback/confirm", response_model=TaskOut)
def confirm_task_rollback(
    task_id: int,
    payload: RollbackConfirmRequest | None = None,
    x_actor: str = Header(default="operator"),
    db: Session = Depends(get_db),
) -> TaskOut:
    return _confirm_reversal(db, task_id, x_actor, payload or RollbackConfirmRequest(), undo=False)


def _confirm_reversal(
    db: Session, task_id: int, actor: str, req: RollbackConfirmRequest, *, undo: bool,
) -> TaskOut:
    db.execute(text("BEGIN IMMEDIATE"))
    task = _get_task_or_404(db, task_id)
    target = _reversal_target(task, undo)
    raw_stage_id = (req.stage_id or "").strip()
    if not undo and raw_stage_id.lower() == "string":
        raw_stage_id = ""
    stage_id = raw_stage_id or task.rollback_staging_name or ""
    if not stage_id:
        raise HTTPException(
            status_code=400,
            detail="Сначала сформируйте предпросмотр.",
        )
    if stage_id != task.rollback_staging_name:
        raise HTTPException(status_code=409, detail="Нужен последний предпросмотр этой задачи.")

    try:
        revert_hash = confirm_rollback(
            project_slug=task.project.slug,
            stage_id=stage_id,
            task_id=task.id,
            target=target,
            undo=undo,
        )
    except SandboxError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc

    task.rollback_staging_name = ""
    if undo:
        task.status = "accepted"
        task.active_commit_hash = revert_hash
        task.rollback_commit_hash = ""
        label = "Откат отменён"
    else:
        task.status = "rolled_back"
        task.rollback_commit_hash = revert_hash
        label = "Откачено"

    log_audit(
        db,
        event_type="task_rollback_undone" if undo else "task_rolled_back",
        actor=actor,
        project_id=task.project_id,
        task_id=task.id,
        summary=f"{label} по задаче #{task.id}. Коммит {revert_hash[:7]} отменяет {target[:7]}.",
        details={
            "stage_id": stage_id,
            "reverted_commit": target,
            "commit_hash": revert_hash,
            "revert_commit_hash": revert_hash,
            "comment": req.comment.strip(),
        },
    )
    db.commit()
    db.refresh(task)
    return serialize_task(task)


@router.get("/{task_id}/audit", response_model=list[AuditLogOut])
def get_task_audit_journal(
    task_id: int,
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    _get_task_or_404(db, task_id)
    logs = (
        db.query(AuditLog)
        .filter(AuditLog.task_id == task_id)
        .order_by(AuditLog.id.asc())
        .all()
    )
    return [serialize_audit(entry) for entry in logs]


@router.get("/{task_id}/client-report")
def get_client_report(task_id: int, db: Session = Depends(get_db)) -> dict[str, Any]:
    task = _get_task_or_404(db, task_id)
    status_labels = {
        "draft": "На уточнении (формируется карточка задачи)",
        "confirmed": "Согласовано, ожидает запуска ИИ-агента",
        "in_progress": "В работе у ИИ-агента",
        "review": "На проверке у специалиста",
        "accepted": "Выполнено и применено на сайте",
        "rejected": "Возвращено ИИ-агенту на доработку",
        "rolled_back": "Изменение отменено (выполнен откат к прежней версии)",
        "declined": "Задача отменена модератором",
    }
    report_lines = [
        f"Запрос заказчика: «{task.source_message}»",
        f"Текущий статус: {status_labels.get(task.status, task.status)}",
    ]
    if task.unresolved_critical_questions:
        report_lines.append("Требуются уточнения от заказчика:")
        for q in task.unresolved_critical_questions:
            report_lines.append(f"  - {q}")
    if task.status == "declined" and task.decline_reason:
        report_lines.append(f"Причина отказа: {task.decline_reason}")
    if task.status == "accepted" and task.attempts:
        accepted_att = next((a for a in reversed(task.attempts) if a.decision == "accepted"), None)
        if accepted_att:
            report_lines.append(f"Что изменено: {accepted_att.summary}")
            report_lines.append(f"Затронутые файлы: {', '.join(accepted_att.changed_files)}")
            report_lines.append(f"Версия в Git: {task.active_commit_hash[:7]}")

    return {
        "task_id": task.id,
        "status": task.status,
        "report_text": "\n".join(report_lines),
    }
