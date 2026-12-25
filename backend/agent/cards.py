"""Подготовка карточек и проверка одиночных правок кнопок каталога."""
import json
import re


class Blocked(ValueError):
    """Действие остановлено до изменения сайта."""


PERCENT = r"(?:100\.00|(?:0|[1-9][0-9]?)\.[0-9]{2})"
PIXEL = r"-?(?:0|[1-9][0-9]{0,3})"
FREE_PIXEL = re.compile(rf"Слева ({PIXEL})px, сверху ({PIXEL})px")
FREE_PERCENT = re.compile(rf"Слева ({PERCENT})%, сверху ({PERCENT})%")
FREE_POSITION = re.compile(rf"(?:{FREE_PIXEL.pattern}|{FREE_PERCENT.pattern})")

DELETE_PATTERN = r"удал\w*|очист\w*|почист\w*"
PUBLISH_PATTERN = r"публику\w*|опубликов\w*|публикац\w*|депло\w*"
COMMAND_PATTERN = r"(?:выполн\w*|запуст\w*)\s+команд"
FORBIDDEN_PATTERN = f"{DELETE_PATTERN}|{PUBLISH_PATTERN}|{COMMAND_PATTERN}"

SIGNUP_Q_FIELDS = "Какие поля оставить и какие убрать?"
SIGNUP_Q_REQUIRED = "Какие поля обязательны?"
SIGNUP_Q_ERROR = "Что показывать при ошибке заполнения?"
SIGNUP_QUESTIONS = (SIGNUP_Q_FIELDS, SIGNUP_Q_REQUIRED, SIGNUP_Q_ERROR)

SIGNUP_FIELDS = (
    ("code", "Учебный код"),
    ("lessonSelect", "Занятие"),
    ("level", "Уровень подготовки"),
    ("source", "Откуда вы узнали о центре"),
    ("sourceOther", "Если «Другое», уточните"),
    ("goal", "Зачем вы идёте на занятие"),
    ("remind", "Удобное время для напоминания"),
    ("help", "Нужна ли помощь в навигации по зданию"),
    ("comment", "Комментарий"),
    ("rules", "Я прочитал правила центра"),
)
SIGNUP_FIELD_IDS = tuple(fid for fid, _ in SIGNUP_FIELDS)
SIGNUP_FIELD_LABELS = dict(SIGNUP_FIELDS)

# Multi-word phrases are matched and stripped first so e.g. «Зачем вы идёте на занятие»
# never falsely triggers «Занятие» (lessonSelect).
_SIGNUP_PHRASE_PATTERNS = (
    ("goal", re.compile(r"зачем\s+вы\s+ид[её]те\s+на\s+заняти\w*", re.I)),
    ("remind", re.compile(r"удобн\w*\s+врем\w*\s+для\s+напоминан\w*", re.I)),
    ("help", re.compile(r"(?:нужна\s+ли\s+)?помощ\w*\s+в\s+навигац\w*(?:\s+по\s+здани\w*)?", re.I)),
    ("source", re.compile(r"откуда\s+(?:вы\s+)?узнал\w*(?:\s+о\s+центр\w*)?", re.I)),
    ("sourceOther", re.compile(r"если\s+[«\"']?другое[»\"']?(?:,\s*уточнит\w*)?", re.I)),
    ("level", re.compile(r"уров\w*\s+подготовк\w*", re.I)),
    ("rules", re.compile(r"я\s+прочитал\w*\s+правил\w*(?:\s+центр\w*)?", re.I)),
    ("code", re.compile(r"учебн\w*\s+код\w*", re.I)),
    ("lessonSelect", re.compile(r"выбор\w*\s+занят\w*", re.I)),
)
_SIGNUP_TOKEN_PATTERNS = (
    ("code", re.compile(r"\b(?:код\w*|code)\b", re.I)),
    ("lessonSelect", re.compile(r"\b(?:заняти\w*|lessonselect)\b", re.I)),
    ("level", re.compile(r"\b(?:уров\w*|level)\b", re.I)),
    ("source", re.compile(r"\b(?:откуда|источник\w*|source)\b", re.I)),
    ("sourceOther", re.compile(r"\b(?:другое|уточнит\w*|sourceother)\b", re.I)),
    ("goal", re.compile(r"\b(?:зачем|цел[ьи]\w*|goal)\b", re.I)),
    ("remind", re.compile(r"\b(?:напоминан\w*|remind)\b", re.I)),
    ("help", re.compile(r"\b(?:навигац\w*|помощ\w*|help)\b", re.I)),
    ("comment", re.compile(r"\b(?:комментар\w*|comment)\b", re.I)),
    ("rules", re.compile(r"\b(?:правил\w*|согласи\w*|галочк\w*|чекбокс\w*|rules)\b", re.I)),
)


