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
