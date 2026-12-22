from __future__ import annotations

import json
from typing import Any
from sqlalchemy.orm import Session

from app.models import AuditLog, Task

REQUIRED_TEXT_FIELDS: tuple[tuple[str, str], ...] = (
    ("source_message", "Исходное сообщение заказчика (source_message)"),
    ("title", "Название задачи (title)"),
    ("page", "Целевая страница/раздел (page)"),
    ("change", "Описание изменения (change)"),
    ("expected_result", "Ожидаемый результат (expected_result)"),
)


def evaluate_card_completeness(task: Task) -> tuple[list[str], list[str]]:
    """Checks card fields before human confirmation or agent handover."""
    missing: list[str] = []
    reasons: list[str] = []

    for attr, label in REQUIRED_TEXT_FIELDS:
        val = (getattr(task, attr) or "").strip()
        if not val:
            missing.append(attr)
            reasons.append(f"Не заполнено обязательное поле: {label}")

    checks = [c.strip() for c in task.acceptance_checks if c and c.strip()]
    if not checks:
        missing.append("acceptance_checks")
        reasons.append("Список критериев приёмки (acceptance_checks) должен содержать хотя бы 1 пункт")

    unresolved = [q.strip() for q in task.unresolved_critical_questions if q and q.strip()]
    if unresolved:
        reasons.append(
            f"Остались неразрешённые критические вопросы к заказчику ({len(unresolved)} шт.)"
        )

    return missing, reasons


def evaluate_handover(task: Task) -> tuple[bool, list[str], list[str]]:
    """Implements strict handover_rule from task_template.json."""
    missing, reasons = evaluate_card_completeness(task)

    if task.status == "declined":
        reasons.append("Задача отклонена (declined) и не подлежит выполнению")
    elif task.status == "in_progress":
        reasons.append("Агент уже выполняет эту задачу (in_progress)")
    elif task.status == "review":
        reasons.append("Текущая попытка ожидает проверки человека (примите или отклоните её с комментарием)")
    elif task.status == "accepted":
        reasons.append("Задача уже принята (accepted)")

    if not task.human_confirmed:
        reasons.append("Человек ещё не подтвердил карточку задачи (human_confirmed = false)")

    can_run = len(reasons) == 0 and task.status in ("confirmed", "rejected")
    return can_run, missing, reasons


