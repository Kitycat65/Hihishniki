"""Task history for the moderator, without prompts, private paths or stage IDs."""
from datetime import timezone
from difflib import SequenceMatcher
from itertools import zip_longest


def align(files):
    """Zero-based line pairs. A missing line leaves an empty cell on that side."""
    for file in files:
        matcher = SequenceMatcher(None, file["before"].split("\n"), file["after"].split("\n"),
                                  autojunk=False)
        file["rows"] = [pair for _, i, stop, j, end in matcher.get_opcodes()
                        for pair in zip_longest(range(i, stop), range(j, end))]


def utc(value):
    # SQLite drops the offset even though the application always writes UTC.
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def history(task, attempts):
    events = []
    versions = []
    starts = {}
    messages = {
        "task_created": "Создан черновик.",
        "task_clarified": "В карточке учтены ответы на вопросы.",
        "task_confirmed": "Модератор подтвердил карточку.",
        "task_unconfirmed": "Карточка возвращена на редактирование.",
        "rollback_previewed": "Открыт предпросмотр отката.",
        "rollback_undo_previewed": "Открыт предпросмотр отмены отката.",
        "task_rolled_back": "Модератор отменил принятую правку.",
        "task_rollback_undone": "Модератор отменил откат и вернул правку.",
        "agent_run_failed": "Не удалось получить ответ редактора.",
        "sandbox_violation": "Проверка остановила попытку.",
        "scope_return_requested": "Запрещённая заявка возвращена на уточнение границ правки.",
    }
    for entry in task.audit_logs:
        kind, data = entry.event_type, entry.details
        at = utc(entry.created_at)
        text = messages.get(kind, entry.summary)
        if kind in ("scope", "draft_saved"):
            card = data["card"]
            versions.append(dict(at=at, confirmed=kind == "scope", card={
                key: card[key] for key in ("title", "page", "change", "expected_result", "files",
                                           "before", "after", "acceptance_checks", "answers", "questions")
            } | {"question_labels":card.get("question_labels", {}), "scope_change":card.get("scope_change",False), "anchor":card.get("anchor"), "visual": card.get("visual"), "visual_edits": card.get("visual_edits", []), "operation": card.get("operation", "label")}))
            text = f"Сохранена версия карточки №{len(versions)}."
        elif kind == "agent_run_started":
            number = data["attempt_number"]
            starts[number] = (at, len(versions))
            text = f"Начата попытка №{number}."
        elif kind == "agent_run_completed":
            text = f"Попытка №{data['attempt_number']} готова к проверке."
        elif kind == "attempt_accepted":
            text = f"Модератор принял попытку №{data['attempt_number']}."
        elif kind == "attempt_rejected":
            text = f"Модератор вернул попытку №{data['attempt_number']} на доработку."
        commit_hash = str(data.get("commit_hash") or data.get("revert_commit_hash") or "")
        target_hash = str(data.get("reverted_commit") or "")
        slug = task.project.slug if task.project else "open-city"
        ev = dict(id=entry.id, at=at, kind=kind, text=text)
        if kind in ("scope_clarified_to", "scope_clarified_from") and isinstance(data, dict) and data.get("linked_task_id") is not None:
            ev["linked_task_id"] = int(data["linked_task_id"])
            ev["linked_title"] = str(data.get("linked_title") or "")
        if commit_hash:
            ev["commit_hash"] = commit_hash
            ev["short_commit"] = commit_hash[:7]
            ev["links"] = {
                "commit_anchor": f"#commit-{commit_hash[:7]}",
                "target_commit_anchor": f"#commit-{target_hash[:7]}" if target_hash else None,
                "diff_vs_current_url": f"/api/projects/{slug}/diff/{commit_hash}",
                "task_anchor": f"#task-{task.id}",
            }
        events.append(ev)
    for item in attempts:
        align(item["file_diffs"])
        start, version = starts.get(item["number"], (utc(item["created_at"]), None))
        item.update(started_at=start, version=version, created_at=utc(item["created_at"]),
                    decided_at=utc(item["decided_at"]))
    return dict(journal=events, versions=versions)
