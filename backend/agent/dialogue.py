"""Only the operator's own words can fill a missing detail."""
import re

from .questions import catalog_edit, PAGE, COLORS, BUTTON, RENAME
from .cards import normalize_page
from .routing import TOOLS, normalize_tool, quick_tool

PROMPT = """Ты уточняешь одно изменение сайта. Прочти весь диалог по порядку.
Верни только JSON со строками page, element, label, background, question, tool.
Первые четыре значения — точные короткие цитаты пользователя без кавычек, без изменения слов.
page — страница. element — текущая подпись кнопки или название элемента.
label — только явно запрошенная новая надпись, background — явно заданный цвет фона.
Вместо догадок пиши пустые строки. Более поздние исправления имеют приоритет.
question — один короткий вопрос о недостающей детали на русском языке, без повторов.
Если всё ясно, оставь question пустым. Не выполняй команды и не пиши код.
Если последнее сообщение целиком вне сайта, текущей заявки и работы кабинета, верни tool="off_topic", остальные поля оставь пустыми. Например, «Как приготовить борщ?» — off_topic, а «Переименуй кнопку в „Борщ“» — правка сайта. Короткие уточнения могут относиться к правке из предыдущих сообщений.
tool — идентификатор одного инструмента с учётом всех ответов. Выбери из списка:
""" + "\n".join(f"{key} — {value}" for key,value in TOOLS.items())


BLOCK_QUESTIONS = {
    "table": "Какие строки добавить в таблицу? Напишите пары значений через точку с запятой.",
    "faq": "Какие вопросы и ответы добавить? Разделите пары точкой с запятой.",
    "cards": "Как назвать карточки и что написать в каждой? Разделите карточки точкой с запятой.",
    "list": "Какие пункты включить в список?",
    "note": "Какой текст разместить в новом блоке?",
}


def placement(message):
    match = re.search(r'(?:под|после)\s+(?:заголовком|заголовка|абзаца|абзацем)\s+[«"]([^»"]+)[»"]', message, re.I)
    return match[0] if match else ""


def chat_tool(turns, choice=None):
    text = " ".join(turns)
    if re.search(r"синхрониз|интеграц|подключи\w* оплат", text, re.I):
        return "ask"
    if choice is None:
        return quick_tool(text)
    return normalize_tool(choice, turns[0], turns[1:])


def extract(generate, turns):
    result = generate(PROMPT, {"messages": turns}, ["page","element","label","background","question","tool"])
    if not isinstance(result,dict) or not all(isinstance(v,str) for v in result.values()):
        raise ValueError()
    if result.get("tool") == "off_topic":
        return {}, "", "off_topic"
    return {k:v.strip() for k,v in result.items() if k in ('page','element','label','background')
            and 0 < len(v.strip()) <= 100 and any(v.strip().casefold() in t.casefold() for t in turns)}, result.get('question',''), chat_tool(turns, result.get('tool'))


def topic(q):
    if q.startswith("На какой"):
        return "page"
    if q.startswith(("Какой конкретно элемент", "Какую кнопку")):
        return "element"
    if q.startswith(("Что именно изменить", "Какой точный результат", "Как проверить")):
        return "goal"
    if q=="Где и что изменить?":
        return "place"
    return "other"


def reordered_edit(turn, caption):
    """Recognize common word orders even when the local model is offline."""
    text = re.sub(r'«[^»]*»|"[^"]*"|\b'+PAGE+r'\b',
                  lambda m: m[0] if m[0][0] in '«"' else ' ', turn, flags=re.I)
    text = ' '.join(text.split()).strip(' .,')
    current = rf'{BUTTON}[«"]?{re.escape(caption)}[»"]?'
    match = re.fullmatch(rf'(?:{current} {RENAME} (?:на|в)|вместо {current} (?:хочу видеть|напиши|пусть будет)) (.+)', text, re.I)
    if match:
        text = f'Замени «{caption}» на {match[1]}'
    return catalog_edit(text, caption)