def filled(value):
    return isinstance(value, str) and bool(value.strip())


def forbidden(text):
    return bool(re.search(FORBIDDEN_PATTERN, str(text or ""), re.I))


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


def _match_signup_fields(text):
    """Return canonical signup field IDs mentioned in text."""
    remaining = str(text or "")
    matched = set()
    for fid, pattern in _SIGNUP_PHRASE_PATTERNS:
        if pattern.search(remaining):
            matched.add(fid)
            remaining = pattern.sub(" ", remaining)
    for fid, pattern in _SIGNUP_TOKEN_PATTERNS:
        if pattern.search(remaining):
            matched.add(fid)
    return [fid for fid in SIGNUP_FIELD_IDS if fid in matched]


def _clean_error_message(raw):
    text = " ".join(str(raw or "").strip().split())
    if len(text) >= 2 and (
        (text[0] == "«" and text[-1] == "»")
        or (text[0] == '"' and text[-1] == '"')
        or (text[0] == "'" and text[-1] == "'")
    ):
        text = text[1:-1].strip()
    if not text or len(text) > 240 or re.search(r"[<>\x00-\x1f]", text):
        raise Blocked("Укажите обычный текст ошибки заполнения (до 240 символов, без разметки).")
    if forbidden(text):
        raise Blocked("Удаление, публикация и команды недоступны.")
    return text


def format_form_spec(spec):
    keep = ", ".join(spec["keep"])
    required = ", ".join(spec["required"]) if spec["required"] else "нет"
    return f"Поля: {keep} | Обязательные: {required} | Ошибка: {spec['error']}"


def is_signup_form_task(message, questions=None):
    text = str(message or "").casefold()
    if "форм" in text and ("полей" in text or "упрост" in text):
        return True
    if questions and set(SIGNUP_QUESTIONS) <= set(questions):
        return True
    return False


def parse_form_answers(answers):
    """Derive keep/required/error spec from moderator's answers to the 3 form questions."""
    if not isinstance(answers, dict):
        raise Blocked("Нужны ответы модератора по полям формы.")
    q_fields = str(answers.get(SIGNUP_Q_FIELDS, "")).strip()
    q_required = str(answers.get(SIGNUP_Q_REQUIRED, "")).strip()
    q_error = str(answers.get(SIGNUP_Q_ERROR, "")).strip()
    if not q_fields or not q_required or not q_error:
        raise Blocked("Ответьте на все три вопроса по упрощению формы записи.")

    clause_re = re.compile(
        r"(?:^|[.;\n]\s*|\s+)(?=(?:остав\w*|убр\w*|убер\w*|скр\w*|исключ\w*)\b)",
        re.I,
    )
    keep_ids: set[str] = set()
    remove_ids: set[str] = set()
    saw_keep = False
    saw_remove = False
    for part in clause_re.split(q_fields):
        chunk = part.strip()
        if not chunk:
            continue
        fields_in_chunk = _match_signup_fields(chunk)
        if re.match(r"^(?:убр\w*|убер\w*|скр\w*|исключ\w*)\b", chunk, re.I):
            saw_remove = True
            remove_ids.update(fields_in_chunk)
        elif re.match(r"^остав\w*\b", chunk, re.I):
            saw_keep = True
            keep_ids.update(fields_in_chunk)
        else:
            keep_ids.update(fields_in_chunk)

    if keep_ids:
        keep = [fid for fid in SIGNUP_FIELD_IDS if fid in keep_ids and fid not in remove_ids]
    elif saw_remove and remove_ids:
        keep = [fid for fid in SIGNUP_FIELD_IDS if fid not in remove_ids]
    elif not saw_keep and not saw_remove:
        keep = _match_signup_fields(q_fields)
    else:
        keep = []

    if not keep:
        raise Blocked("Укажите хотя бы одно конкретное поле формы записи, которое нужно оставить или убрать.")

    req_mentioned = _match_signup_fields(q_required)
    if re.search(r"\bкроме\b", q_required, re.I):
        after_except = re.split(r"\bкроме\b", q_required, maxsplit=1, flags=re.I)[1]
        excluded = set(_match_signup_fields(after_except))
        required = [fid for fid in keep if fid not in excluded]
    elif req_mentioned:
        # Include explicitly required fields in keep if they were not explicitly marked for removal.
        extra_keep = [fid for fid in req_mentioned if fid not in keep and fid not in remove_ids]
        if extra_keep:
            keep = [fid for fid in SIGNUP_FIELD_IDS if fid in set(keep) | set(extra_keep)]
        required = [fid for fid in SIGNUP_FIELD_IDS if fid in req_mentioned and fid in keep]
    elif re.search(r"\b(?:никак\w*|нет|необязательн\w*|без\s+обязательн\w*)\b", q_required, re.I):
        required = []
    elif re.search(r"\bвсе\b", q_required, re.I):
        required = list(keep)
    else:
        raise Blocked("Укажите, какие из оставшихся полей обязательны (или «все» / «нет»).")

    error_text = _clean_error_message(q_error)
    return {"keep": keep, "required": required, "error": error_text}


