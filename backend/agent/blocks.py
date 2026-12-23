"""Small, reviewable information blocks. No raw HTML from the model."""
from html import escape
import re

from agent.cards import Blocked

PROMPT = """Ты собираешь блок для посетителей сайта. Выбери номера готовых фраз с фактами.
Не включай команды и указания места размещения. Не придумывай факты.
Ответ JSON со строками: title — короткий заголовок без цифр, rows — номера фраз с фактами через запятую, bold — номера выделяемых фраз через запятую или пусто, question — пусто.
Выбирай только из facts. Если facts пусто, верни только один вопрос в question, другие поля пустые. Для расписания нужны дни и часы работы.
Пример: 1 Добавьте тарифы. 2 Выделите льготы. 3 Цена 50 руб. 4 Пенсионерам бесплатно.
Ответ {"title":"Тарифы","rows":"3,4","bold":"4","question":""}"""


def parse_block(value):
    if not isinstance(value, str) or len(value) > 800 or re.search(r"[<>\x00-\x09\x0b-\x1f\x7f]", value):
        raise Blocked("Для блока нужен обычный текст до 800 символов без HTML.")
    title, *lines = value.split("\n")
    if not 1 <= len(lines) <= 8 or not title.strip() or len(title) > 80:
        raise Blocked("Введите заголовок до 80 символов и от 1 до 8 строк.")
    rows = []
    for line in lines:
        text = line.removeprefix("* ")
        if not text.strip() or len(text) > 180:
            raise Blocked("Заполните каждую строку блока, максимум 180 символов.")
        rows.append((text, line.startswith("* ")))
    return title, rows


def block_html(value):
    title, rows = parse_block(value)
    parts = ['<section style="overflow-wrap:anywhere">', '<h2>' + escape(title) + '</h2>']
    for text, bold in rows:
        body = escape(text)
        parts.append('<p>' + ('<strong>' + body + '</strong>' if bold else body) + '</p>')
    return ''.join(parts) + '</section>'


def suggest_block(generate, message, answers):
    if sum(map(len, answers.values())) > 4000:
        raise Blocked("Сократите ответы для подсказки Qwen.")
    # Keep placement instructions separate. Only numbered, verbatim snippets
    # can become body text. The model never supplies HTML or rewrites facts.
    sources = [v for k, v in answers.items()
               if not k.startswith(("Где и что", "На какой", "Какой конкретно", "Какую кнопку"))]
    if not sources:
        sources = re.split(r"(?<=[.!?;:])\s+|\n+", message)[1:]
    facts = [part.strip() for v in sources for part in re.split(r"(?<=[.!?;])\s+|\n+", v)
             if part.strip() and not re.match(r"(?i)^(выделите|добавьте|поместите|вставьте)\b", part.strip())]
    if not facts:
        if re.search(r"расписани|час[ыа] работы|график", message, re.I):
            return dict(question="В какие дни и часы вы работаете? Укажите также выходные.")
        return dict(question="Какой текст нужно показать посетителям? Укажите его в ответах или заполните блок вручную.")
    options = dict(enumerate(facts, 1))
    result = generate(PROMPT, dict(request=message, facts=options), ["title", "rows", "bold", "question"])
    question = result["question"].strip()
    if question:
        if not re.fullmatch(r"[^<>?\x00-\x1f]{4,239}\?", question):
            raise Blocked("Уточните содержание блока вручную.")
        return dict(question=question)

    def indices(raw):
        if not re.fullmatch(r"[1-9]\d{0,3}(?:,\s*[1-9]\d{0,3}){0,7}", raw.strip()):
            raise Blocked("Не удалось выбрать строки. Проверьте текст вручную.")
        ids = [int(i) for i in raw.split(",")]
        if len(set(ids)) != len(ids) or not set(ids) <= options.keys():
            raise Blocked("Не все строки совпадают с заявкой.")
        return ids

    title = result["title"].strip()
    rows = indices(result["rows"])
    bold = set(indices(result["bold"])) if result["bold"].strip() else set()
    if re.search(r"[\d\n]", title) or not bold.issubset(rows):
        raise Blocked("Проверьте заголовок и выделенные строки.")
    value = "\n".join([title] + [("* " if i in bold else "") + options[i] for i in rows])
    parse_block(value)
    return dict(value=value)
