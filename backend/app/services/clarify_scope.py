"""Возврат запрещённых заявок на уточнение и двусторонняя связь в журнале."""
from __future__ import annotations

import hashlib
import re
from typing import Any, Callable

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session, object_session

from agent.cards import (
    Blocked,
    COMMAND_PATTERN,
    DELETE_PATTERN,
    PUBLISH_PATTERN,
    forbidden,
)
from app.models import Task
from app.services.fsm import log_audit
from app.services.journal import utc

_DELETE_RE = re.compile(DELETE_PATTERN, re.I)
_PUBLISH_RE = re.compile(PUBLISH_PATTERN, re.I)
_COMMAND_RE = re.compile(COMMAND_PATTERN, re.I)
_USER_DB_RE = re.compile(r"баз[ауыео]\w*\s+пользовател\w*|пользовател\w*\s+баз\w*", re.I)
_ALLOWED_HINT_RE = re.compile(
    r"\b(?:поменя\w*|замен\w*|измен\w*|обнов\w*|добав\w*|исправ\w*|сдела\w*|переимену\w*|"
    r"подпис\w*|кнопк\w*|цвет\w*|фон\w*|текст\w*|заголов\w*|фильтр\w*|опечатк\w*|год\w*|подвал\w*|таблиц\w*)\b",
    re.I,
)


class ScopeClarifyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(default="", max_length=4000)
    request_token: str = Field(default="", max_length=128)


def analyze_forbidden(text: str) -> dict[str, Any] | None:
    """Возвращает конкретную причину ограничения и один вопрос о допустимой цели."""
    if not forbidden(text or ""):
        return None

    categories: list[str] = []
    reasons: list[str] = []
    if _DELETE_RE.search(text):
        categories.append("delete")
        reasons.append("удаление страниц, файлов и очистка разделов запрещены правилами безопасности")
    if _USER_DB_RE.search(text):
        categories.append("user_db")
        reasons.append("базы пользователей у учебного статического сайта нет")
    if _PUBLISH_RE.search(text):
        categories.append("publish")
        reasons.append("прямая публикация и деплой сайта недоступны — правки проверяются и применяются только в локальной копии")
    if _COMMAND_RE.search(text):
        categories.append("command")
        reasons.append("выполнение и запуск команд на сервере запрещены ограничениями песочницы")

    if not reasons:
        reasons.append("запрос выходит за границы допустимых правок статического сайта")

    # Проверяем, содержит ли запрос помимо запрещённой части ещё и разрешённую просьбу
    stripped_forbidden = _USER_DB_RE.sub(
        " ", _COMMAND_RE.sub(" ", _PUBLISH_RE.sub(" ", _DELETE_RE.sub(" ", text)))
    )
    has_other_clause = bool(re.search(r"[,;.\n]|\b(?:и|а\s+также|плюс|ещ[её])\b", text, re.I))
    mixed = bool(has_other_clause and _ALLOWED_HINT_RE.search(stripped_forbidden))

    reason_text = "Запрос заблокирован: " + "; ".join(reasons) + "."
    if mixed:
        reason_text += (
            " В обращении есть и другая часть, но она не выполняется молча — "
            "сформулируйте допустимую правку отдельно без запрещённых действий."
        )

    if set(categories) == {"delete", "user_db"}:
        question = "Что именно нужно изменить на существующей странице сайта (без удаления страниц, файлов и работы с базой пользователей)?"
    elif "delete" in categories and len(categories) == 1:
        question = "Что именно нужно изменить на существующей странице сайта (без удаления страниц и файлов)?"
    elif "publish" in categories and len(categories) == 1:
        question = "Какую правку на странице сайта нужно подготовить и проверить в локальной копии без публикации?"
    elif "command" in categories and len(categories) == 1:
        question = "Какое изменение текста, оформления или блока на странице сайта нужно внести вместо выполнения команд?"
    else:
        question = "Какую одну допустимую правку на существующей странице сайта нужно внести (без удаления, команд и публикации)?"

    return {
        "categories": categories,
        "mixed": mixed,
        "reason": reason_text,
        "question": question,
    }


def _digest_text(text: str) -> str:
    return hashlib.sha256(" ".join(text.strip().split()).casefold().encode("utf-8")).hexdigest()[:24]


def scope_info(task: Task) -> dict[str, Any]:
    """Собирает состояние возврата запрещённой заявки и двусторонние связи из журнала."""
    analysis = analyze_forbidden(task.source_message)
    returned_entry = next(
        (e for e in reversed(task.audit_logs) if e.event_type == "scope_return_requested"),
        None,
    )
    from_entry = next(
        (e for e in task.audit_logs if e.event_type == "scope_clarified_from"),
        None,
    )
    to_entries = [e for e in task.audit_logs if e.event_type == "scope_clarified_to"]

    db = object_session(task)
    linked_ids = [
        int(e.details["linked_task_id"])
        for e in to_entries
        if isinstance(e.details, dict) and e.details.get("linked_task_id") is not None
    ]
    if from_entry and isinstance(from_entry.details, dict) and from_entry.details.get("linked_task_id") is not None:
        linked_ids.append(int(from_entry.details["linked_task_id"]))

    linked_map: dict[int, Task] = {}
    if db is not None and linked_ids:
        rows = db.query(Task).filter(Task.id.in_(set(linked_ids))).all()
        linked_map = {row.id: row for row in rows}

    clarified_from = None
    if from_entry and isinstance(from_entry.details, dict) and from_entry.details.get("linked_task_id") is not None:
        parent_id = int(from_entry.details["linked_task_id"])
        parent = linked_map.get(parent_id)
        clarified_from = {
            "id": parent_id,
            "title": (parent.title or parent.source_message[:80]) if parent else from_entry.details.get("linked_title", f"Заявка №{parent_id}"),
            "status": parent.status if parent else "draft",
        }

    clarified_tasks: list[dict[str, Any]] = []
    seen_children: set[int] = set()
    for entry in to_entries:
        if not isinstance(entry.details, dict) or entry.details.get("linked_task_id") is None:
            continue
        cid = int(entry.details["linked_task_id"])
        if cid in seen_children:
            continue
        seen_children.add(cid)
        child = linked_map.get(cid)
        clarified_tasks.append(
            {
                "id": cid,
                "title": (child.title or child.source_message[:80]) if child else entry.details.get("linked_title", f"Заявка №{cid}"),
                "status": child.status if child else "draft",
                "forbidden": forbidden(child.source_message) if child else False,
                "created_at": utc(child.created_at) if child else utc(entry.created_at),
            }
        )

    return {
        "forbidden_reason": analysis["reason"] if analysis else "",
        "forbidden_question": analysis["question"] if analysis else "",
        "categories": analysis["categories"] if analysis else [],
        "mixed_request": analysis["mixed"] if analysis else False,
        "returned": returned_entry is not None,
        "returned_at": utc(returned_entry.created_at) if returned_entry else None,
        "clarified_from": clarified_from,
        "clarified_tasks": clarified_tasks,
    }