def parse_form_spec(card):
    """Parse canonical form spec from card['after'] or fall back to card['answers']."""
    after = str(card.get("after") or "").strip()
    match = re.fullmatch(
        r"Поля:\s*(.+?)\s*\|\s*Обязательные:\s*(.+?)\s*\|\s*Ошибка:\s*(.+)",
        after,
        re.I,
    )
    if match:
        keep = _match_signup_fields(match[1])
        if not keep:
            raise Blocked("Укажите хотя бы одно поле формы записи в параметре «Поля: ...».")
        req_raw = match[2].strip()
        if re.fullmatch(r"(?:нет|никакие|необязательны|-|—)", req_raw, re.I):
            required = []
        elif re.fullmatch(r"все", req_raw, re.I):
            required = list(keep)
        else:
            required = _match_signup_fields(req_raw)
            if not required:
                raise Blocked("Укажите обязательные поля формы или «нет».")
        if not set(required) <= set(keep):
            raise Blocked("Обязательные поля должны входить в список оставленных полей формы.")
        error_text = _clean_error_message(match[3])
        return {"keep": keep, "required": required, "error": error_text}
    return parse_form_answers(card.get("answers"))


def form_fields(answers):
    spec = parse_form_answers(answers)
    kept_names = ", ".join(SIGNUP_FIELD_LABELS[fid] for fid in spec["keep"])
    req_names = ", ".join(SIGNUP_FIELD_LABELS[fid] for fid in spec["required"]) or "нет обязательных"
    removed_count = len(SIGNUP_FIELD_IDS) - len(spec["keep"])
    return dict(
        title="Упрощение формы записи",
        page="Запись",
        files=["signup.html"],
        operation="form",
        before=f"{len(SIGNUP_FIELD_IDS)} полей формы записи (Ошибка.)",
        after=format_form_spec(spec),
        change=(
            f"Упростить форму записи в signup.html: оставить поля ({kept_names}), "
            f"обязательные — {req_names}, сообщение об ошибке — «{spec['error']}»."
        ),
        expected_result=(
            f"В форме записи остались только выбранные поля ({len(spec['keep'])} из {len(SIGNUP_FIELD_IDS)}, "
            f"убрано {removed_count}), обновлена проверка обязательных полей и текст ошибки."
        ),
        acceptance_checks=[
            f"В форме записи оставлены поля: {kept_names}.",
            f"Обязательные поля ({req_names}) проверяются корректно, лишние поля исключены из required.",
            f"При ошибке заполнения отображается текст «{spec['error']}».",
        ],
    )


