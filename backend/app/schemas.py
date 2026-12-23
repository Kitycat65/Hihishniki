from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field

TaskStatus = Literal[
    "draft",
    "confirmed",
    "in_progress",
    "review",
    "accepted",
    "rejected",
    "rolled_back",
    "declined",
]


class ProjectCreate(BaseModel):
    slug: str = Field(..., min_length=2, max_length=64, pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")
    name: str = Field(..., min_length=1, max_length=255)
    description: str = ""
    clone_from_default: bool = True


class ProjectOut(BaseModel):
    id: int
    slug: str
    name: str
    description: str
    files: list[str]
    head_commit: str
    live_preview_url: str
    created_at: datetime


class RejectionReason(BaseModel):
    reason: str
    count: int


class ProjectStats(BaseModel):
    project_slug: str
    total_tasks: int
    first_try: int
    average_attempts: float | None
    awaiting_answers: int
    accepted: int
    rejected: int
    rolled_back: int
    top_rejection_reasons: list[RejectionReason]


class FileDiffItem(BaseModel):
    path: str
    before: str
    after: str
    diff: str
    lines_added: int = 0
    lines_removed: int = 0


class AttemptOut(BaseModel):
    id: int
    number: int
    stage_id: str = ""
    mode: str
    summary: str
    changed_files: list[str]
    diff: str
    file_diffs: list[FileDiffItem]
    warnings: list[str]
    decision: str
    comment: str
    commit_hash: str
    staging_preview_url: str | None
    created_at: datetime
    decided_at: datetime | None


class HandoverCheckOut(BaseModel):
    can_run_agent: bool
    missing_required_fields: list[str]
    blocking_reasons: list[str]


class TaskCreate(BaseModel):
    project_id: int | None = None
    source_message_id: str = ""
    source_message: str = Field(..., min_length=1)
    title: str = ""
    page: str = ""
    files: list[str] = Field(default_factory=list)
    change: str = ""
    expected_result: str = ""
    acceptance_checks: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)
    unresolved_critical_questions: list[str] = Field(default_factory=list)


class TaskFromCaseMessage(BaseModel):
    project_id: int | None = None
    message_id: str = Field(..., description="ID из messages.json, например T1..T8")
    autofill_draft: bool = True


class TaskUpdate(BaseModel):
    source_message_id: str | None = None
    source_message: str | None = None
    title: str | None = None
    page: str | None = None
    files: list[str] | None = None
    change: str | None = None
    expected_result: str | None = None
    acceptance_checks: list[str] | None = None
    questions: list[str] | None = None
    unresolved_critical_questions: list[str] | None = None


class TaskDeclineRequest(BaseModel):
    reason: str = Field(..., min_length=3, description="Причина отказа от выполнения задачи")


class ManualFilePatch(BaseModel):
    path: str
    content: str


class RunAgentRequest(BaseModel):
    mode: Literal["auto", "llm", "mock", "manual"] = "auto"
    manual_files: list[ManualFilePatch] | None = None
    manual_summary: str = ""


class AttemptAcceptRequest(BaseModel):
    comment: str = ""


class AttemptRejectRequest(BaseModel):
    comment: str = Field(
        ...,
        min_length=3,
        description="Обязательный комментарий ревьюера для доработки агентом",
    )


class RollbackPreviewOut(BaseModel):
    task_id: int
    stage_id: str
    target_commit_hash: str
    can_rollback_cleanly: bool
    has_conflicts: bool
    conflict_files: list[str]
    conflict_details: str
    changed_files: list[str]
    diff: str
    file_diffs: list[FileDiffItem]
    rollback_preview_url: str | None
    live_preview_url: str


class RollbackConfirmRequest(BaseModel):
    stage_id: str | None = Field(
        default=None,
        description="ID предпросмотра отката (если не передан, берётся последний подготовленный для задачи)",
    )
    comment: str = ""


class AuditLogOut(BaseModel):
    id: int
    project_id: int | None
    task_id: int | None
    event_type: str
    actor: str
    summary: str
    details: dict[str, Any]
    created_at: datetime


class TaskOut(BaseModel):
    id: int
    project_id: int
    project_slug: str
    source_message_id: str
    source_message: str
    title: str
    page: str
    files: list[str]
    change: str
    expected_result: str
    acceptance_checks: list[str]
    questions: list[str]
    unresolved_critical_questions: list[str]
    status: str
    human_confirmed: bool
    decline_reason: str
    active_commit_hash: str
    rollback_commit_hash: str
    rollback_stage_id: str
    live_preview_url: str
    latest_staging_preview_url: str | None
    handover_check: HandoverCheckOut
    attempts: list[AttemptOut]
    created_at: datetime
    updated_at: datetime


class TaskClarifyRequest(BaseModel):
    message: str = Field(
        default="",
        description="Ответ пользователя на уточняющие вопросы или дополнительное сообщение в свободном режиме (пусто — первичный разбор source_message)",
    )
    mode: Literal["auto", "llm", "mock"] = "auto"


class TaskClarifyOut(BaseModel):
    task: TaskOut
    assistant_reply: str
    needs_clarification: bool
    questions: list[str]
    mode: str