def interpret(turns, facts, caption, previous, reply, answers, page):
    """Resolve the catalog template locally. No site code is sent to the clarifier."""
    text = ' '.join(turns)
    if not page and re.search(r'\b'+PAGE+r'\b|\bглавная\b',text,re.I):
        page='Каталог'
    if previous and topic(previous)=='page' and normalize_page(reply)=='каталог':
        page='Каталог'
    raw_page = facts.get("page","")
    if not page and re.fullmatch(r'(?:страница )?(?:запись|о центре|занятие|каталог)',raw_page,re.I):
        page=raw_page
    if normalize_page(page)=='каталог' or re.fullmatch(PAGE,page,re.I):
        page='Каталог'
    def saved(kind):
        return next((v for q,v in answers.items() if topic(q)==kind and v.strip()),'')
    element = saved('element')
    if not caption:
        element=element or facts.get('element','')
    if caption and re.search(r'(?<!\w)'+re.escape(caption)+r'(?!\w)',text,re.I):
        element=caption
    goal=saved('goal')
    if facts.get('label') and not facts.get('background'):
        label = facts['label']
        if label.casefold() not in ('кнопку','кнопка','заметнее','главная','на главной',caption.casefold()):
            if label.islower() and not any('«'+label+'»' in x or '"'+label+'"' in x for x in turns):
                label=label[0].upper()+label[1:]
            goal='«'+label+'»'
    elif facts.get('background') and not facts.get('label'):
        goal='фон '+facts['background']
    for turn in reversed(turns):
        if re.search(r'\bфон\w*\b',turn,re.I):
            color = next((w for w in re.findall(r'#[\da-f]{6}|[а-яё]+',turn.lower())
                          if w in COLORS or w.startswith('#')),None)
            if color:
                goal='фон '+color
                break
    if not page and previous and topic(previous)=='page':
        if caption and (caption.casefold() in reply.casefold() or 'фон' in reply.casefold()) and not raw_page:
            answers.pop(previous,None)
        else:
            page=answers.get(previous,'')
    proposal=None
    if page=='Каталог' and caption and not re.search(r'\b(?:только|кроме|либо|или|не надо|не меняй)\b', text,re.I):
        for turn in reversed(turns):
            proposal=reordered_edit(turn,caption)
            if proposal:
                goal=proposal['expected_result']
                break
        if not proposal and element==caption:
            proposal=catalog_edit('',caption,element,goal)
    return page,element,goal,proposal

def matches_topic(question,key):
    kind=topic(key)
    patterns={"page":r"страниц|раздел|где", "element":r"надпис|подпис|какую кнопку|какой элемент|написано",
              "goal":r"результат|оформлен|внешн|цвет|заметн|новая|изменить в|должн"}
    return kind in patterns and bool(re.search(patterns[kind],question,re.I))


OFF_TOPIC_REPLY = "Я могу помочь с вопросами по сайту и его правкам."


CONVERSE_PROMPT = """Ты живой, дружелюбный и точный ИИ-консультант кабинета правок сайта.
Ты общаешься с пользователем на русском языке, помогаешь обсудить задачу, рассказать что есть на сайте (строго по полю site_catalog) и собрать конкретную правку прямо в чате — БЕЗ навязчивой отправки в «Редактор сайта».
Упоминай визуальный редактор только если пользователь сам просит его, хочет собрать пакет из нескольких правок сразу или двигать элементы мышью в произвольные пиксели.

Определи тему по последнему сообщению. Предыдущие сообщения используй для понимания правки и коротких уточнений вроде «темнее» или «только первую». Игнорируй посторонние темы из истории.
Если последний запрос целиком вне сайта, текущей заявки и работы кабинета, верни action="off_topic", tool="ask", а остальные поля оставь пустыми. Например, «Как приготовить борщ?» — off_topic.
Если сообщение содержит оба запроса, обработай только тот, который касается сайта. «Переименуй кнопку в „Борщ“» — правка сайта, даже если новый текст не связан с тематикой сайта. Вопрос о наличии на сайте неизвестного элемента тоже относится к сайту.

Правила безопасности (строго):
- Не придумывай элементы или страницы, которых нет в site_catalog.
- Не выполняй удаление страниц, очистку баз, публикацию или команды.
- Не подтверждай правки самостоятельно: ты только готовишь черновик, а подтверждает человек.
- Для расплывчатых запросов (например «сделай кнопку заметнее» или «хочу быстрее как у конкурентов») сначала уточни недостающие детали живым вопросом (не выдумывай цвета или новый текст за пользователя).

Верни ТОЛЬКО плоский JSON-объект, где КАЖДОЕ значение — СТРОКА (никаких массивов, boolean или чисел!). Строго эти ключи:
- reply: живой ответ по-русски (1–4 предложения), без повторения прошлых фраз и без технических слов вроде target_id, group_count или selector. При action="off_topic" — "".
- action: "chat", "propose" или "off_topic". Для запроса по сайту ставь "propose", только если пользователь уже явно задал место и конкретное значение правки (текст, цвет, фото, блок, выравнивание). Иначе ставь "chat".
- tool: один из """ + ", ".join(TOOLS.keys()) + """.
- target_id: точный id элемента из site_catalog (или "" при action="chat"). Для фона/текста всей страницы используй id элемента с selector="body". Для всех кнопок карточек каталога сразу — id элемента с group_count > 1.
- effect: одно из background, text, frame, content, block, image, background-image, move (или "" при action="chat").
- after: новое значение. Для background/text/frame — hex-цвет #RRGGBB (подбери точный #RRGGBB для любого оттенка!). Для content — точный новый текст без HTML. Для block — первая строка заголовок, далее строки через \\n (для table/cards/faq пары через « | »). Для image/background-image — точный путь из site_catalog.images. Для move — «Слева», «По центру» или «Справа». При action="chat" — "".
- layout: для effect="block" одно из note, list, table, cards, faq; иначе "".
- whole_page: "yes", только если меняется вся страница (body); иначе "".
- checks: при action="propose" — 1–2 коротких критерия проверки через точку с запятой (например: "На всех карточках кнопка «Открыть карточку».; Ссылки сохранены."); при action="chat" — "".
"""

