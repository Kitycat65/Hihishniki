"""Resolve a single draft from operator text. Only local code sees the site."""
import re

from agent.blocks import parse_block, paired_draft
from agent.cards import Blocked, forbidden
from agent.dialogue import BLOCK_QUESTIONS
from agent.questions import COLORS, catalog_edit
from app.services.placement import placements
from app.services.visual import options, images

TITLES = {"table":"Расписание", "faq":"Вопросы и ответы", "list":"Список",
          "cards":"Карточки", "note":"Объявление"}
LABELS = {"content":"Заменить текст", "move":"Переместить элемент", "image":"Вставить изображение",
          "background-image":"Фото на фон",
          "background":"Изменить фон", "text":"Изменить цвет текста", "frame":"Добавить рамку"}
QUOTES = r'[«„"]([^»“”"]+)[»“”"]'


def normalize_acceptance_checks(checks, *, max_items=20, max_length=400):
    """Validate and deduplicate operator-supplied acceptance criteria."""
    if not checks:
        return []
    cleaned = []
    seen = set()
    for raw in checks:
        if not isinstance(raw, str):
            raise Blocked("Критерии проверки должны быть текстом.")
        item = " ".join(raw.split())
        if not item:
            continue
        if len(item) > max_length:
            raise Blocked(f"Критерий проверки не должен превышать {max_length} символов.")
        if forbidden(item):
            raise Blocked("Удаление, публикация и команды недоступны.")
        key = item.casefold()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(item)
        if len(cleaned) > max_items:
            raise Blocked(f"Можно указать не более {max_items} критериев проверки.")
    return cleaned


def merge_acceptance_checks(existing, defaults):
    """Keep explicit operator criteria first; fall back to defaults when none exist."""
    base = normalize_acceptance_checks(existing)
    if base:
        return base
    return normalize_acceptance_checks(defaults)


def contains(text, phrase):
    return bool(phrase and re.search(r'(?<!\w)'+re.escape(phrase)+r'(?!\w)', text, re.I))


