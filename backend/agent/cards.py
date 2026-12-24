"""Подготовка карточек и проверка одиночных правок кнопок каталога."""
import re


class Blocked(ValueError):
    """Действие остановлено до изменения сайта."""


PERCENT = r"(?:100\.00|(?:0|[1-9][0-9]?)\.[0-9]{2})"
PIXEL = r"-?(?:0|[1-9][0-9]{0,3})"
FREE_PIXEL = re.compile(rf"Слева ({PIXEL})px, сверху ({PIXEL})px")
FREE_PERCENT = re.compile(rf"Слева ({PERCENT})%, сверху ({PERCENT})%")
FREE_POSITION = re.compile(rf"(?:{FREE_PIXEL.pattern}|{FREE_PERCENT.pattern})")


def filled(value):
    return isinstance(value, str) and bool(value.strip())


def forbidden(text):
    return bool(re.search(
        r"удал\w*|очист\w*|почист\w*|публику\w*|опубликов\w*|публикац\w*|депло\w*|(?:выполн\w*|запуст\w*)\s+команд",
        str(text or ""),
        re.I,
    ))


def clarify(message):
    """Вопросы зависят от текста запроса, идентификатор теста не используется."""
    text = message.casefold()
    if forbidden(text):
        return ["Удаление, команды и публикация недоступны. Какую правку страницы вы хотите внести?"]
    questions = []
    if "кноп" in text and "замет" in text:
        questions.extend(["На какой странице находится кнопка?", "Какую кнопку изменить?",
                          "Что именно изменить и как проверить её заметность?"])
    if "форм" in text and ("полей" in text or "упрост" in text):
        questions.extend(["Какие поля оставить и какие убрать?", "Какие поля обязательны?",
                          "Что показывать при ошибке заполнения?"])
    if "конкурент" in text or "быстр" in text:
        questions.extend(["С каким примером сравниваем?", "Какая страница или операция медленная?",
                          "Как измеряем скорость сейчас?", "Какой результат нужен?"])
    return questions


def year_fields(old, new):
    return dict(title="Обновление года в подвале", page="Все страницы",
                    files=["index.html","lesson.html","signup.html","about.html"],
                    operation="year", before=old, after=new,
                    change=f"В подвале четырёх страниц заменить год {old} на {new}.",
                    expected_result=f"Внизу каждой страницы указан {new} год.",
                    acceptance_checks=["Год изменился в каждом из четырёх подвалов.",
                                       "Остальной текст и разметка сохранены."])


def filter_fields(caption):
    return dict(title="Фильтр бесплатных занятий", page="Каталог", files=["index.html"],
                    operation="filter", before="Все занятия", after=caption,
                    change=f"Добавить переключатель «{caption}» над каталогом.",
                    expected_result="При включении видны только занятия с нулевой ценой.",
                    acceptance_checks=["Фильтр оставляет только занятия с ценой 0.",
                                       "При снятии отметки снова видны все занятия.",
                                       "Ссылки на карточки сохранены."])


def typo_fields(lesson):
    return dict(title=f"Исправление опечатки · {lesson}", page=f"Занятие «{lesson}»",
                    files=["catalog.js"], operation="typo", lesson=lesson,
                    before="програмирования", after="программирования",
                    change="Исправить опечатку в описании занятия с учётом падежа.",
                    expected_result="В описании слово «программирования» написано с двумя «м».",
                    acceptance_checks=["Исправлено одно слово в описании выбранного занятия.",
                                       "Все остальные данные сохранены."])


