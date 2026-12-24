"""Согласование расширения объёма правки на дополнительные страницы проекта."""
from __future__ import annotations

import hashlib
import json
import secrets
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from agent.cards import Blocked, forbidden
from app.models import Task
from app.services.fsm import log_audit
from app.services.git_sandbox import snapshot_hash
from app.services.journal import utc
from app.services.visual import pages_for, resolve, targets, visual_html

_EXTENSION_EVENTS = (
    "scope_extension_requested",
    "scope_extension_approved",
    "scope_extension_cancelled",
)
_MAX_TOTAL_TARGETS = 16


class ScopeExtensionRequestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    targets: list[str] = Field(min_length=1, max_length=15)
    reason: str = Field(min_length=3, max_length=500)
    request_token: str = Field(default="", max_length=128)


class ScopeExtensionDecisionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=4, max_length=64)
    comment: str = Field(default="", max_length=500)


def validate_allowed_file_set(approved_files: list[str], actual_files: list[str]) -> None:
    """Переиспользуемая проверка набора файлов: запрещает выход за согласованный список."""
    allowed = set(approved_files or [])
    extra = sorted(set(actual_files or []) - allowed)
    if extra:
        raise Blocked(
            "Обнаружены файлы вне согласованного объёма правки: " + ", ".join(extra) + "."
        )


def _latest_card_snapshot(task: Task) -> tuple[dict[str, Any] | None, str]:
    """Возвращает последний зафиксированный снимок карточки (scope или draft_saved) и тип."""
    for entry in reversed(task.audit_logs):
        if entry.event_type in ("scope", "draft_saved") and isinstance(entry.details, dict):
            card = entry.details.get("card")
            if isinstance(card, dict):
                return card, entry.event_type
    return None, ""


def _current_scope_version(task: Task) -> int:
    return sum(1 for e in task.audit_logs if e.event_type in ("scope", "draft_saved"))