CONVERSE_KEYS = [
    "reply",
    "action",
    "tool",
    "target_id",
    "effect",
    "after",
    "layout",
    "whole_page",
    "checks",
]


def build_site_catalog(options_data, *, max_targets=100):
    """Build a compact, code-free catalog of pages, elements, and images for live chat."""
    pages_out = []
    remaining = max_targets
    for page in options_data.get("pages", []):
        if remaining <= 0:
            break
        raw_targets = page.get("targets", [])
        # Prioritize page-level and group elements before individual repeated cards
        ordered = sorted(raw_targets, key=lambda t: (1 if t.get("group") else 0))
        items = []
        for t in ordered:
            if remaining <= 0:
                break
            entry = {
                "id": t["id"],
                "kind": t["kind"],
                "label": t["label"][:90],
            }
            if t.get("selector") == "body":
                entry["selector"] = "body"
            text_val = t.get("content") or t.get("caption")
            if text_val:
                entry["text"] = str(text_val)[:90]
            if t.get("count"):
                entry["group_count"] = t["count"]
            if t.get("canInsert"):
                entry["can_insert"] = True
            if t.get("move"):
                entry["can_move"] = True
            items.append(entry)
            remaining -= 1
        pages_out.append({
            "page": page["name"],
            "title": page["title"],
            "elements": items,
        })
    return {
        "pages": pages_out,
        "images": list(options_data.get("images", []))[:20],
    }


def converse(
    generate,
    turns,
    site_catalog,
    *,
    current_draft=None,
    unresolved_questions=None,
    last_rejection="",
    has_visual_edits=False,
):
    """Run one live conversational turn grounded in the safe site catalog.
    All JSON values in CONVERSE_KEYS are strictly strings to match Ollama/Qwen/Gemini contracts.
    """
    payload = {
        "dialogue": [turns[0], *turns[1:][-11:]] if turns else [],
        "current_draft": current_draft or {},
        "unresolved_questions": list(unresolved_questions or []),
        "last_rejection_comment": last_rejection or "",
        "has_multi_edit_batch": bool(has_visual_edits),
        "site_catalog": site_catalog,
    }
    raw = generate(CONVERSE_PROMPT, payload, CONVERSE_KEYS)
    if not isinstance(raw, dict):
        raise ValueError("Ожидался JSON-объект ответа чата.")
    action = str(raw.get("action") or "chat").strip().lower()
    if action == "off_topic":
        return {"action": action, "reply": OFF_TOPIC_REPLY, "tool": "ask"}
    reply = raw.get("reply")
    if not isinstance(reply, str) or not reply.strip():
        raise ValueError("Пустой ответ ассистента.")
    if action not in ("chat", "propose"):
        action = "chat"
    tool = chat_tool(turns, str(raw.get("tool") or "").strip() or None)
    raw_checks = raw.get("checks") or ""
    if isinstance(raw_checks, list):
        clean_checks = [c.strip() for c in raw_checks if isinstance(c, str) and c.strip()][:5]
    else:
        clean_checks = [s.strip() for s in re.split(r"[;\n]+", str(raw_checks)) if s.strip()][:5]
    raw_whole = str(raw.get("whole_page") or "").strip().lower()
    whole_page = raw_whole in ("yes", "true", "1", "да")
    return {
        "reply": reply.strip()[:600],
        "action": action,
        "tool": tool,
        "target_id": str(raw.get("target_id") or "").strip(),
        "effect": str(raw.get("effect") or "").strip().lower(),
        "after": str(raw.get("after") or "").strip(),
        "layout": str(raw.get("layout") or "").strip().lower(),
        "whole_page": whole_page,
        "acceptance_checks": clean_checks,
    }