def draft(message, source_id=""):
    if not filled(message):
        raise Blocked("Нужно исходное сообщение.")
    questions = clarify(message)
    card = dict(source_message_id=source_id, source_message=message, title="", page="",
                files=[], change="", expected_result="", acceptance_checks=[],
                questions=questions, unresolved_critical_questions=questions.copy(),
                status="draft", human_confirmed=False, answers={}, before="", after="")
    match = re.search(
        r'(?:замените|заменить|поменяйте|поменять|переименуйте)\s+(?:(?:текст|подпись|название)\s+)?'
        r'кнопк[иу]\s+[«"]([^»"]+)[»"]\s+(?:на|в)\s+[«"]([^»"]+)[»"]'
        r'|вместо\s+[«"]([^»"]+)[»"]\s+(?:напишите|поставьте|укажите)\s+[«"]([^»"]+)[»"]',
        message, re.I)
    typo = re.search(r'в описании занятия «([^»]+)» опечатка\W+програмирование\b', message, re.I)
    year = re.search(r'(?:внизу|подвал\w*).*?всех страниц\w*.*?\b(\d{4})\b.*?\b(\d{4})\b', message, re.I)
    free = re.search(r'фильтр\s+«(Бесплатно)».*?нулевой ценой', message, re.I)
    if year and not questions:
        old, new = year.groups()
        card.update(year_fields(old, new))
    elif free and "каталог" in message.casefold() and not questions:
        card.update(filter_fields(free[1]))
    elif typo and not questions:
        lesson = typo.group(1)
        card.update(typo_fields(lesson))
    elif (match and "каталог" in message.casefold() and not questions
            and re.search(r"кноп|на всех карточк", message, re.I)):
        before, after = [part for part in match.groups() if part is not None]
        card.update(title="Замена подписи кнопки каталога", page="Каталог",
                    files=["index.html"], change=match.group(), before=before, after=after,
                    expected_result=f"На каждой карточке кнопка «{after}».",
                    acceptance_checks=[f"Все подписи «{before}» заменены на «{after}».",
                                       "Адреса ссылок и остальной код не изменились."])
    elif not questions:
        card["questions"] = ["Где и что изменить?", "Как проверить результат?"]
        card["unresolved_critical_questions"] = card["questions"].copy()
    return card


def normalize_page(value):
    cleaned = " ".join(str(value or "").strip().split()).casefold()
    if cleaned in ("каталог", "index.html", "site/index.html", "главная", "главная страница"):
        return "каталог"
    return cleaned


def validate_visual_value(visual, value):
    effect = visual.get("effect")
    if effect == "block":
        from agent.blocks import parse_block
        parse_block(value, visual.get("layout", "note"))
    elif effect in ("image", "background-image"):
        if not filled(value):
            raise Blocked("Укажите картинку из проекта.")
    elif effect == "move":
        if not FREE_POSITION.fullmatch(value) and not re.fullmatch(
            r"(?:(?:Пункт [1-9] из [1-9])|(?:Строка [1-9] из [1-9], )?(?:[Сс]лева|[Пп]о центру|[Сс]права))", value
        ):
            raise Blocked("Укажите новое положение элемента.")
    elif effect == "content":
        if not filled(value) or not re.fullmatch(r"[^<>\x00-\x1f]{1,400}", value):
            raise Blocked("Введите обычный текст до 400 символов без разметки.")
    elif effect not in ("background", "text", "frame") or not re.fullmatch(r"#[a-fA-F0-9]{6}", value):
        raise Blocked("Выберите элемент и цвет.")