def find_target(pages, tool, location, facts):
    """Match literal text first. Never choose between repeated labels by DOM order."""
    quoted = re.findall(QUOTES, location)
    clean = re.sub(QUOTES, " ", location)
    page_names = [p for p in pages if contains(clean,p["name"])]
    if not page_names and re.search(r"\b(?:на главн(?:ой|ую)|главная|в каталоге)\b", clean, re.I):
        page_names = [p for p in pages if p["name"]=="index.html"]
        if not page_names:
            return None, "Как называется файл главной страницы?"
    if not page_names:
        page_names = [p for p in pages if p["name"]!=p["title"] and
                      contains(clean, "на странице "+p["title"])]
    if len(page_names)>1:
        return None, "На какой одной странице сделать правку?"
    # Явный запрос на фон всей страницы / всего сайта -> элемент body
    if tool == "style" and re.search(
        r"задн\w*\s+фон|фон\w*\s+(?:всей\s+|всего\s+)?(?:сайт|страниц)|весь\s+(?:сайт|фон)|вс[еёю]\s+страниц",
        clean,
        re.I,
    ):
        target_pages = page_names or ([p for p in pages if p["name"] == "index.html"] or pages[:1])
        body_matches = [
            (p, it) for p in target_pages for it in p["targets"] if it.get("selector") == "body"
        ]
        if len(body_matches) == 1:
            return body_matches[0], ""
    # Точечная кнопка конкретной карточки каталога (например: «первой кнопки из основ Python»)
    if tool == "content" and re.search(r"\bкнопк\w*", clean, re.I):
        card_buttons = [
            (p, it)
            for p in (page_names or pages)
            for it in p["targets"]
            if it.get("lesson_id") is not None and it.get("kind") == "Кнопка"
        ]
        if card_buttons:
            stop = {"первой", "страницы", "занятие", "мастер", "класс", "партнёра", "партнера"}
            def lesson_score(pair):
                title = pair[1]["label"].split("·", 1)[-1].casefold()
                toks = [t for t in re.findall(r"[a-zA-Zа-яА-ЯёЁ0-9]+", title) if len(t) >= 4 and t not in stop]
                return sum(1 for t in toks if t in clean.casefold() or t[:5] in clean.casefold())
            scored = [(lesson_score(pair), pair) for pair in card_buttons]
            best = max((s for s, _ in scored), default=0)
            by_lesson = [pair for s, pair in scored if best > 0 and s == best]
            if len(by_lesson) == 1:
                return by_lesson[0], ""
            if not by_lesson and re.search(r"\bперв(?:ой|ую|ая)\b", clean, re.I):
                first_btn = next((pair for pair in card_buttons if pair[1].get("lesson_id") == 1), None)
                if first_btn:
                    return first_btn, ""
    candidates=[]
    insert = tool in TITLES or tool=="image"
    for page in page_names or pages:
        for item in page["targets"]:
            if item.get("count") or item.get("group") or item["selector"].startswith("#lesson"):
                continue
            if insert and not item.get("canInsert") or tool=="content" and not item.get("content"):
                continue
            if re.search(r'\bзаголов\w*', clean,re.I) and item["kind"]!="Заголовок":
                continue
            if re.search(r'\bкнопк\w*',clean,re.I) and item["kind"]!="Кнопка":
                continue
            candidates.append((page,item))
    def literal(item):
        return " ".join((item.get("content") or item["label"]).split())
    if len(quoted)>1:
        return None, "Вижу несколько названий. Выберите один элемент на сайте."
    original = quoted[0] if quoted else ""
    if original:
        matches=[pair for pair in candidates if literal(pair[1]).casefold()==original.casefold()]
    else:
        matches=[pair for pair in candidates if contains(location,literal(pair[1]))]
        if not matches and facts.get("element"):
            matches=[pair for pair in candidates if literal(pair[1]).casefold()==facts["element"].casefold()]
        if not matches and page_names and (insert or re.search(r'\bзаголов\w*',clean,re.I)):
            if not re.search(r'\b(?:под|после)\s+(?!заголовком\s*$)',clean.strip(),re.I):
                matches=[pair for pair in candidates if pair[1]["selector"].endswith("h1:nth-of-type(1)")]
    if len(matches)==1:
        return matches[0], ""
    if matches:
        names=list(dict.fromkeys(p["name"] for p,_ in matches))
        if len(names)>1:
            return None, "Нашёл несколько совпадений. На какой странице сделать правку? "+", ".join(names[:6])
        return None, "На странице несколько совпадений. Укажите точную надпись или выберите место на сайте."
    return None, ("После какого заголовка или абзаца вставить блок?" if insert else
                  "Как сейчас подписан нужный элемент? Напишите его текст или выберите на сайте.")


def block_value(tool, request, raw, generate):
    rows=[s.strip() for s in re.split(r'[;\n]+',raw) if s.strip()]
    if not rows or len(rows)>8:
        raise Blocked(BLOCK_QUESTIONS[tool])
    heading=TITLES[tool]
    if tool=="table" and not re.search(r'расписани|график|часы работы',request,re.I):
        heading="Таблица"
    if tool in ("table","cards","faq"):
        pairs=[]
        for row in rows:
            parts=re.split(r'\s*\|\s*|(?<=\?)\s+|:\s+|\s+[—–-]\s+|\s+(?=\d)',row,maxsplit=1)
            if len(parts)!=2 or (tool=="faq" and not parts[0].endswith("?")):
                if generate:
                    draft=paired_draft(generate,request,rows,tool)
                    if "value" in draft:
                        return draft["value"]
                raise Blocked("Напишите строки в формате «Название | Значение», каждую с новой строки.")
            pairs.append(" | ".join(parts))
        rows=pairs
    value="\n".join([heading,*rows])
    parse_block(value,tool)
    return value