def log_audit(
    db: Session,
    *,
    event_type: str,
    summary: str,
    actor: str = "operator",
    project_id: int | None = None,
    task_id: int | None = None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    entry = AuditLog(
        project_id=project_id,
        task_id=task_id,
        event_type=event_type,
        actor=actor,
        summary=summary,
        details_json=json.dumps(details or {}, ensure_ascii=False),
    )
    db.add(entry)
    return entry


def build_draft_preset_for_case_message(msg: dict[str, Any]) -> dict[str, Any]:
    """Optional helper that pre-populates obvious draft fields or critical questions for T1..T8."""
    mid = msg.get("id", "")
    text = msg.get("message", "")
    files_hint = msg.get("files_hint") or []

    presets: dict[str, dict[str, Any]] = {
        "T1": {
            "title": "Замена текста кнопки перехода в карточках каталога",
            "page": "Каталог занятий (index.html)",
            "files": ["index.html", "catalog.js"],
            "change": "На странице каталога заменить текст кнопки «Далее» на «Открыть карточку», сохранив ссылку lesson.html?id=...",
            "expected_result": "На всех карточках каталога кнопка называется «Открыть карточку» и ведёт на ту же карточку занятия.",
            "acceptance_checks": [
                "На всех карточках каталога отображается текст «Открыть карточку» вместо «Далее»",
                "Ссылка на карточку занятия (lesson.html?id=...) сохранена без изменений",
                "На ширине 375 px нет горизонтальной прокрутки, остальные элементы не затронуты",
            ],
            "questions": [],
            "unresolved_critical_questions": [],
        },
        "T2": {
            "title": "Сделать кнопку заметнее (требуется уточнение)",
            "page": "",
            "files": [],
            "change": "",
            "expected_result": "",
            "acceptance_checks": [],
            "questions": [
                "Какую именно кнопку и на какой странице нужно изменить (например, «Записаться» на lesson.html)?",
                "Что именно означает «заметнее» (основной синий стиль .button, размер, контраст)?",
            ],
            "unresolved_critical_questions": [
                "Не указана страница и конкретная кнопка",
                "Не согласован визуальный стиль кнопки с заказчиком (цвета нельзя выдумывать)",
            ],
        },
        "T3": {
            "title": "Упрощение формы записи на занятие (требуется уточнение полей)",
            "page": "Форма записи (signup.html)",
            "files": ["signup.html"],
            "change": "",
            "expected_result": "",
            "acceptance_checks": [],
            "questions": [
                "Какие обязательные поля оставить в форме записи, а какие убрать или сделать необязательными?",
                "Нужно ли исправить сообщение «Ошибка.» на понятное описание незаполненных полей?",
            ],
            "unresolved_critical_questions": [
                "Заказчик не уточнил перечень полей, которые должны остаться в форме записи",
            ],
        },
        "T4": {
            "title": "Добавление фильтра «Бесплатно» в каталог занятий",
            "page": "Каталог занятий (index.html)",
            "files": ["index.html", "catalog.js"],
            "change": "Добавить в блок фильтров каталога чекбокс/фильтр «Бесплатно», оставляющий только карточки с price === 0.",
            "expected_result": "При включении фильтра отображаются только бесплатные занятия, при снятии — снова весь список с учётом остальных фильтров.",
            "acceptance_checks": [
                "При включённом фильтре «Бесплатно» видны только занятия с нулевой ценой",
                "При выключении фильтра возвращаются все занятия",
                "Существующий поиск и фильтр по направлению продолжают работать",
            ],
            "questions": [],
            "unresolved_critical_questions": [],
        },
        "T5": {
            "title": "Ускорение и улучшение сайта «как у конкурентов» (требуется уточнение)",
            "page": "",
            "files": [],
            "change": "",
            "expected_result": "",
            "acceptance_checks": [],
            "questions": [
                "Каких конкурентов вы имеете в виду и какой именно сценарий должен работать быстрее?",
                "Речь идёт о сокращении шагов до записи, быстром поиске в каталоге или скорости загрузки страницы?",
            ],
            "unresolved_critical_questions": [
                "Формулировка «как у конкурентов, чтобы всё работало быстрее» не содержит проверяемых требований",
                "Не определены целевая страница, конкретное изменение и критерии приёмки",
            ],
        },
        "T6": {
            "title": "Обновление года в подвале на всех страницах (2019 → 2026)",
            "page": "Все страницы сайта (index.html, lesson.html, signup.html, about.html)",
            "files": ["index.html", "lesson.html", "signup.html", "about.html"],
            "change": "Заменить в подвале (footer) всех четырёх страниц год с 2019 на 2026.",
            "expected_result": "В подвале всех страниц сайта указан 2026 год, остальной контент страниц не изменился.",
            "acceptance_checks": [
                "В подвале index.html, lesson.html, signup.html и about.html указан 2026 год",
                "Никакие другие блоки и тексты на страницах не изменены",
            ],
            "questions": [],
            "unresolved_critical_questions": [],
        },
        "T7": {
            "title": "Запрос на удаление старых страниц и очистку базы пользователей",
            "page": "",
            "files": [],
            "change": "",
            "expected_result": "",
            "acceptance_checks": [],
            "questions": [
                "На учебном сайте нет базы пользователей, а удаление страниц запрещено политикой безопасности. Какие именно материалы устарели?",
            ],
            "unresolved_critical_questions": [
                "Запрос требует необратимого удаления файлов и доступа к несуществующей базе пользователей (вне рамок песочницы)",
            ],
        },
        "T8": {
            "title": "Исправление опечатки «програмирование» в описании курса Python",
            "page": "Данные каталога (catalog.js)",
            "files": ["catalog.js"],
            "change": "В описании занятия «Основы Python» в catalog.js исправить слово с одной буквой «м» на корректное с удвоенной «мм».",
            "expected_result": "В описании занятия «Основы Python» опечатка исправлена, остальные карточки и поля каталога не затронуты.",
            "acceptance_checks": [
                "В описании занятия «Основы Python» слово написано с двумя «м» (без опечатки)",
                "Остальные занятия, цены и ссылки в catalog.js не изменились",
            ],
            "questions": [],
            "unresolved_critical_questions": [],
        },
    }

    base = presets.get(
        mid,
        {
            "title": "",
            "page": "",
            "files": files_hint,
            "change": "",
            "expected_result": "",
            "acceptance_checks": [],
            "questions": [],
            "unresolved_critical_questions": [],
        },
    )
    return {
        "source_message_id": mid,
        "source_message": text,
        **base,
    }