def mark_returned_for_clarification(db: Session, task: Task) -> dict[str, Any]:
    """Фиксирует возврат запрещённой заявки на уточнение (идемпотентно)."""
    analysis = analyze_forbidden(task.source_message)
    if not analysis:
        raise Blocked("Возврат по ограничениям доступен только для запрещённой заявки.")
    if task.status != "draft":
        raise Blocked("Заявка уже закрыта. Вернуть на уточнение можно только открытую запрещённую заявку.")

    already_returned = any(e.event_type == "scope_return_requested" for e in task.audit_logs)
    if not already_returned:
        log_audit(
            db,
            event_type="scope_return_requested",
            actor="operator",
            project_id=task.project_id,
            task_id=task.id,
            summary="Запрещённая заявка возвращена на уточнение границ правки.",
            details={
                "reason": analysis["reason"],
                "question": analysis["question"],
                "categories": analysis["categories"],
                "mixed": analysis["mixed"],
            },
        )
        db.commit()
        db.refresh(task)
    return scope_info(task)


def create_clarified_task(
    db: Session,
    old_task: Task,
    body: ScopeClarifyInput,
    create_draft_fn: Callable[[Session, str, int, str], Task],
) -> tuple[Task, bool]:
    """Создаёт новую отдельную заявку по уточнённой формулировке человека и связывает её в журнале."""
    analysis = analyze_forbidden(old_task.source_message)
    if not analysis:
        raise Blocked("Уточнённую заявку можно создать только от запрещённого обращения.")
    if old_task.status != "draft":
        raise Blocked("Исходная заявка уже отклонена или закрыта.")

    new_text = body.text.strip()
    if not new_text:
        raise Blocked("Введите новую допустимую формулировку заявки.")

    token = body.request_token.strip()
    digest = _digest_text(new_text)

    # Защита от двойного клика: по request_token или по совпадению текста уже созданной дочерней заявки
    for entry in reversed(old_task.audit_logs):
        if entry.event_type != "scope_clarified_to" or not isinstance(entry.details, dict):
            continue
        same_token = bool(token and entry.details.get("request_token") == token)
        same_digest = entry.details.get("text_digest") == digest
        if same_token or same_digest:
            existing_id = entry.details.get("linked_task_id")
            if existing_id is not None:
                existing = db.get(Task, int(existing_id))
                if existing is not None:
                    return existing, True

    # Убедимся, что факт возврата на уточнение зафиксирован в журнале
    if not any(e.event_type == "scope_return_requested" for e in old_task.audit_logs):
        log_audit(
            db,
            event_type="scope_return_requested",
            actor="operator",
            project_id=old_task.project_id,
            task_id=old_task.id,
            summary="Запрещённая заявка возвращена на уточнение границ правки.",
            details={
                "reason": analysis["reason"],
                "question": analysis["question"],
                "categories": analysis["categories"],
                "mixed": analysis["mixed"],
            },
        )

    # Определяем исходный режим (free/strict) старой заявки и проводим новый текст через обычное создание черновика
    req_event = next((e.details for e in old_task.audit_logs if e.event_type == "request_mode"), {})
    mode = req_event.get("mode", "strict")
    if mode not in ("free", "strict"):
        mode = "strict"

    new_task = create_draft_fn(db, new_text, old_task.project_id, mode)

    old_label = (old_task.title or old_task.source_message)[:80]
    new_label = (new_task.title or new_task.source_message)[:80]

    # Двусторонняя связь в журнале
    log_audit(
        db,
        event_type="scope_clarified_to",
        actor="operator",
        project_id=old_task.project_id,
        task_id=old_task.id,
        summary=f"Создана уточнённая заявка №{new_task.id}.",
        details={
            "linked_task_id": new_task.id,
            "linked_title": new_label,
            "request_token": token,
            "text_digest": digest,
        },
    )
    log_audit(
        db,
        event_type="scope_clarified_from",
        actor="operator",
        project_id=new_task.project_id,
        task_id=new_task.id,
        summary=f"Создана как уточнение запрещённой заявки №{old_task.id}.",
        details={
            "linked_task_id": old_task.id,
            "linked_title": old_label,
        },
    )
    db.commit()
    db.refresh(old_task)
    db.refresh(new_task)
    return new_task, False