def plan_photo(files, path, location, existing_checks=None):
    """Resolve the placement of an asset selected by the operator."""
    catalog = options(files)
    pages = catalog["pages"]
    background = bool(re.search(r"\b(?:фон(?:а|е|ом|ов(?:ый|ое|ую))?|подложк\w*)\b", location, re.I))
    effect = "background-image" if background else "image"
    result = dict(tool="image", photo_location=location, photo_effect=effect)

    if background:
        selected_pages = [p for p in pages if contains(location, p["name"]) or contains(location, p["title"])]
        if not selected_pages and re.search(r"\b(?:главн\w*|каталог\w*)\b", location, re.I):
            selected_pages = [p for p in pages if p["name"] == "index.html"]
        if re.search(r"\b(?:блок\w*|элемент\w*|карточк\w*|секци\w*|шапк\w*|подвал\w*|заголов\w*|абзац\w*|кнопк\w*|меню)\b", location, re.I):
            found, question = find_target(selected_pages or pages, "style", location, {})
            if not found:
                question = "Как называется элемент, которому нужен фон? Можно выбрать его на сайте."
        else:
            choices = selected_pages or pages
            found = (choices[0], next(t for t in choices[0]["targets"] if t["selector"] == "body")) if len(choices) == 1 else None
            question = "На какой странице поставить фото фоном? Например, «на фоне главной страницы»."
    elif re.search(r"\b(?:после|под|заголов\w*|абзац\w*)\b", location, re.I) or re.search(QUOTES, location):
        found, question = find_target(pages, "image", location, {})
    else:
        found = None
        question = "Куда поставить фото? Напишите «под заголовком „Каталог занятий“» или «на фон главной страницы»."

    if not found or found[1]["kind"] == "Изображение":
        return dict(result, need="location", question=question or "Выберите место для фотографии в редакторе.")
    page, item = found
    title = "Установить фото как фон" if background else "Вставить фото"
    change = title + (" · «" if background else " после «") + item["label"] + "»."
    return dict(result, need="location", card=dict(
        operation="visual", visual=dict(target=item["id"], revision=catalog["revision"], effect=effect),
        page=page["title"], files=[page["name"]], title=title,
        before=item["kind"] + " · " + item["label"], after=path, change=change, expected_result=change,
        acceptance_checks=merge_acceptance_checks(
            existing_checks,
            ["Проверьте фото на странице «" + page["title"] + "».", "Проверьте читаемость текста и сохранность ссылок."],
        ),
    ))