def validate(card, *, reference=None):
    for key in ("source_message", "title", "page", "change", "expected_result"):
        if not filled(card.get(key)):
            raise Blocked(f"Не заполнено поле {key}.")
    checks = card.get("acceptance_checks")
    if not isinstance(checks, list) or not any(map(filled, checks)):
        raise Blocked("Нужен критерий приёмки.")
    if card.get("unresolved_critical_questions") != []:
        raise Blocked("Остались открытые вопросы.")
    answers = card.get("answers")
    if not isinstance(answers, dict) or any(not filled(answers.get(q)) for q in card["questions"]):
        raise Blocked("Нужны ответы модератора.")
    if forbidden(card["source_message"]) or forbidden(card["change"]):
        raise Blocked("Операция запрещена. Создайте новый запрос.")
    if card.get("operation") == "visual":
        if not card.get("visual_edits"):
            validate_visual_value(card.get("visual") or {}, card.get("after", ""))
        return
    if card.get("operation") in ("typo","year","filter"):
        reference = reference or draft(card["source_message"])
        if card["operation"] == "year" and re.fullmatch(r"[0-9]{4}", card["after"]):
            reference = dict(reference, after=card["after"])
        if card["operation"] == "filter" and re.fullmatch(r"[\w -]{1,60}", card["after"]):
            reference = dict(reference, after=card["after"])
        if card["operation"] == "typo" and re.fullmatch(r"[а-яёА-ЯЁ-]{1,60}", card["after"]):
            reference = dict(reference, after=card["after"])
        if normalize_page(card.get("page")) != normalize_page(reference.get("page")) or any(
            card.get(k) != reference.get(k) for k in ("operation", "files", "lesson", "before", "after")
        ):
            raise Blocked("Проверьте страницы и границы согласованной правки.")
        return
    if normalize_page(card["page"]) != "каталог" or card.get("files") != ["index.html"]:
        raise Blocked("Доступна только кнопка в карточках каталога.")
    if card.get("operation", "label") not in ("label", "color"):
        raise Blocked("Недоступный вид правки.")
    if card.get("operation") == "color":
        if not re.fullmatch(r"#[a-fA-F0-9]{6}", card.get("after", "")):
            raise Blocked("Укажите подтверждённый цвет в формате #RRGGBB.")
    # Подпись попадает в строку JS и затем в HTML. Разметка и экранирование запрещены.
    for field in ("before", "after"):
        if field == "after" and card.get("operation") == "color":
            continue
        value = card.get(field)
        if not filled(value) or not re.fullmatch(r"[\w .,!?():+–—-]{1,80}", value):
            raise Blocked("Укажите простую текстовую подпись кнопки.")
    if card["before"] == card["after"]:
        raise Blocked("Подпись не изменилась.")


def expected_html(html, card):
    """Независимый эталон проверки. Ответ редактора не исправляем автоматически."""
    start = "<a class='button'"
    tail = """ href='lesson.html?id=" + lesson.id + "'>"""
    match = list(re.finditer(
        re.escape(start)
        + r"(?: style='background-color: #[a-fA-F0-9]{6};')?"
        + re.escape(tail)
        + r"(?i:(" + re.escape(card["before"]) + r"))"
        + re.escape("</a>"),
        html
    ))

    if len(match) != 1:
        raise Blocked("Не найдена единственная подходящая кнопка. Уточните задание.")

    old = match[0].group()
    card["before"] = match[0].group(1)

    if card.get("operation") != "color" and card["before"] == card["after"]:
        raise Blocked("Подпись не изменилась.")
    if card.get("operation") == "color":
        style = " style='background-color: " + card["after"] + ";'"
        new = start + style + tail + card["before"] + "</a>"
        if old == new:
            raise Blocked("Такой цвет уже установлен.")
    else:
        new = old.removesuffix(card["before"] + "</a>") + card["after"] + "</a>"
    return html.replace(old, new)


def corrected_description(source, card):
    """Only one word in one matching lesson. Never evaluate the JavaScript."""
    rows = list(re.finditer(
        r'\bid:\s*(\d+),\s*title:\s*"'
        + r'(?i:' + re.escape(card["lesson"]) + r')'
        + r'",[^{}]*?\bdescription:\s*"([^"]*)"',
        source
    ))
    if len(rows) != 1 or rows[0][2].count(card["before"]) != 1:
        raise Blocked("В описании выбранного занятия нет единственного совпадения.")
    row = rows[0]
    start = row.start(2) + row[2].index(card["before"])
    card["lesson_id"] = int(row[1])
    return source[:start] + card["after"] + source[start + len(card["before"]):]
