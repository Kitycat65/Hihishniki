"""Долговременное хранение и восстановление свободных диалогов по проектам."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import desc, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Project, Task
from app.services.conversations.errors import (
    ConversationConflictError,
    ConversationNotFoundError,
    ConversationValidationError,
)
from app.services.conversations.models import (
    ConversationMessageRecord,
    ConversationRecord,
)

_ALLOWED_ROLES = frozenset({"user", "assistant"})
_ALLOWED_KINDS = frozenset({"chat", "clarification", "task_link"})
_MAX_TITLE_LEN = 120
_MAX_TEXT_LEN = 4000
_MAX_CLIENT_ID_LEN = 80
_MAX_PAGE_LIMIT = 500


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_utc(value: datetime) -> str:
    if value.tzinfo is None:
        dt = value.replace(tzinfo=timezone.utc)
    else:
        dt = value.astimezone(timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _validate_positive_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ConversationValidationError(
            f"Поле {name} должно быть положительным целым числом."
        )
    return value


def _validate_non_negative_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ConversationValidationError(
            f"Поле {name} должно быть неотрицательным целым числом."
        )
    return value


def _validate_title(title: Any) -> str:
    if not isinstance(title, str):
        raise ConversationValidationError("Заголовок диалога должен быть строкой.")
    cleaned = title.strip()
    if not cleaned or len(cleaned) > _MAX_TITLE_LEN:
        raise ConversationValidationError(
            f"Заголовок диалога должен содержать от 1 до {_MAX_TITLE_LEN} символов."
        )
    return cleaned


def _validate_text(text: Any) -> str:
    if not isinstance(text, str):
        raise ConversationValidationError("Текст сообщения должен быть строкой.")
    if not text.strip():
        raise ConversationValidationError("Текст сообщения не может быть пустым.")
    if len(text) > _MAX_TEXT_LEN:
        raise ConversationValidationError(
            f"Текст сообщения не должен превышать {_MAX_TEXT_LEN} символов."
        )
    # Внутренние переносы строк сохраняем без изменений
    return text


def _validate_client_id(client_id: Any) -> str:
    if not isinstance(client_id, str):
        raise ConversationValidationError("client_id должен быть строкой.")
    cleaned = client_id.strip()
    if not cleaned or len(cleaned) > _MAX_CLIENT_ID_LEN:
        raise ConversationValidationError(
            f"client_id должен содержать от 1 до {_MAX_CLIENT_ID_LEN} символов."
        )
    return cleaned


def _serialize_conversation(row: ConversationRecord) -> dict[str, Any]:
    return {
        "id": int(row.id),
        "project_id": int(row.project_id),
        "title": str(row.title),
        "updated_at": _format_utc(row.updated_at),
        "last_seq": int(row.last_seq),
    }


def _serialize_message(row: ConversationMessageRecord) -> dict[str, Any]:
    return {
        "id": int(row.id),
        "conversation_id": int(row.conversation_id),
        "seq": int(row.seq),
        "role": str(row.role),
        "text": str(row.text),
        "kind": str(row.kind),
        "task_id": int(row.task_id) if row.task_id is not None else None,
        "created_at": _format_utc(row.created_at),
        "client_id": str(row.client_id),
    }


def _require_project(db: Session, project_id: int) -> None:
    exists = db.execute(
        select(Project.id).where(Project.id == project_id)
    ).scalar_one_or_none()
    if exists is None:
        raise ConversationNotFoundError("Проект не найден.")


def _require_conversation(
    db: Session, project_id: int, conversation_id: int
) -> ConversationRecord:
    row = db.execute(
        select(ConversationRecord).where(
            ConversationRecord.id == conversation_id,
            ConversationRecord.project_id == project_id,
        )
    ).scalar_one_or_none()
    if row is None:
        # Не раскрываем существование чужого диалога с тем же id
        raise ConversationNotFoundError("Диалог не найден.")
    return row


def ensure_schema(engine: Engine) -> None:
    """Явная, повторяемая инициализация только таблиц и индексов модуля диалогов."""
    ConversationRecord.__table__.create(bind=engine, checkfirst=True)
    ConversationMessageRecord.__table__.create(bind=engine, checkfirst=True)


def create_conversation(db: Session, project_id: int, title: str) -> dict[str, Any]:
    """Создаёт пустой диалог (last_seq=0) в существующем проекте. Commit принадлежит вызывающему коду."""
    pid = _validate_positive_int(project_id, "project_id")
    clean_title = _validate_title(title)
    _require_project(db, pid)

    now = _utc_now()
    record = ConversationRecord(
        project_id=pid,
        title=clean_title,
        last_seq=0,
        created_at=now,
        updated_at=now,
    )
    db.add(record)
    db.flush()
    return _serialize_conversation(record)


def list_conversations(
    db: Session, project_id: int, *, limit: int = 50, offset: int = 0
) -> list[dict[str, Any]]:
    """Список диалогов проекта: свежие первыми, при равенстве времени больший id первым."""
    pid = _validate_positive_int(project_id, "project_id")
    lim = _validate_positive_int(limit, "limit")
    if lim > _MAX_PAGE_LIMIT:
        raise ConversationValidationError(
            f"Параметр limit не должен превышать {_MAX_PAGE_LIMIT}."
        )
    off = _validate_non_negative_int(offset, "offset")
    _require_project(db, pid)

    rows = (
        db.execute(
            select(ConversationRecord)
            .where(ConversationRecord.project_id == pid)
            .order_by(desc(ConversationRecord.updated_at), desc(ConversationRecord.id))
            .limit(lim)
            .offset(off)
        )
        .scalars()
        .all()
    )
    return [_serialize_conversation(row) for row in rows]


def get_conversation(
    db: Session, project_id: int, conversation_id: int
) -> dict[str, Any]:
    """Возвращает диалог, проверяя его принадлежность проекту."""
    pid = _validate_positive_int(project_id, "project_id")
    cid = _validate_positive_int(conversation_id, "conversation_id")
    row = _require_conversation(db, pid, cid)
    return _serialize_conversation(row)


def _match_or_conflict(
    existing: ConversationMessageRecord,
    *,
    role: str,
    text: str,
    kind: str,
    task_id: int | None,
) -> dict[str, Any]:
    if (
        existing.role == role
        and existing.text == text
        and existing.kind == kind
        and existing.task_id == task_id
    ):
        return _serialize_message(existing)
    raise ConversationConflictError(
        "Сообщение с таким client_id уже существует в этом диалоге с другими параметрами."
    )


def append_message(
    db: Session,
    project_id: int,
    conversation_id: int,
    *,
    role: str,
    text: str,
    kind: str = "chat",
    task_id: int | None = None,
    client_id: str,
) -> dict[str, Any]:
    """
    Добавляет сообщение в диалог с защитой от дублей (conversation_id + client_id)
    и атомарным выделением seq через UPDATE ... RETURNING (безопасно при параллельных сессиях).
    Commit/rollback всей транзакции принадлежит вызывающему коду.
    """
    pid = _validate_positive_int(project_id, "project_id")
    cid = _validate_positive_int(conversation_id, "conversation_id")
    if role not in _ALLOWED_ROLES:
        raise ConversationValidationError("Поле role должно быть 'user' или 'assistant'.")
    if kind not in _ALLOWED_KINDS:
        raise ConversationValidationError(
            "Поле kind должно быть 'chat', 'clarification' или 'task_link'."
        )
    valid_text = _validate_text(text)
    valid_client_id = _validate_client_id(client_id)

    valid_task_id: int | None = None
    if kind == "task_link":
        valid_task_id = _validate_positive_int(task_id, "task_id")
    else:
        if task_id is not None:
            raise ConversationValidationError(
                "Поле task_id допускается только для сообщений вида 'task_link'."
            )

    _require_conversation(db, pid, cid)

    if valid_task_id is not None:
        task_exists = db.execute(
            select(Task.id).where(Task.id == valid_task_id, Task.project_id == pid)
        ).scalar_one_or_none()
        if task_exists is None:
            raise ConversationNotFoundError("Задача не найдена в этом проекте.")

    # 1. Быстрая идемпотентная проверка: повтор того же client_id не меняет last_seq и updated_at
    existing = db.execute(
        select(ConversationMessageRecord).where(
            ConversationMessageRecord.conversation_id == cid,
            ConversationMessageRecord.client_id == valid_client_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return _match_or_conflict(
            existing, role=role, text=valid_text, kind=kind, task_id=valid_task_id
        )

    # 2. Атомарное выделение seq через UPDATE ... RETURNING в рамках транзакции вызывающего кода.
    #    В SQLite UPDATE немедленно берёт write-lock на БД, сериализуя параллельные сессии,
    #    а при db.rollback() вызывающего кода откатывается и last_seq, и сообщение.
    now = _utc_now()
    try:
        next_seq = db.execute(
            update(ConversationRecord)
            .where(
                ConversationRecord.id == cid,
                ConversationRecord.project_id == pid,
            )
            .values(last_seq=ConversationRecord.last_seq + 1, updated_at=now)
            .returning(ConversationRecord.last_seq)
        ).scalar_one_or_none()
        if next_seq is None:
            raise ConversationNotFoundError("Диалог не найден.")

        msg = ConversationMessageRecord(
            conversation_id=cid,
            seq=int(next_seq),
            role=role,
            text=valid_text,
            kind=kind,
            task_id=valid_task_id,
            client_id=valid_client_id,
            created_at=now,
        )
        db.add(msg)
        db.flush()
        return _serialize_message(msg)
    except IntegrityError as exc:
        raise ConversationConflictError(
            "Конфликт при сохранении сообщения в диалог. Повторите запрос."
        ) from exc


def get_messages(
    db: Session,
    project_id: int,
    conversation_id: int,
    *,
    before_seq: int | None = None,
    limit: int = 50,
) -> dict[str, Any]:
    """
    Возвращает последнюю страницу сообщений перед before_seq (исключая его),
    упорядоченную от старых к новым (seq ASC).
    """
    pid = _validate_positive_int(project_id, "project_id")
    cid = _validate_positive_int(conversation_id, "conversation_id")
    lim = _validate_positive_int(limit, "limit")
    if lim > _MAX_PAGE_LIMIT:
        raise ConversationValidationError(
            f"Параметр limit не должен превышать {_MAX_PAGE_LIMIT}."
        )
    before: int | None = None
    if before_seq is not None:
        before = _validate_positive_int(before_seq, "before_seq")

    _require_conversation(db, pid, cid)

    stmt = select(ConversationMessageRecord).where(
        ConversationMessageRecord.conversation_id == cid
    )
    if before is not None:
        stmt = stmt.where(ConversationMessageRecord.seq < before)

    rows_desc = (
        db.execute(
            stmt.order_by(desc(ConversationMessageRecord.seq)).limit(lim + 1)
        )
        .scalars()
        .all()
    )
    has_more = len(rows_desc) > lim
    page_rows = list(reversed(rows_desc[:lim]))
    items = [_serialize_message(row) for row in page_rows]
    next_before = items[0]["seq"] if (has_more and items) else None

    return {
        "items": items,
        "has_more": has_more,
        "next_before_seq": next_before,
    }


def get_context(
    db: Session,
    project_id: int,
    conversation_id: int,
    *,
    max_messages: int = 20,
    max_chars: int = 6000,
) -> dict[str, Any]:
    """
    Возвращает последние целые реплики по порядку (от старых к новым),
    не выходя за max_messages и max_chars. Никаких запросов к модели.
    Если последняя реплика одна длиннее max_chars — возвращает пустой список и truncated=True.
    """
    pid = _validate_positive_int(project_id, "project_id")
    cid = _validate_positive_int(conversation_id, "conversation_id")
    max_msg = _validate_positive_int(max_messages, "max_messages")
    max_ch = _validate_positive_int(max_chars, "max_chars")

    _require_conversation(db, pid, cid)

    rows_desc = (
        db.execute(
            select(ConversationMessageRecord)
            .where(ConversationMessageRecord.conversation_id == cid)
            .order_by(desc(ConversationMessageRecord.seq))
            .limit(max_msg + 1)
        )
        .scalars()
        .all()
    )

    has_older_beyond_limit = len(rows_desc) > max_msg
    candidates = rows_desc[:max_msg]

    selected_rev: list[ConversationMessageRecord] = []
    total_chars = 0
    truncated = has_older_beyond_limit

    for row in candidates:
        msg_len = len(row.text)
        if total_chars + msg_len > max_ch:
            truncated = True
            break
        selected_rev.append(row)
        total_chars += msg_len

    items = [_serialize_message(row) for row in reversed(selected_rev)]
    return {
        "items": items,
        "truncated": truncated,
    }