def plan(files, tool, request, reply, prior, facts, generate=None, existing_checks=None):
    """Carry unresolved location and value separately across clarification turns."""
    if re.search(r'\b(?:и|заодно|также)\s+(?:добав|замен|перенес|измен|помен|переимен|сдела|передвин)',request,re.I):
        return None
    if tool=="ask" or re.search(r'\b(?:кроме|везде|на всех|на нескольких|сразу на|не меняй|не надо|либо|или)\b',request,re.I):
        return None
    data=dict(prior)
    data["tool"]=tool
    def ask(need, question):
        return dict(data,need=need,question=question)
    location=data.get("location",request)
    raw=data.get("raw","")
    if prior and reply:
        if reply.casefold() in ("не знаю","не уверен","не понял","?", "отмена"):
            return ask(prior["need"],"Уточните правку или выберите место вручную в редакторе.")
        if prior["need"]=="location":
            if re.findall(QUOTES,location) and not re.search(r"\.html?\b|на главн|в каталоге",reply,re.I):
                location=re.sub(QUOTES,lambda _: "«"+reply.strip('«»"')+"»", location,count=1)
            else:
                location+=" "+reply
        else:
            raw=reply.strip()
    if not prior:
        if reply:
            location = f"{location} {reply}".strip()
        if tool=="image":
            location=re.sub(QUOTES,lambda m: m[1] if m[1] in images(files) else m[0],request)
        if tool in TITLES:
            parts=re.split(r':\s+|\n',request,maxsplit=1)
            if len(parts)==2:
                location,raw=parts
        if tool=="content":
            pair=re.search(QUOTES+r'\s+(?:на|в)\s+'+QUOTES,request,re.I)
            if pair:
                raw=pair[2]
                location=request[:pair.start(2)-1]+request[pair.end():]
            elif (new:=re.search(r'\b(?:на|в)\s+'+QUOTES,request,re.I)):
                raw=new[1]
                location=request[:new.start()]+request[new.end():]
            elif facts.get("label") and facts["label"]!=facts.get("element") and re.search(
                    r'(?i)\b(?:на|в|вместо|напиши\w*|назови\w*)\s+',request):
                raw=facts["label"]
    if len(location)>5000:
        return None
    data.update(location=location,raw=raw)
    if tool == "image" and re.search(r"\b(?:фон(?:а|е|ом|ов(?:ый|ое|ую))?|подложк\w*)\b", location, re.I):
        available = images(files)
        paths = [path for path in available if contains(raw or location, path)]
        if len(paths) == 1:
            photo_plan = plan_photo(files, paths[0], location, existing_checks=existing_checks)
            if photo_plan.get("card"):
                return photo_plan
    catalog=options(files)
    found,question=find_target(catalog["pages"],tool,location,facts)
    if not found:
        return ask("location",question)
    page,item=found
    name=page["name"]
    effect=tool
    visual=dict(target=item["id"],revision=catalog["revision"])
    if tool in TITLES:
        if not raw:
            return ask("value",BLOCK_QUESTIONS[tool])
        try:
            value=block_value(tool,request,raw,generate)
        except Blocked as exc:
            return ask("value",str(exc))
        except (ValueError, KeyError, RuntimeError, OSError):
            return ask("value","Не удалось разделить строки. Напишите пары через |.")
        effect="block"
        visual["layout"]=tool
    elif tool=="content":
        value=raw.strip().strip('«»"')
        if not value or value==item["content"].strip() or re.search(r'[<>\x00-\x1f]',value) or len(value)>400:
            return ask("value","Какой новый текст поставить вместо «"+item["label"]+"»?")
    elif tool=="style":
        text=(raw or location).lower().replace("ё","е")
        colors={k.replace("ё","е"):v for k,v in COLORS.items()}
        values={colors.get(w,w.upper()) for w in re.findall(r'#[\da-f]{6}\b|[а-я]+',text)
                if w in colors or w.startswith("#")}
        parts=[key for key,pattern in (("background",r'\bфон\w*'),("frame",r'\bрамк\w*'),("text",r'цвет текста|цвет надписи'))
               if re.search(pattern,location+" "+raw,re.I)]
        if not parts and item.get("selector") == "body":
            parts = ["background"]
        if len(values)!=1 or len(parts)!=1:
            return ask("value","Что покрасить и в какой цвет? Например, «синий фон» или «цвет текста #225588».")
        effect,value=parts[0],values.pop()
    elif tool=="move":
        dest=raw or location
        direction=[i for i,words in enumerate(("слева|влево","по центру|в центр","справа|вправо"))
                   if re.search(r'\b(?:'+words+r')\b',dest,re.I)]
        move=next((m for _,m,_,_ in placements(files[name],page["targets"],item)),None)
        if not move or move["menu"] or len(direction)!=1:
            return ask("value","Где разместить элемент — слева, по центру или справа? Для точного переноса выберите место на сайте.")
        value=next((c["value"] for c in move["choices"] if c["slot"]==move["slot"] and c["align"]==direction[0]),None)
        if not value:
            return ask("value","Элемент уже на этом месте. Как его передвинуть?")
    elif tool=="image":
        available=images(files)
        paths=[path for path in available if contains(raw or location,path)]
        if len(paths)!=1:
            return ask("value","Какое изображение вставить? "+(", ".join(available[:6]) or "Загрузите файл через редактор."))
        value=paths[0]
    else:
        return None
    visual["effect"]=effect
    label=item["label"]
    title=("Добавить блок «"+value.splitlines()[0]+"»" if effect=="block" else LABELS[effect])
    change=title+(" после «" if effect in ("image","block") else " · «")+label+"»"
    result=change+". "+value
    target_files=["catalog.js"] if (effect=="content" and item.get("catalog_field")) else [name]
    card=dict(operation="visual",visual=visual,page=page["title"],files=target_files,title=title,
              before=item["kind"]+" · "+label,after=value,change=change,expected_result=result,
              acceptance_checks=merge_acceptance_checks(
                  existing_checks,
                  ["Проверить результат на странице «"+page["title"]+"».",
                   "Соседние элементы и адреса ссылок сохранены."],
              ))
    return dict(data,need="value",card=card)


