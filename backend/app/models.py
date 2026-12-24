from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    repo_path: Mapped[str] = mapped_column(Text, nullable=False)
    original_path: Mapped[str] = mapped_column(Text, default="", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    tasks: Mapped[list["Task"]] = relationship(
        "Task", back_populates="project", cascade="all, delete-orphan"
    )


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True, nullable=False)

    # Fields matching task_template.json 1-to-1
    source_message_id: Mapped[str] = mapped_column(String(50), default="", nullable=False)
    source_message: Mapped[str] = mapped_column(Text, default="", nullable=False)
    title: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    page: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    files_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    change: Mapped[str] = mapped_column(Text, default="", nullable=False)
    expected_result: Mapped[str] = mapped_column(Text, default="", nullable=False)
    acceptance_checks_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    questions_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    unresolved_critical_questions_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)

    status: Mapped[str] = mapped_column(String(50), default="draft", index=True, nullable=False)
    human_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Extra operational metadata
    decline_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    active_commit_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    rollback_commit_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    rollback_staging_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    project: Mapped["Project"] = relationship("Project", back_populates="tasks")
    attempts: Mapped[list["Attempt"]] = relationship(
        "Attempt",
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="Attempt.number",
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog",
        back_populates="task",
        cascade="all, delete-orphan",
        order_by="AuditLog.id",
    )
    archive_entry: Mapped["ArchivedChat | None"] = relationship(cascade="all, delete-orphan")

    @property
    def files(self) -> list[str]:
        return json.loads(self.files_json or "[]")

    @files.setter
    def files(self, value: list[str]) -> None:
        self.files_json = json.dumps(value or [], ensure_ascii=False)

    @property
    def acceptance_checks(self) -> list[str]:
        return json.loads(self.acceptance_checks_json or "[]")

    @acceptance_checks.setter
    def acceptance_checks(self, value: list[str]) -> None:
        self.acceptance_checks_json = json.dumps(value or [], ensure_ascii=False)

    @property
    def questions(self) -> list[str]:
        return json.loads(self.questions_json or "[]")

    @questions.setter
    def questions(self, value: list[str]) -> None:
        self.questions_json = json.dumps(value or [], ensure_ascii=False)

    @property
    def unresolved_critical_questions(self) -> list[str]:
        return json.loads(self.unresolved_critical_questions_json or "[]")

    @unresolved_critical_questions.setter
    def unresolved_critical_questions(self, value: list[str]) -> None:
        self.unresolved_critical_questions_json = json.dumps(value or [], ensure_ascii=False)


class ArchivedChat(Base):
    __tablename__ = "archived_chats"

    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), primary_key=True)


class Attempt(Base):
    __tablename__ = "attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True, nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)

    mode: Mapped[str] = mapped_column(String(32), default="mock", nullable=False)
    prompt_used: Mapped[str] = mapped_column(Text, default="", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    changed_files_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    diff: Mapped[str] = mapped_column(Text, default="", nullable=False)
    file_diffs_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    warnings_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)

    staging_name: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    staging_path: Mapped[str] = mapped_column(Text, default="", nullable=False)

    decision: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    comment: Mapped[str] = mapped_column(Text, default="", nullable=False)
    commit_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    task: Mapped["Task"] = relationship("Task", back_populates="attempts")

    @property
    def changed_files(self) -> list[str]:
        return json.loads(self.changed_files_json or "[]")

    @changed_files.setter
    def changed_files(self, value: list[str]) -> None:
        self.changed_files_json = json.dumps(value or [], ensure_ascii=False)

    @property
    def file_diffs(self) -> list[dict[str, Any]]:
        return json.loads(self.file_diffs_json or "[]")

    @file_diffs.setter
    def file_diffs(self, value: list[dict[str, Any]]) -> None:
        self.file_diffs_json = json.dumps(value or [], ensure_ascii=False)

    @property
    def warnings(self) -> list[str]:
        return json.loads(self.warnings_json or "[]")

    @warnings.setter
    def warnings(self, value: list[str]) -> None:
        self.warnings_json = json.dumps(value or [], ensure_ascii=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.id"), index=True, nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    actor: Mapped[str] = mapped_column(String(100), default="operator", nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    details_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    task: Mapped["Task | None"] = relationship("Task", back_populates="audit_logs")

    @property
    def details(self) -> dict[str, Any]:
        return json.loads(self.details_json or "{}")

    @details.setter
    def details(self, value: dict[str, Any]) -> None:
        self.details_json = json.dumps(value or {}, ensure_ascii=False)