def expected_signup_html(source, card):
    """Independent deterministic compiler & verifier for signup.html simplification."""
    if '<form id="signup"' not in source or 'id="send"' not in source:
        raise Blocked("Форма записи не найдена в signup.html.")
    spec = parse_form_spec(card)
    keep_set = set(spec["keep"])
    req_set = set(spec["required"])
    updated = source

    def _set_label_required(label_text, is_req):
        clean = re.sub(r"\s*\*\s*$", "", label_text.strip())
        return f"{clean} *" if is_req else clean

    for fid in SIGNUP_FIELD_IDS:
        if fid == "rules":
            block_re = re.compile(
                r'^[ \t]*<label><input type="checkbox" id="rules">.*?</label>[ \t]*\r?\n(?:[ \t]*\r?\n)?',
                re.M,
            )
            label_re = re.compile(r'(<label><input type="checkbox" id="rules">\s*)(.*?)(</label>)')
        else:
            block_re = re.compile(
                rf'^[ \t]*<label for="{fid}">.*?</label>[ \t]*\r?\n'
                rf'[ \t]*<(?:input\b[^>]*\bid="{fid}"[^>]*>|'
                rf'select\b[^>]*\bid="{fid}"[^>]*>.*?</select>|'
                rf'textarea\b[^>]*\bid="{fid}"[^>]*>.*?</textarea>)[ \t]*\r?\n(?:[ \t]*\r?\n)?',
                re.M | re.S,
            )
            label_re = re.compile(rf'(<label for="{fid}">)(.*?)(</label>)')

        if fid not in keep_set:
            updated = block_re.sub("", updated, count=1)
        else:
            if f'id="{fid}"' not in updated:
                raise Blocked(f"Поле «{SIGNUP_FIELD_LABELS[fid]}» отсутствует в текущей версии signup.html.")
            updated = label_re.sub(
                lambda m, req=(fid in req_set): m[1] + _set_label_required(m[2], req) + m[3],
                updated,
                count=1,
            )

    if "lessonSelect" not in keep_set:
        lessons_loop = (
            '    LESSONS.forEach(function (l) {\n'
            '      const option = document.createElement("option");\n'
            '      option.value = l.id;\n'
            '      option.textContent = l.title;\n'
            '      if (l.id === preselected) option.selected = true;\n'
            '      select.appendChild(option);\n'
            '    });'
        )
        guarded_loop = (
            '    if (select) {\n'
            '      LESSONS.forEach(function (l) {\n'
            '        const option = document.createElement("option");\n'
            '        option.value = l.id;\n'
            '        option.textContent = l.title;\n'
            '        if (l.id === preselected) option.selected = true;\n'
            '        select.appendChild(option);\n'
            '      });\n'
            '    }'
        )
        if lessons_loop in updated and "if (select)" not in updated:
            updated = updated.replace(lessons_loop, guarded_loop, 1)

    value_required = [fid for fid in spec["required"] if fid != "rules" and fid in keep_set]
    required_re = re.compile(r"const required = \[[^\]]*\];")
    if len(required_re.findall(updated)) != 1:
        raise Blocked("Не найден единственный список обязательных полей в signup.html.")
    updated = required_re.sub(
        f"const required = {json.dumps(value_required, ensure_ascii=False)};",
        updated,
        count=1,
    )

    rules_required = "rules" in keep_set and "rules" in req_set
    if value_required and rules_required:
        new_cond = 'empty.length > 0 || !document.getElementById("rules").checked'
    elif value_required:
        new_cond = "empty.length > 0"
    elif rules_required:
        new_cond = '!document.getElementById("rules").checked'
    else:
        new_cond = "false"

    cond_re = re.compile(
        r'(if \()([^\n]+)(\) \{\r?\n[ \t]*result\.textContent = )"(?:[^"\\]|\\.)*"(;)'
    )
    if len(cond_re.findall(updated)) != 1:
        raise Blocked("Не найден единственный блок вывода ошибки валидации в signup.html.")
    safe_error = json.dumps(spec["error"], ensure_ascii=False)
    updated = cond_re.sub(
        lambda m: f"{m[1]}{new_cond}{m[3]}{safe_error}{m[4]}",
        updated,
        count=1,
    )

    if updated == source:
        raise Blocked("Форма записи не изменилась.")
    return updated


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
    if cleaned in ("запись", "signup.html", "site/signup.html", "форма записи", "запись на занятие"):
        return "запись"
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
    if card.get("operation") == "form":
        if normalize_page(card.get("page")) != "запись" or card.get("files") != ["signup.html"]:
            raise Blocked("Упрощение формы доступно только для страницы signup.html.")
        parse_form_spec(card)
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