def _compute_fingerprint(
    *,
    project_id: int,
    task_id: int,
    site_revision: str,
    operation: str,
    before: str,
    after: str,
    old_targets: list[str],
    new_targets: list[str],
) -> str:
    payload = {
        "project_id": project_id,
        "task_id": task_id,
        "site_revision": site_revision,
        "operation": operation,
        "before": before,
        "after": after,
        "old_targets": old_targets,
        "new_targets": new_targets,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _extract_context(source: str, content: str) -> str:
    """Короткий текстовый контекст строки вокруг совпадения для показа человеку."""
    if not content:
        return ""
    idx = source.find(content)
    if idx == -1:
        return content[:120]
    line_start = source.rfind("\n", 0, idx) + 1
    line_end = source.find("\n", idx + len(content))
    if line_end == -1:
        line_end = len(source)
    snippet = " ".join(source[line_start:line_end].strip().split())
    return snippet[:160]


def has_pending_extension(task: Task) -> bool:
    """True, если у задачи есть открытый (неразрешённый и неотменённый) запрос на расширение."""
    for entry in reversed(task.audit_logs):
        if entry.event_type in _EXTENSION_EVENTS:
            return entry.event_type == "scope_extension_requested"
    return False


def _pending_request_entry(task: Task):
    for entry in reversed(task.audit_logs):
        if entry.event_type in _EXTENSION_EVENTS:
            return entry if entry.event_type == "scope_extension_requested" else None
    return None


def extension_state(task: Task) -> dict[str, Any]:
    """Компактное состояние согласования расширения для ответа status(task)."""
    pending_entry = _pending_request_entry(task)
    pending = None
    if pending_entry and isinstance(pending_entry.details, dict):
        d = pending_entry.details
        pending = {
            "request_id": d.get("request_id", ""),
            "reason": d.get("reason", ""),
            "old_files": list(d.get("old_files") or []),
            "added_files": list(d.get("added_files") or []),
            "new_files": list(d.get("new_files") or []),
            "old_targets": list(d.get("old_targets") or []),
            "added_targets": list(d.get("added_targets") or []),
            "new_targets": list(d.get("new_targets") or []),
            "target_details": list(d.get("target_details") or []),
            "site_revision": d.get("site_revision", ""),
            "requested_at": utc(pending_entry.created_at),
            "source_version": d.get("source_version"),
        }

    history_items: list[dict[str, Any]] = []
    for entry in task.audit_logs:
        if entry.event_type in _EXTENSION_EVENTS and isinstance(entry.details, dict):
            d = entry.details
            history_items.append(
                {
                    "id": entry.id,
                    "kind": entry.event_type,
                    "request_id": d.get("request_id", ""),
                    "reason": d.get("reason", ""),
                    "comment": d.get("comment", ""),
                    "old_files": list(d.get("old_files") or []),
                    "new_files": list(d.get("new_files") or []),
                    "linked_task_id": d.get("linked_task_id"),
                    "at": utc(entry.created_at),
                }
            )

    revision_from = next(
        (
            {
                "id": int(e.details["linked_task_id"]),
                "request_id": e.details.get("request_id", ""),
                "reason": e.details.get("reason", ""),
            }
            for e in task.audit_logs
            if e.event_type == "scope_extension_revision"
            and isinstance(e.details, dict)
            and e.details.get("linked_task_id") is not None
        ),
        None,
    )

    card, _ = _latest_card_snapshot(task)
    visual = (card or {}).get("visual") or {}
    eligible_status = task.status in ("confirmed", "rejected", "review", "accepted", "rolled_back")
    eligible = bool(
        eligible_status
        and not forbidden(task.source_message)
        and isinstance(visual, dict)
        and visual.get("effect") == "content"
    )

    return {
        "eligible": eligible,
        "can_edit_in_place": task.status in ("confirmed", "rejected"),
        "creates_new_revision": task.status in ("accepted", "review", "rolled_back"),
        "has_pending": pending is not None,
        "pending": pending,
        "history": history_items,
        "revision_from": revision_from,
    }


def extension_candidates(task: Task, site: dict[str, Any]) -> dict[str, Any]:
    """Вычисляет на сервере допустимые дополнительные совпадения для той же текстовой правки."""
    if forbidden(task.source_message):
        raise Blocked("Для запрещённой заявки расширение объёма недоступно.")
    if task.status not in ("confirmed", "rejected", "review", "accepted", "rolled_back"):
        raise Blocked("Расширение объёма доступно после первоначального согласования задачи.")

    card, _ = _latest_card_snapshot(task)
    visual = (card or {}).get("visual")
    if not card or not isinstance(visual, dict) or visual.get("effect") != "content":
        raise Blocked("Расширение на дополнительные страницы поддерживается для замены одинакового текста.")

    site_rev = snapshot_hash(site)
    # Создаём временную копию карточки с актуальной ревизией только для поиска исходного элемента,
    # если задача уже принята и ревизия сайта обновилась — проверяем совпадение с исходным target/kind/content
    primary_id = visual["target"]
    primary_file = primary_id.rsplit("/", 1)[0]
    pages = pages_for(site)
    if primary_file not in pages:
        raise Blocked("Исходная страница больше не найдена в проекте.")

    if task.status in ("confirmed", "rejected") and visual.get("revision") != site_rev:
        raise Blocked("Сайт изменился после подтверждения. Обновите карточку перед расширением.")

    primary_targets = targets(site, primary_file)
    primary = next((item for item in primary_targets if item["id"] == primary_id), None)
    if not primary or not primary.get("content"):
        raise Blocked("Исходный текстовый элемент не найден на текущей версии сайта.")

    # Для принятой задачи на сайте уже стоит новый текст, поэтому ищем дополнительные места с исходным текстом
    # или текущим текстом исходного элемента (если задача ещё не применена)
    old_targets = [primary_id, *(visual.get("copies") or [])]
    old_set = set(old_targets)
    old_files = list(dict.fromkeys(item.rsplit("/", 1)[0] for item in old_targets))
    match_text = primary["content"]

    candidates: list[dict[str, Any]] = []
    for page_name, page_title in pages.items():
        page_source = site.get(page_name, "")
        if not isinstance(page_source, str):
            continue
        for item in targets(site, page_name):
            if item["id"] in old_set:
                continue
            if item["kind"] != primary["kind"] or item.get("content") != match_text:
                continue
            candidates.append(
                {
                    "id": item["id"],
                    "file": page_name,
                    "page_title": page_title,
                    "kind": item["kind"],
                    "label": item["label"],
                    "content": item["content"],
                    "selector": item["selector"],
                    "context": _extract_context(page_source, item["content"]),
                    "is_new_file": page_name not in old_files,
                }
            )

    remaining_slots = max(0, _MAX_TOTAL_TARGETS - len(old_targets))
    return {
        "task_id": task.id,
        "project_id": task.project_id,
        "site_revision": site_rev,
        "operation": card.get("operation", "visual"),
        "before": card.get("before", ""),
        "after": card.get("after", ""),
        "old_files": old_files,
        "old_targets": old_targets,
        "remaining_slots": remaining_slots,
        "can_edit_in_place": task.status in ("confirmed", "rejected"),
        "creates_new_revision": task.status in ("accepted", "review", "rolled_back"),
        "candidates": candidates,
    }


def request_scope_extension(
    db: Session,
    task: Task,
    site: dict[str, Any],
    body: ScopeExtensionRequestInput,
) -> dict[str, Any]:
    """Открывает запрос на расширение объёма правки; блокирует запуск редактора до решения человека."""
    reason = body.reason.strip()
    if len(reason) < 3:
        raise Blocked("Укажите причину расширения объёма правки (не короче 3 символов).")

    requested_targets = list(dict.fromkeys(t.strip() for t in body.targets if t.strip()))
    if not requested_targets:
        raise Blocked("Выберите хотя бы одно дополнительное место для расширения.")

    token = body.request_token.strip()
    existing_pending = _pending_request_entry(task)
    if existing_pending and isinstance(existing_pending.details, dict):
        d = existing_pending.details
        same_token = bool(token and d.get("request_token") == token)
        same_payload = d.get("added_targets") == requested_targets and d.get("reason") == reason
        if same_token or same_payload:
            return extension_state(task)
        raise Blocked("Уже есть открытый запрос на расширение объёма. Разрешите или отмените его.")

    info = extension_candidates(task, site)
    cand_map = {item["id"]: item for item in info["candidates"]}
    invalid = [tid for tid in requested_targets if tid not in cand_map]
    if invalid:
        raise Blocked("Выбраны недопустимые или уже включённые места: " + ", ".join(invalid) + ".")

    new_targets = [*info["old_targets"], *requested_targets]
    if len(new_targets) > _MAX_TOTAL_TARGETS:
        raise Blocked(f"Превышен лимит мест замены ({_MAX_TOTAL_TARGETS}).")

    old_files = info["old_files"]
    new_files = list(dict.fromkeys(item.rsplit("/", 1)[0] for item in new_targets))
    added_files = [f for f in new_files if f not in old_files]
    target_details = [
        {
            "id": cand_map[tid]["id"],
            "file": cand_map[tid]["file"],
            "page_title": cand_map[tid]["page_title"],
            "label": cand_map[tid]["label"],
            "context": cand_map[tid]["context"],
        }
        for tid in requested_targets
    ]

    fingerprint = _compute_fingerprint(
        project_id=task.project_id,
        task_id=task.id,
        site_revision=info["site_revision"],
        operation=info["operation"],
        before=info["before"],
        after=info["after"],
        old_targets=info["old_targets"],
        new_targets=new_targets,
    )
    request_id = "ext-" + secrets.token_hex(6)
    version = _current_scope_version(task)

    log_audit(
        db,
        event_type="scope_extension_requested",
        actor="operator",
        project_id=task.project_id,
        task_id=task.id,
        summary=(
            f"Запрошено расширение объёма правки (версия карточки №{version}): "
            f"{', '.join(old_files)} → {', '.join(new_files)}. Причина: {reason}"
        ),
        details={
            "request_id": request_id,
            "request_token": token,
            "reason": reason,
            "old_files": old_files,
            "added_files": added_files,
            "new_files": new_files,
            "old_targets": info["old_targets"],
            "added_targets": requested_targets,
            "new_targets": new_targets,
            "target_details": target_details,
            "site_revision": info["site_revision"],
            "operation": info["operation"],
            "before": info["before"],
            "after": info["after"],
            "fingerprint": fingerprint,
            "source_version": version,
        },
    )
    db.commit()
    db.refresh(task)
    return extension_state(task)


def cancel_scope_extension(
    db: Session,
    task: Task,
    body: ScopeExtensionDecisionInput,
) -> dict[str, Any]:
    """Отменяет открытый запрос на расширение без изменения доступа и с записью в журнал."""
    # Идемпотентность при повторном клике
    for entry in reversed(task.audit_logs):
        if entry.event_type == "scope_extension_cancelled" and isinstance(entry.details, dict):
            if entry.details.get("request_id") == body.request_id:
                return extension_state(task)
        if entry.event_type == "scope_extension_approved" and isinstance(entry.details, dict):
            if entry.details.get("request_id") == body.request_id:
                raise Blocked("Запрос на расширение уже был разрешён ранее.")

    pending = _pending_request_entry(task)
    if not pending or not isinstance(pending.details, dict):
        raise Blocked("Нет открытого запроса на расширение объёма.")
    d = pending.details
    if d.get("request_id") != body.request_id:
        raise Blocked("Запрос на расширение устарел или не найден.")

    comment = body.comment.strip()
    log_audit(
        db,
        event_type="scope_extension_cancelled",
        actor="operator",
        project_id=task.project_id,
        task_id=task.id,
        summary=(
            f"Расширение объёма отменено: остаётся прежний состав файлов ({', '.join(d.get('old_files') or [])})."
            + (f" Комментарий: {comment}" if comment else "")
        ),
        details={
            "request_id": body.request_id,
            "reason": d.get("reason", ""),
            "comment": comment,
            "old_files": list(d.get("old_files") or []),
            "new_files": list(d.get("old_files") or []),
            "source_version": d.get("source_version"),
        },
    )
    db.commit()
    db.refresh(task)
    return extension_state(task)


def approve_scope_extension(
    db: Session,
    task: Task,
    site: dict[str, Any],
    body: ScopeExtensionDecisionInput,
    reviews: dict[int, Any],
) -> tuple[Task, bool]:
    """
    Разрешает расширение объёма правки после проверки актуальности.
    Само разрешение НЕ запускает редактор и НЕ переносит старые токены просмотра/приёмки.
    """
    # Идемпотентность: повторное нажатие по уже разрешённому request_id не создаёт дублей
    for entry in reversed(task.audit_logs):
        if entry.event_type == "scope_extension_approved" and isinstance(entry.details, dict):
            if entry.details.get("request_id") == body.request_id:
                linked_id = entry.details.get("linked_task_id")
                if linked_id is not None:
                    linked = db.get(Task, int(linked_id))
                    if linked is not None:
                        return linked, True
                return task, True
        if entry.event_type == "scope_extension_cancelled" and isinstance(entry.details, dict):
            if entry.details.get("request_id") == body.request_id:
                raise Blocked("Запрос на расширение уже был отменён ранее.")

    pending = _pending_request_entry(task)
    if not pending or not isinstance(pending.details, dict):
        raise Blocked("Нет открытого запроса на расширение объёма.")
    d = pending.details
    if d.get("request_id") != body.request_id:
        raise Blocked("Запрос на расширение устарел или не найден.")

    # Проверка актуальности согласия: проект, задача, версия сайта, операция, значения и точные места
    current_rev = snapshot_hash(site)
    if current_rev != d.get("site_revision"):
        raise Blocked(
            "Согласие устарело: изменилась версия сайта. Отмените запрос и оформите новый."
        )

    card, _ = _latest_card_snapshot(task)
    if not card or not isinstance(card.get("visual"), dict):
        raise Blocked("Карточка задачи больше не содержит визуальной привязки.")

    old_targets = [card["visual"]["target"], *(card["visual"].get("copies") or [])]
    expected_fp = _compute_fingerprint(
        project_id=task.project_id,
        task_id=task.id,
        site_revision=current_rev,
        operation=card.get("operation", "visual"),
        before=card.get("before", ""),
        after=card.get("after", ""),
        old_targets=old_targets,
        new_targets=list(d.get("new_targets") or []),
    )
    if expected_fp != d.get("fingerprint"):
        raise Blocked(
            "Согласие устарело: изменились текст, операция или исходный состав мест. Отмените запрос и создайте новый."
        )

    # Собираем обновлённую карточку и проверяем её через visual_html на актуальном снимке сайта
    new_targets = list(d["new_targets"])
    new_files = list(d["new_files"])
    old_files = list(d["old_files"])
    updated_visual = {
        **card["visual"],
        "revision": current_rev,
        "copies": new_targets[1:],
    }
    updated_card = {
        **card,
        "files": new_files,
        "visual": updated_visual,
        "human_confirmed": False,
        "status": "draft",
    }
    # Валидируем на сервере, что все выбранные места существуют и совпадают по типу/тексту
    resolve(updated_card, site)
    changes = visual_html(updated_card, site)
    validate_allowed_file_set(new_files, list(changes.keys()))

    # Старые токены просмотра/приёмки никогда не переносятся
    reviews.pop(task.id, None)

    comment = body.comment.strip()
    reason = d.get("reason", "")

    if task.status in ("confirmed", "rejected"):
        # Безопасно переводим карточку в черновик для нового явного подтверждения человеком
        task.human_confirmed = False
        task.status = "draft"
        task.files = new_files
        log_audit(
            db,
            event_type="scope_extension_approved",
            actor="operator",
            project_id=task.project_id,
            task_id=task.id,
            summary=(
                f"Расширение объёма разрешено: {', '.join(old_files)} → {', '.join(new_files)}. "
                f"Требуется новое подтверждение карточки. Причина: {reason}"
                + (f" · Комментарий: {comment}" if comment else "")
            ),
            details={
                "request_id": body.request_id,
                "reason": reason,
                "comment": comment,
                "old_files": old_files,
                "new_files": new_files,
                "old_targets": old_targets,
                "new_targets": new_targets,
                "site_revision": current_rev,
                "source_version": d.get("source_version"),
            },
        )
        log_audit(
            db,
            event_type="draft_saved",
            actor="operator",
            project_id=task.project_id,
            task_id=task.id,
            summary="Карточка обновлена после разрешения расширения объёма (ожидает нового подтверждения).",
            details={"card": updated_card},
        )
        db.commit()
        db.refresh(task)
        return task, False

    # Если задача уже принята / на проверке / откатана — НЕ меняем её задним числом,
    # а создаём связанную новую редакцию (черновик) в том же проекте
    req_event = next((e.details for e in task.audit_logs if e.event_type == "request_mode"), {})
    req_mode = req_event.get("mode", "strict")
    new_task = Task(
        project_id=task.project_id,
        source_message_id=task.source_message_id,
        source_message=task.source_message,
        title=f"{task.title} (расширение объёма)"[:160],
        page=task.page,
        change=task.change,
        expected_result=task.expected_result,
        status="draft",
        human_confirmed=False,
    )
    new_task.files = new_files
    new_task.acceptance_checks = list(task.acceptance_checks)
    new_task.questions = list(task.questions)
    new_task.unresolved_critical_questions = []
    db.add(new_task)
    db.flush()

    updated_card["title"] = new_task.title
    log_audit(
        db,
        event_type="task_created",
        actor="operator",
        project_id=task.project_id,
        task_id=new_task.id,
        summary=f"Создана новая редакция #{new_task.id} для расширения объёма задачи #{task.id}.",
        details={"linked_task_id": task.id, "request_id": body.request_id},
    )
    log_audit(
        db,
        event_type="request_mode",
        actor="operator",
        project_id=task.project_id,
        task_id=new_task.id,
        summary="Свободный режим" if req_mode == "free" else "Строгий режим",
        details={"mode": req_mode, "reply": ""},
    )
    log_audit(
        db,
        event_type="scope_extension_revision",
        actor="operator",
        project_id=task.project_id,
        task_id=new_task.id,
        summary=(
            f"Новая редакция от задачи #{task.id} с расширенным объёмом "
            f"({', '.join(old_files)} → {', '.join(new_files)}). Причина: {reason}"
        ),
        details={
            "linked_task_id": task.id,
            "request_id": body.request_id,
            "reason": reason,
            "old_files": old_files,
            "new_files": new_files,
            "new_targets": new_targets,
            "site_revision": current_rev,
        },
    )
    log_audit(
        db,
        event_type="draft_saved",
        actor="operator",
        project_id=task.project_id,
        task_id=new_task.id,
        summary="Сохранён черновик расширенной редакции (ожидает нового подтверждения).",
        details={"card": updated_card},
    )
    log_audit(
        db,
        event_type="scope_extension_approved",
        actor="operator",
        project_id=task.project_id,
        task_id=task.id,
        summary=(
            f"Расширение объёма разрешено через новую редакцию #{new_task.id} "
            f"({', '.join(old_files)} → {', '.join(new_files)}). Принятая версия не изменена."
        ),
        details={
            "request_id": body.request_id,
            "reason": reason,
            "comment": comment,
            "old_files": old_files,
            "new_files": new_files,
            "old_targets": old_targets,
            "new_targets": new_targets,
            "site_revision": current_rev,
            "source_version": d.get("source_version"),
            "linked_task_id": new_task.id,
        },
    )
    db.commit()
    db.refresh(task)
    db.refresh(new_task)
    return new_task, False