def resolve_chat_proposal(files, proposal, *, training=False, existing_checks=None):
    """Strictly validate a live-chat LLM proposal against the site's actual catalog."""
    if not isinstance(proposal, dict) or proposal.get("action") != "propose":
        return None
    effect = str(proposal.get("effect") or "").strip().lower()
    raw_after = str(proposal.get("after") or "").strip()
    target_id = str(proposal.get("target_id") or "").strip()
    if not effect or not raw_after or not target_id or forbidden(raw_after):
        return None

    catalog = options(files)
    found = None
    for page in catalog["pages"]:
        for item in page["targets"]:
            if item["id"] == target_id:
                found = (page, item)
                break
        if found:
            break
    if not found:
        return None

    page, item = found
    name = page["name"]
    label = item["label"]
    visual = dict(target=item["id"], revision=catalog["revision"], effect=effect)
    model_checks = proposal.get("acceptance_checks") or []
    preferred_checks = existing_checks or model_checks

    if effect in ("background", "text", "frame"):
        if item.get("kind") == "Изображение" and effect != "frame":
            return None
        norm = raw_after.lower().replace("ё", "е")
        color_map = {k.replace("ё", "е"): v for k, v in COLORS.items()}
        if re.fullmatch(r"#[0-9a-f]{6}", raw_after, re.I):
            value = raw_after.upper()
        elif norm in color_map:
            value = color_map[norm]
        else:
            return None
        title = f"{LABELS[effect]} · {label}"
        change = f"{LABELS[effect]} · «{label}» → {value}."
        expected = f"На странице «{page['title']}»: {change}"
        return dict(
            operation="visual", visual=visual, page=page["title"], files=[name],
            title=title[:160], before=f"{item['kind']} · {label}", after=value,
            change=change, expected_result=expected,
            acceptance_checks=merge_acceptance_checks(
                preferred_checks,
                [expected, "Остальные элементы и адреса ссылок сохранены."],
            ),
        )

    if effect == "content":
        value = raw_after.strip().strip('«»"')
        if not value or len(value) > 400 or re.search(r"[<>\x00-\x1f]", value):
            return None
        if item.get("count"):
            if training and name == "index.html" and item.get("kind") == "Кнопка":
                caption = item.get("caption") or item.get("text") or ""
                cat_card = catalog_edit("", caption, caption, f"«{value}»")
                if cat_card:
                    cat_card["acceptance_checks"] = merge_acceptance_checks(
                        preferred_checks, cat_card["acceptance_checks"]
                    )
                    return cat_card
            members = [
                t for t in page["targets"]
                if not t.get("count") and t.get("group") == item["selector"] and t.get("content")
            ]
            if not members:
                return None
            primary = members[0]
            if value == primary["content"].strip():
                return None
            if primary.get("catalog_field") and ("{" in value or "}" in value):
                return None
            if primary.get("lesson_id") is not None and ("{" in value or "}" in value):
                return None
            extra_ids = [
                t["id"] for t in members[1:16]
                if t.get("kind") == primary.get("kind") and t.get("content") == primary.get("content")
            ]
            visual["target"] = primary["id"]
            if extra_ids:
                visual["copies"] = extra_ids
            target_files = ["catalog.js"] if primary.get("catalog_field") else [name]
            count_total = 1 + len(extra_ids)
            title = f"Изменить текст · {label}"
            change = f"{primary['kind']} · «{label}» ({count_total} шт.). Заменить текст на «{value}»."
            expected = f"На странице «{page['title']}» виден текст «{value}» ({count_total} шт.)."
            return dict(
                operation="visual", visual=visual, page=page["title"], files=target_files,
                title=title[:160], before=f"{primary['kind']} · {primary['label']}", after=value,
                change=change, expected_result=expected,
                acceptance_checks=merge_acceptance_checks(
                    preferred_checks,
                    [expected, "Остальные элементы и адреса ссылок сохранены."],
                ),
            )
        if not item.get("content"):
            return None
        if value == item["content"].strip():
            return None
        if item.get("catalog_field") and ("{" in value or "}" in value):
            return None
        target_files = ["catalog.js"] if item.get("catalog_field") else [name]
        title = f"Изменить текст · {label}"
        change = f"{item['kind']} · «{label}». Заменить текст на «{value}»."
        expected = f"На странице «{page['title']}» виден текст «{value}»."
        return dict(
            operation="visual", visual=visual, page=page["title"], files=target_files,
            title=title[:160], before=f"{item['kind']} · {label}", after=value,
            change=change, expected_result=expected,
            acceptance_checks=merge_acceptance_checks(
                preferred_checks,
                [expected, "Остальные элементы и адреса ссылок сохранены."],
            ),
        )

    if effect == "block":
        layout = str(proposal.get("layout") or "note").strip().lower()
        if not item.get("canInsert") or layout not in TITLES:
            return None
        try:
            parse_block(raw_after, layout)
        except Blocked:
            return None
        visual["layout"] = layout
        heading = raw_after.splitlines()[0]
        title = f"Добавить блок «{heading}»"
        change = f"Разместить блок «{heading}» после «{label}»."
        expected = f"Под «{label}» на странице «{page['title']}» виден блок «{heading}»."
        return dict(
            operation="visual", visual=visual, page=page["title"], files=[name],
            title=title[:160], before=f"{item['kind']} · {label}", after=raw_after,
            change=change, expected_result=expected,
            acceptance_checks=merge_acceptance_checks(
                preferred_checks,
                [expected, "Остальной текст и ссылки сохранены."],
            ),
        )

    if effect in ("image", "background-image"):
        if raw_after not in images(files):
            return None
        if effect == "image" and not item.get("canInsert"):
            return None
        if effect == "background-image" and item.get("kind") == "Изображение":
            return None
        title = f"{LABELS[effect]} · {label}"
        change = (
            f"Установить {raw_after} фоном для «{label}»."
            if effect == "background-image"
            else f"Разместить {raw_after} после «{label}»."
        )
        expected = f"На странице «{page['title']}»: {change}"
        return dict(
            operation="visual", visual=visual, page=page["title"], files=[name],
            title=title[:160], before=f"{item['kind']} · {label}", after=raw_after,
            change=change, expected_result=expected,
            acceptance_checks=merge_acceptance_checks(
                preferred_checks,
                [expected, "Текст читаем, ссылки сохранены."],
            ),
        )

    if effect == "move":
        move = next((m for _, m, _, _ in placements(files[name], page["targets"], item)), None)
        if not move:
            return None
        choice = next((c["value"] for c in move["choices"] if c["value"].casefold() == raw_after.casefold()), None)
        if not choice:
            direction = [
                i for i, words in enumerate(("слева|влево", "по центру|в центр", "справа|вправо"))
                if re.search(r"\b(?:" + words + r")\b", raw_after, re.I)
            ]
            if len(direction) == 1 and not move["menu"]:
                choice = next(
                    (c["value"] for c in move["choices"] if c["slot"] == move["slot"] and c["align"] == direction[0]),
                    None,
                )
        if not choice:
            return None
        title = f"Переместить · {label}"
        change = f"{item['kind']} · «{label}»: {move['value']} → {choice}."
        expected = f"На странице «{page['title']}» элемент размещён: {choice}."
        return dict(
            operation="visual", visual=visual, page=page["title"], files=[name],
            title=title[:160], before=f"{item['kind']} · {label}", after=choice,
            change=change, expected_result=expected,
            acceptance_checks=merge_acceptance_checks(
                preferred_checks,
                [expected, "Элементы не перекрывают друг друга, ссылки сохранены."],
            ),
        )

    return None
