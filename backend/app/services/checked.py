"""Constrain each proposed edit to the confirmed operation, files and original bytes."""
import re

from agent.cards import Blocked, corrected_description, expected_html, validate, forbidden
from agent.editors import instruction
from app.services.agent_bridge import sandbox, stage_changes
from app.services.git_sandbox import SandboxError, site_contents, snapshot_hash


def footer(text):
    found = re.findall(r"<footer>[^<>]*</footer>", text)
    if len(found) != 1:
        raise Blocked("Не найден единственный подвал страницы.")
    return found[0]


def filter_html(source, proposal):
    """Compile the approved numeric filter. No executable text from the model."""
    anchor = '    <div class="catalog" id="catalog">'
    append = "      container.appendChild(card);"
    if "catalogFilter" in source or any(source.count(s) != 1 for s in (anchor, append)):
        raise Blocked("Фильтр уже есть или структура каталога изменилась.")
    label = proposal["label"]
    control = f'    <label><input id="catalogFilter" type="checkbox"> {label}</label>\n'
    # .card uses display:flex, so the browser's default [hidden] rule is insufficient.
    behavior = (
        '      const filter = document.getElementById("catalogFilter");\n'
        '      filter.addEventListener("change", function () {\n'
        f'        card.style.display = filter.checked && lesson.{proposal["field"]} !== {proposal["equals"]} ? "none" : "";\n'
        '      });\n'
    )
    return source.replace(anchor, control + anchor).replace(append, behavior + append)


def check_card(card, files):
    validate(card)
    if any(forbidden(s) for s in [card["title"], card["expected_result"],
                                    *card["answers"].values(), *card["acceptance_checks"]]):
        raise Blocked("Удаление, публикация и команды недоступны.")
    operation = card.get("operation")
    if operation == "typo":
        return {"catalog.js": corrected_description(files["catalog.js"], card)}
    if operation == "filter":
        return {"index.html": filter_html(files["index.html"],
                                          {"label":card["after"], "field":"price", "equals":"0"})}
    if operation == "year":
        result = {}
        for path in card["files"]:
            old = footer(files[path])
            if old.count(card["before"]) != 1 or card["before"] == card["after"]:
                raise Blocked(f"Проверьте исходный год в подвале {path}.")
            result[path] = files[path].replace(old, old.replace(card["before"], card["after"]))
        return result
    return {"index.html": expected_html(files["index.html"], card)}


def materialize(card, files, answer):
    """A model can return complete files, a typed filter or exact footer fragments."""
    invalid = SandboxError("Лишние изменения или нет точной замены. Рабочая версия сохранена.", 422)
    if not isinstance(answer, dict) or not all(isinstance(v, str) for v in answer.values()):
        raise invalid
    if card.get("operation") == "filter":
        if answer != {"label":card["after"], "field":"price", "equals":"0"}:
            raise invalid
        return {"index.html": filter_html(files["index.html"], answer)}
    if answer.keys() != files.keys():
        raise invalid
    if card.get("operation") == "year":
        return {key:text.replace(footer(text), answer[key]) for key,text in files.items()}
    return answer


def live(slug):
    return site_contents(sandbox._project(slug))


def checked_generator(editor, card, base, mode):
    def generate(*, project_slug, task_id, previous_attempt, **_):
        if not card.get("human_confirmed") or card["status"] != "confirmed" or mode != editor.mode:
            raise SandboxError("Подтвердите карточку для выбранной модели.", 409)
        before = live(project_slug)
        if snapshot_hash(before) != base:
            raise SandboxError("Сайт изменился. Обновите карточку.", 409)
        expected = check_card(card, before)
        files = {path:before[path] for path in card["files"]}
        comment = (previous_attempt or {}).get("comment", "")
        try:
            proposal = editor.propose(card, files, comment)
        except Exception:
            raise SandboxError("Редактор не вернул полный JSON. Проверьте подключение и повторите.", 502) from None
        answer = materialize(card, files, proposal)
        if answer != expected:
            raise SandboxError("Лишние изменения или нет точной замены. Рабочая версия сохранена.", 422)
        if live(project_slug) != before:
            raise SandboxError("Сайт изменился во время генерации. Обновите карточку.", 409)
        result = stage_changes(project_slug, task_id, card, editor.mode, answer,
                               "Проверено точное соответствие карточке.", instruction(files, card))
        if result.warnings or set(result.changed_files) != set(expected):
            raise SandboxError("Предложение не прошло проверку.", 422)
        return result
    return generate
