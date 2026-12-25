"""Build selectable targets from the approved snapshot. Never accept CSS from a client."""
import re
import posixpath
from urllib.parse import quote
from app.services.site_files import extension, site_entry
from html import escape, unescape
from collections import Counter
from html.parser import HTMLParser

from agent.blocks import block_html
from agent.cards import Blocked, corrected_description, filter_fields, year_fields, typo_fields, validate_visual_value
from app.services.git_sandbox import snapshot_hash
from app.services.placement import add_placements, move_html

PAGES = {"index.html": "Каталог", "lesson.html": "Страница занятия",
         "signup.html": "Запись", "about.html": "О центре"}
PAGE_EFFECTS = {"background", "background-image", "text", "frame"}
KINDS = {"a": "Ссылка", "button": "Кнопка", "p": "Текст", "img": "Изображение",
         "label": "Подпись поля", "footer": "Подвал", "li": "Пункт списка",
         "th": "Заголовок столбца", "td": "Ячейка", "span": "Текст",
         **{f"h{i}": "Заголовок" for i in range(1, 7)}}
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


class Elements(HTMLParser):
    """Stable paths for the static HTML. Ignore scripts, styles and empty containers."""
    def __init__(self, source):
        super().__init__()
        self.source = source
        self.lines = [0] + [m.end() for m in re.finditer(r"\n", source)]
        self.stack = []
        self.counts = [Counter()]
        self.containers = []
        self.items = []

    def handle_starttag(self, tag, attrs):
        if not re.fullmatch(r"[a-z][a-z0-9_-]*", tag) or len(self.stack) > 80:
            raise Blocked("Для этой разметки визуальный редактор недоступен.")
        self.counts[-1][tag] += 1
        segment = f"{tag}:nth-of-type({self.counts[-1][tag]})"
        attrs = dict(attrs)
        item = None
        row, col = self.getpos()
        offset = self.lines[row-1] + col
        cur_path = " > ".join([s for _, s, _ in self.stack] + [segment])
        cls_tokens = set((attrs.get("class") or "").split())
        is_container = tag in ("article", "section", "li", "header", "footer", "nav") or (
            tag == "div" and bool(cls_tokens & {"card", "item", "tile", "panel", "box"})
        )
        container_path = self.containers[-1] if self.containers else ""
        if tag in ("input", "select", "textarea") and attrs.get("type") != "hidden":
            field_id = attrs.get("id")
            caption = next((x["text"] for x in self.items if field_id and x.get("field_id")==field_id), "")
            if caption:
                self.items.append(dict(kind="Поле формы", selector=cur_path, text=caption, offset=offset, container=container_path))
        is_named_block = tag == "div" and (attrs.get("class") == "notice" or attrs.get("id") in ("catalog", "lesson"))
        if tag in KINDS or is_named_block:
            if tag == "div" and attrs.get("id") == "catalog":
                kind = "Список"
            elif tag == "div" and attrs.get("id") == "lesson":
                kind = "Блок"
            else:
                kind = KINDS.get(tag, "Объявление")
            if tag == "a" and "button" in cls_tokens:
                kind = "Кнопка"
            path = cur_path
            # Browsers insert tbody around bare rows.
            path = re.sub(r"(table:nth-of-type\(\d+\)) > tr:", r"\1 tr:", path)
            default_text = (
                (attrs.get("alt") or "Фото") if tag == "img"
                else "Список занятий в каталоге" if tag == "div" and attrs.get("id") == "catalog"
                else "Карточка занятия" if tag == "div" and attrs.get("id") == "lesson"
                else ""
            )
            item = dict(kind=kind, selector=path, text=default_text, offset=offset, container=container_path, tag=tag)
            if tag == "label":
                item["field_id"] = attrs.get("for")
            start = offset + len(self.get_starttag_text())
            if tag == "img":
                item["img_span"] = (offset, start)
            # Replace only a single literal text node, never markup or a child element.
            match = re.match(r"([^<>]+)</" + tag + r">", self.source[start:])
            if match and len(match[1]) <= 400 and tag not in VOID:
                item["span"] = (start, start + len(match[1]))
                item["content"] = unescape(match[1])
            if match and tag in ("p","h1","h2","h3","h4","h5","h6"):
                item["insert"] = start + match.end()
            self.items.append(item)
        if tag not in VOID:
            self.stack.append((tag, segment, item))
            self.counts.append(Counter())
            if is_container:
                self.containers.append(cur_path)

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1][0] == tag:
            _, segment, item = self.stack.pop()
            self.counts.pop()
            ended_path = " > ".join([s for _, s, _ in self.stack] + [segment])
            if self.containers and self.containers[-1] == ended_path:
                self.containers.pop()
            if (item is not None and "insert" not in item
                    and tag in ("div", "p", "h1", "h2", "h3", "h4", "h5", "h6", "footer")):
                row, col = self.getpos()
                pos = self.lines[row - 1] + col
                end_pos = pos + len(f"</{tag}>")
                if self.source[pos:end_pos].lower() == f"</{tag}>":
                    item["insert"] = end_pos

    def handle_data(self, data):
        if self.stack:
            item = self.stack[-1][2]
            if item is not None:
                item["text"] += data


def _parse_catalog_lessons(js_source):
    import json as _json
    rows = []
    for match in re.finditer(r'\{[^{}]*?\bid:\s*(\d+)\b[^{}]*?\}', js_source):
        block = match.group(0)
        m_title = re.search(r'\btitle:\s*("(?:[^"\\]|\\.)*")', block)
        m_date = re.search(r'\bdate:\s*("(?:[^"\\]|\\.)*")', block)
        m_room = re.search(r'\broom:\s*("(?:[^"\\]|\\.)*")', block)
        m_price = re.search(r'\bprice:\s*(\d+|"(?:[^"\\]|\\.)*")', block)
        if not m_title:
            continue
        title = _json.loads(m_title[1])
        date = _json.loads(m_date[1]) if m_date else ""
        room = _json.loads(m_room[1]) if m_room else ""
        price = _json.loads(m_price[1]) if m_price else 0
        price_text = "Бесплатно" if price == 0 else (f"{price} ₽" if isinstance(price, int) else str(price))
        rows.append(dict(
            id=int(match[1]), title=title, date=date, room=room,
            meta=f"{date} · {room}" if room else date,
            price=price, price_text=price_text,
        ))
    return rows


def _update_catalog_js(js_source, lesson_ids, field, new_value):
    import json as _json
    raw = new_value.strip()
    if not raw or any(c in raw for c in "<>{}\x00"):
        raise Blocked("Введите обычный текст без HTML-разметки и фигурных скобок.")
    target_ids = {int(i) for i in lesson_ids}
    updated = js_source
    need_str_format = False

    def patch_block(match):
        nonlocal need_str_format
        lid = int(match[1])
        block = match.group(0)
        if lid not in target_ids:
            return block
        if field == "title":
            return re.sub(
                r'(\btitle:\s*)(?:"(?:[^"\\]|\\.)*")',
                lambda m: m[1] + _json.dumps(raw, ensure_ascii=False),
                block, count=1,
            )
        if field == "meta":
            if "·" not in raw:
                raise Blocked("Укажите дату и место через «·», например: Вторник, 18:00 · Зал «Горизонт».")
            d_part, r_part = [p.strip() for p in raw.split("·", 1)]
            if not d_part or not r_part:
                raise Blocked("Укажите и дату, и место через «·».")
            block = re.sub(
                r'(\bdate:\s*)(?:"(?:[^"\\]|\\.)*")',
                lambda m: m[1] + _json.dumps(d_part, ensure_ascii=False),
                block, count=1,
            )
            return re.sub(
                r'(\broom:\s*)(?:"(?:[^"\\]|\\.)*")',
                lambda m: m[1] + _json.dumps(r_part, ensure_ascii=False),
                block, count=1,
            )
        if field == "price":
            low = raw.casefold()
            if low in ("бесплатно", "0", "0 ₽", "0₽", "0р", "0 р", "0 руб", "0 руб."):
                val_js = "0"
            elif m_num := re.fullmatch(r"(\d{1,7})\s*(?:₽|р\.?|руб\.?)?", raw, re.I):
                val_js = str(int(m_num[1]))
            else:
                val_js = _json.dumps(raw, ensure_ascii=False)
                need_str_format = True
            return re.sub(
                r'(\bprice:\s*)(?:\d+|"(?:[^"\\]|\\.)*")',
                lambda m: m[1] + val_js,
                block, count=1,
            )
        raise Blocked("Неподдерживаемое поле каталога.")

    updated = re.sub(r'\{[^{}]*?\bid:\s*(\d+)\b[^{}]*?\}', patch_block, updated)
    if need_str_format:
        old_fn = 'return price === 0 ? "Бесплатно" : price + " ₽";'
        new_fn = 'return price === 0 ? "Бесплатно" : typeof price === "number" ? price + " ₽" : String(price);'
        if old_fn in updated:
            updated = updated.replace(old_fn, new_fn, 1)
    if updated == js_source:
        raise Blocked("Данные каталога не изменились.")
    return updated


def targets(files, name):
    """Supplement static markup with the two JS templates of the training site."""
    source = files[name]
    parser = Elements(source)
    parser.feed(source)
    result = []

    def add(kind, selector, text, **opts):
        title = " ".join(text.split())
        if title:
            result.append(dict(kind=kind, selector=selector, label=title[:80], **opts))

    container_headings = {}
    for item in parser.items:
        cpath = item.get("container") or ""
        if cpath and cpath not in container_headings and item.get("tag") in ("h1", "h2", "h3", "h4", "h5", "h6"):
            heading_text = " ".join(item["text"].split())
            if heading_text:
                container_headings[cpath] = heading_text[:60]

    for item in parser.items:
        opts = dict(content=item.get("content"), canInsert="insert" in item)
        if "img_span" in item:
            opts["canReplace"] = True
        ctx = container_headings.get(item.get("container") or "")
        if ctx and ctx != " ".join(item["text"].split()):
            opts["context"] = ctx
        add(item["kind"], item["selector"], item["text"], **opts)
    if name == "index.html" and 'catalog.js' in files and 'container.appendChild(card)' in source:
        catalog_rows = _parse_catalog_lessons(files["catalog.js"])
        button_plain = re.search(r"""lesson\.id \+ "'>([^<]+)</a>""", source)
        button_map = re.search(
            r"""lesson\.id \+ "'>" \+ \(\((\{[^}]*\})\)\[lesson\.id\] \|\| ("[^"]+")\) \+ "</a>\"""",
            source,
        )
        default_btn = None
        per_lesson_btn: dict[str, str] = {}
        if button_map:
            import json as _json
            per_lesson_btn = _json.loads(button_map[1])
            default_btn = _json.loads(button_map[2])
        elif button_plain:
            default_btn = button_plain[1]
        parts = [("h2", "Заголовок", "Название"), (".meta", "Текст", "Дата и место"),
                 (".price", "Текст", "Стоимость")]
        if default_btn:
            parts.append(("a.button", "Кнопка", default_btn))
        for child, kind, title in parts:
            group = "#catalog > .card > " + child
            add(kind, group, title + " · все карточки", count=len(catalog_rows), caption=title)
            for row in catalog_rows:
                number, lesson = row["id"], row["title"]
                path = f'#catalog > .card:has(> a[href="lesson.html?id={number}"]) > {child}'
                if child == "a.button" and default_btn:
                    cur_btn = per_lesson_btn.get(str(number), default_btn)
                    add(kind, path, cur_btn + " · " + lesson, group=group, content=cur_btn, lesson_id=number, context=lesson)
                elif child == "h2":
                    add(kind, path, title + " · " + lesson, group=group, content=row["title"], lesson_id=number, catalog_field="title", context=lesson)
                elif child == ".meta":
                    add(kind, path, title + " · " + lesson, group=group, content=row["meta"], lesson_id=number, catalog_field="meta", context=lesson)
                elif child == ".price":
                    add(kind, path, title + " · " + lesson, group=group, content=row["price_text"], lesson_id=number, catalog_field="price", context=lesson)
                else:
                    add(kind, path, title + " · " + lesson, group=group, context=lesson)
    if name == "lesson.html" and 'box.innerHTML' in source:
        for path, kind, text in [
            ("h1", "Заголовок", "Название занятия"), ("p:first-of-type", "Текст", "Описание"),
            ("p:nth-of-type(2)", "Текст", "Условия занятия"),
            ("a.button-secondary", "Кнопка", "Записаться"),
            ("a[href='index.html']", "Кнопка", "Вернуться в каталог")
        ]:
            add(kind, "#lesson > " + path, text)
    add("Фон страницы", "body", "Фон всей страницы")
    if len(result)>1500:
        raise Blocked("Слишком много элементов на странице для визуального выбора.")
    for i, item in enumerate(result):
        item["id"] = f"{name}/{i}"
    return result


def pages_for(files):
    names = [name for name in files if extension(name) in {".html",".htm"}]
    if set(PAGES) == set(names) and "catalog.js" in files:
        return PAGES
    first = site_entry(names)
    return {name:name for name in sorted(names, key=lambda n:(n!=first,n))}


def lesson_pages(files):
    template = files.get("lesson.html", "")
    if "catalog.js" not in files or 'href=\'signup.html?lesson=" + lesson.id' not in template:
        return []
    return [dict(id=row["id"], title=row["title"]) for row in _parse_catalog_lessons(files["catalog.js"])]


def images(files):
    return [name for name in sorted(files)
            if extension(name) in {".png",".jpg",".jpeg",".webp",".gif",".svg"}]


def options(files):
    return dict(revision=snapshot_hash(files), pages=[
        dict(name=name, title=title, targets=targets(files, name)) for name, title in pages_for(files).items()
    ])


def resolve_selected_pages(raw_page, files):
    """Parse a single page title, comma/semicolon-separated list, or 'Все страницы' into site file names."""
    pages = pages_for(files)
    cleaned = " ".join(str(raw_page or "").split())
    if not cleaned:
        return []
    if cleaned.casefold() in ("все страницы", "весь сайт", "все"):
        return list(pages.keys())
    selected = []
    for token in re.split(r"[,;]+", cleaned):
        tok = token.strip()
        if not tok:
            continue
        low = tok.casefold()
        matched = next(
            (
                fname
                for fname, title in pages.items()
                if fname.casefold() == low
                or title.casefold() == low
                or (PAGES.get(fname) or "").casefold() == low
                or (low in ("главная", "главная страница", "каталог") and fname == "index.html")
                or (low in ("запись", "форма записи", "запись на занятие") and fname == "signup.html")
            ),
            None,
        )
        if matched and matched not in selected:
            selected.append(matched)
    return selected


def resolve(card, files):
    choice = card["visual"]
    if choice["revision"] != snapshot_hash(files):
        raise Blocked("Сайт изменился. Выберите элемент заново.")
    name = choice["target"].rsplit("/",1)[0]
    pages = pages_for(files)
    allowed_pages = resolve_selected_pages(card.get("page"), files)
    if name not in pages or (card["page"] not in (pages[name], PAGES.get(name)) and name not in allowed_pages):
        raise Blocked("Проверьте выбранную страницу.")
    target = next((t for t in targets(files, name) if t["id"] == choice["target"]), None)
    if not target or card["before"] != target["kind"] + " · " + target["label"]:
        raise Blocked("Выберите элемент на странице ещё раз.")
    if target["kind"] == "Изображение" and choice["effect"] not in ("frame", "image"):
        raise Blocked("Для изображения доступна рамка или замена картинки.")
    return name, target


def review_locations(card, files):
    """Persist only server-built selectors, tied to the confirmed site revision."""
    if card.get("visual_edits"):
        parts = batch_parts(card["visual_edits"], files)
        inserted_on = {name for part, name, _ in parts if part["visual"]["effect"] in ("block", "image")}
        locations = {}
        for part, name, _ in parts:
            if part.get("page_refs"):
                if name not in inserted_on:
                    for ref in part["page_refs"]:
                        locations.setdefault(ref, []).append("body")
                continue
            for name, selectors in review_locations(part, files).items():
                # Inserted markup can shift a selector shared by the before and after frames.
                if name not in inserted_on:
                    locations.setdefault(name, []).extend(selectors)
        return {name: list(dict.fromkeys(selectors)) for name, selectors in locations.items()}
    choice = card.get("visual")
    if choice:
        ids = {choice["target"], *(choice.get("copies") or [])}
        if card["files"] == ["catalog.js"] and "index.html" in files:
            matched = [t for t in targets(files, "index.html") if t["id"] in ids]
            sels = [t["selector"] for t in matched]
            field = matched[0].get("catalog_field") if matched else None
            lesson_sel = ["#lesson > h1"] if field == "title" else ["#lesson > p:nth-of-type(2)"] if field in ("meta", "price") else []
            locs = {"index.html": sels, "catalog.js": sels}
            if lesson_sel:
                for t in matched:
                    if t.get("lesson_id") is not None:
                        locs[f"lesson.html?id={t['lesson_id']}"] = lesson_sel
            return locs
        return {name: [t["selector"] for t in targets(files, name) if t["id"] in ids]
                for name in card["files"]}
    op = card.get("operation", "label")
    selector = {"label": "#catalog > .card > a.button", "color": "#catalog > .card > a.button",
                "filter": "#catalog", "typo": "#lesson > p:first-of-type",
                "year": "footer", "form": "#signup"}.get(op)
    if op == "typo" and selector and card.get("lesson_id"):
        return {f"lesson.html?id={card['lesson_id']}": [selector], "catalog.js": [selector]}
    return {name: [selector] for name in card["files"]} if selector else {}


def replace_literals(card, files, primary):
    """Only explicit literal spans, computed from the pinned snapshot."""
    choice = card["visual"]
    ids = [choice["target"], *(choice.get("copies") or [])]
    if len(ids) != len(set(ids)) or len(ids) > 16 or not primary.get("content"):
        raise Blocked("Проверьте выбранные места замены.")
    original = primary["content"]
    if original.strip() == card["after"].strip():
        raise Blocked("Текст не изменился.")
    # Редактирование данных карточек каталога (Название / Дата и место / Стоимость) прямо в catalog.js
    if primary.get("catalog_field") and "catalog.js" in files:
        if card["files"] != ["catalog.js"]:
            raise Blocked("Изменение данных каталога должно относиться к файлу catalog.js.")
        lookup = {item["id"]: item for item in targets(files, "index.html")}
        lesson_ids = []
        for key in ids:
            item = lookup.get(key)
            if (not item or item.get("catalog_field") != primary["catalog_field"]
                    or item.get("content") != original or item.get("lesson_id") is None):
                raise Blocked("Дополнительный элемент должен совпадать по типу и значению в каталоге.")
            lesson_ids.append(item["lesson_id"])
        return {"catalog.js": _update_catalog_js(files["catalog.js"], lesson_ids, primary["catalog_field"], card["after"])}
    # Точечная замена подписи кнопки одной или нескольких карточек каталога (генерируется JS-циклом в index.html)
    if primary.get("lesson_id") is not None and not primary.get("catalog_field") and card["files"] == ["index.html"]:
        import json as _json
        source = files["index.html"]
        lookup = {item["id"]: item for item in targets(files, "index.html")}
        lids = []
        for key in ids:
            item = lookup.get(key)
            if (not item or item.get("lesson_id") is None or item["kind"] != primary["kind"]
                    or item.get("content") != original):
                raise Blocked("Дополнительный элемент должен совпадать по типу и тексту.")
            lids.append(str(item["lesson_id"]))
        trimmed = card["after"].strip()
        if any(c in trimmed for c in "<>{}\x00"):
            raise Blocked("Введите обычный текст без HTML-разметки и фигурных скобок.")
        safe_val = escape(trimmed, quote=False)
        map_re = re.compile(
            r"""(lesson\.id \+ "')>" \+ \(\((\{[^}]*\})\)\[lesson\.id\] \|\| ("[^"]+")\) \+ "</a>\""""
        )
        plain_re = re.compile(r"""(lesson\.id \+ "')>([^<]+)</a>\"""")
        m_map = map_re.search(source)
        m_plain = plain_re.search(source)
        if m_map:
            mapping = _json.loads(m_map[2])
            default_label = _json.loads(m_map[3])
            for lid in lids:
                mapping[lid] = safe_val
            repl = (
                f"""{m_map[1]}>" + (({_json.dumps(mapping, ensure_ascii=False)})[lesson.id] || {_json.dumps(default_label, ensure_ascii=False)}) + "</a>\""""
            )
            return {"index.html": source[:m_map.start()] + repl + source[m_map.end():]}
        if m_plain:
            default_label = m_plain[2]
            mapping = {lid: safe_val for lid in lids}
            repl = (
                f"""{m_plain[1]}>" + (({_json.dumps(mapping, ensure_ascii=False)})[lesson.id] || {_json.dumps(default_label, ensure_ascii=False)}) + "</a>\""""
            )
            return {"index.html": source[:m_plain.start()] + repl + source[m_plain.end():]}
        raise Blocked("Не удалось найти шаблон кнопки каталога в index.html.")
    by_file = {}
    pages = pages_for(files)
    for key in ids:
        name = key.rsplit("/", 1)[0]
        if name not in pages or len(key) > 200:
            raise Blocked("Выбрана неизвестная страница.")
        by_file.setdefault(name, []).append(key)
    if list(by_file) != card["files"]:
        raise Blocked("Набор страниц не совпадает с карточкой.")
    result = {}
    for name, keys in by_file.items():
        source = files[name]
        lookup = {item["id"]: item for item in targets(files, name)}
        parser = Elements(source)
        parser.feed(source)
        positions = {x["selector"]: x["span"] for x in parser.items if "span" in x}
        spans = []
        for key in keys:
            item = lookup.get(key)
            if (not item or item.get("content") != original or item["kind"] != primary["kind"]
                    or item["selector"] not in positions):
                raise Blocked("Дополнительный элемент должен совпадать по типу и тексту.")
            spans.append(positions[item["selector"]])
        for start, end in sorted(spans, reverse=True):
            source = source[:start] + escape(card["after"], quote=False) + source[end:]
        result[name] = source
    return result


def _image_style(visual):
    parts = ["display:block", "max-width:100%", "height:auto"]
    width = visual.get("width")
    if isinstance(width, int) and 10 <= width < 100:
        parts.append(f"width:{width}%")
    align = visual.get("align")
    if align == "center":
        parts.extend(["margin-left:auto", "margin-right:auto"])
    elif align == "right":
        parts.extend(["margin-left:auto", "margin-right:0"])
    ox = visual.get("offset_x") or 0
    oy = visual.get("offset_y") or 0
    if ox or oy:
        parts.extend(["position:relative", f"left:{int(ox)}px", f"top:{int(oy)}px"])
    return ";".join(parts)


def replace_image_tag(card, files, name, target):
    source = files[name]
    path = card["after"]
    if card["files"] != [name] or not target.get("canReplace"):
        raise Blocked("Выберите существующее изображение на странице.")
    if path not in images(files):
        raise Blocked("Выберите изображение этого сайта.")
    parser = Elements(source)
    parser.feed(source)
    item = next((x for x in parser.items if x["selector"] == target["selector"] and "img_span" in x), None)
    if not item:
        raise Blocked("Выбранное изображение не найдено в коде страницы.")
    start, end = item["img_span"]
    tag_html = source[start:end]
    image_url = quote(posixpath.relpath(path, posixpath.dirname(name) or "."))
    if re.search(r'\bsrc\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s>]+)', tag_html, re.I):
        updated = re.sub(r'\bsrc\s*=\s*(?:"[^"]*"|\'[^\']*\'|[^\s>]+)', f'src="{image_url}"', tag_html, count=1, flags=re.I)
    else:
        updated = tag_html[:-1] + f' src="{image_url}">'
    visual = card["visual"]
    if any(visual.get(k) not in (None, 0, "left", 100) for k in ("align", "width", "offset_x", "offset_y")):
        style_val = _image_style(visual)
        if re.search(r'\bstyle\s*=\s*(?:"[^"]*"|\'[^\']*\')', updated, re.I):
            updated = re.sub(r'\bstyle\s*=\s*(?:"[^"]*"|\'[^\']*\')', f'style="{style_val}"', updated, count=1, flags=re.I)
        else:
            updated = updated[:-1] + f' style="{style_val}">'
    return {name: source[:start] + updated + source[end:]}


def visual_insertion(card, files, name, target):
    source = files[name]
    visual = card["visual"]
    effect = visual["effect"]
    placement = visual.get("placement") or "after"
    if card["files"] != [name] or not (target.get("canInsert") or (effect == "image" and target.get("canReplace"))):
        raise Blocked("Выберите простой заголовок или абзац на одной странице.")
    parser = Elements(source)
    parser.feed(source)
    item = next(x for x in parser.items if x["selector"] == target["selector"])
    if effect == "image" and placement == "before":
        index = item["offset"]
    elif "insert" in item:
        index = item["insert"]
    elif "img_span" in item:
        index = item["img_span"][1]
    else:
        raise Blocked("Не удалось определить место вставки.")
    if effect == "block":
        html = block_html(card["after"], visual.get("layout", "note"))
        if source[index:].lstrip().startswith(html):
            raise Blocked("Такой блок уже стоит под выбранным элементом.")
    else:
        path = card["after"]
        if path not in images(files):
            raise Blocked("Выберите изображение этого сайта.")
        image_url = quote(posixpath.relpath(path, posixpath.dirname(name) or "."))
        style_val = _image_style(visual)
        html = f'<img src="{image_url}" alt="" style="{style_val}">'
    return index, html


def visual_html(card, files, resolved=None):
    name, target = resolved or resolve(card, files)
    color = card["after"]
    effect = card["visual"]["effect"]
    if effect == "image" and card["visual"].get("placement") == "replace":
        return replace_image_tag(card, files, name, target)
    if effect in ("block", "image"):
        index, markup = visual_insertion(card, files, name, target)
        return {name: files[name][:index] + markup + files[name][index:]}
    if effect == "move":
        if card["files"] != [name]:
            raise Blocked("Проверьте страницу перемещения.")
        return {name: move_html(files[name], targets(files, name), target, card["after"])}
    if effect == "content":
        return replace_literals(card, files, target)
    copies = card["visual"].get("copies") or []
    if effect == "background-image":
        path = card["after"]
        if path not in images(files) or (not copies and card["files"] != [name]):
            raise Blocked("Выберите изображение этого сайта.")
        image_url = quote(posixpath.relpath(path, posixpath.dirname(name) or "."))
        declarations = (f'background-image: url("{image_url}") !important; background-size: cover !important; '
                        'background-position: center !important; background-repeat: no-repeat !important;')
    else:
        prop, value = {"background": ("background-color", color), "text": ("color", color),
                       "frame": ("box-shadow", f"0 0 0 3px {color}")}[effect]
        declarations = f"{prop}: {value} !important;"
    if copies and effect in ("background", "text", "frame", "background-image"):
        ids = [card["visual"]["target"], *copies]
        if len(ids) != len(set(ids)) or len(ids) > 16 or target.get("count"):
            raise Blocked("Проверьте выбранные элементы оформления.")
        pages = pages_for(files)
        by_file = {}
        for key in ids:
            page_name = key.rsplit("/", 1)[0]
            if page_name not in pages or len(key) > 200:
                raise Blocked("Выбрана неизвестная страница.")
            by_file.setdefault(page_name, []).append(key)
        if list(by_file) != card["files"]:
            raise Blocked("Набор страниц не совпадает с карточкой.")
        result = {}
        for page_name, keys in by_file.items():
            page_source = files[page_name]
            if "</head>" not in page_source:
                page_source = re.sub(
                    r"^(\s*(?:<!doctype[^>]*>\s*)?(?:<html[^>]*>\s*)?)",
                    r"\1<head></head>", page_source, count=1, flags=re.I
                )
            if page_source.count("</head>") != 1:
                raise Blocked("Проверьте структуру страницы и область правки.")
            lookup = {item["id"]: item for item in targets(files, page_name)}
            selectors = []
            for key in keys:
                item = lookup.get(key)
                if not item or item.get("count") or item["kind"] != target["kind"]:
                    raise Blocked("Дополнительный элемент должен совпадать по типу.")
                selectors.append(item["selector"])
            page_decl = declarations
            if effect == "background-image":
                page_img_url = quote(posixpath.relpath(card["after"], posixpath.dirname(page_name) or "."))
                page_decl = (f'background-image: url("{page_img_url}") !important; background-size: cover !important; '
                             'background-position: center !important; background-repeat: no-repeat !important;')
            rule = f':where({", ".join(selectors)}) {{ {page_decl} }}'
            line = f'  <style data-visual>{rule}</style>\n'
            if line + "</head>" in page_source:
                raise Blocked("Этот стиль уже применён.")
            page_source = page_source.replace(line, "")
            result[page_name] = page_source.replace("</head>", line + "</head>")
        return result
    source = files[name]
    if "</head>" not in source:
        source = re.sub(r"^(\s*(?:<!doctype[^>]*>\s*)?(?:<html[^>]*>\s*)?)", r"\1<head></head>",source,count=1,flags=re.I)
    if source.count("</head>") != 1 or card["files"] != [name]:
        raise Blocked("Проверьте структуру страницы и область правки.")
    selector = target["selector"]
    if part_pages := card.get("page_refs"):
        if name == "lesson.html" and part_pages != [name]:
            links = ", ".join(f'#lesson > a[href$="?lesson={ref.rsplit("=", 1)[1]}"]' for ref in part_pages)
            selector = f'body:has({links})'
        if effect == "text":
            selector = f'{selector}, {selector} *'
        elif effect == "frame":
            declarations = f'outline: 3px solid {color} !important; outline-offset: -3px !important;'
    # Equal specificity lets a later style supersede an earlier choice.
    rule = f':where({selector}) {{ {declarations} }}'
    line = f'  <style data-visual>{rule}</style>\n'
    if line + "</head>" in source:
        if card.get("all_pages") or card.get("page_refs"):
            return {}
        raise Blocked("Этот стиль уже применён.")
    source = source.replace(line, "")
    return {name: source.replace("</head>", line + "</head>")}


def batch_parts(edits, files):
    """Resolve the approved scopes against the same starting revision."""
    if not edits:
        raise Blocked("Добавьте хотя бы одну правку.")
    pages = pages_for(files)
    lessons = lesson_pages(files) if any(edit.get("pages") is not None for edit in edits) else []
    refs_by_page = {name: [name] for name in pages}
    if lessons and "lesson.html" in refs_by_page:
        refs_by_page["lesson.html"] = [f'lesson.html?id={lesson["id"]}' for lesson in lessons]
    known_refs = {ref for refs in refs_by_page.values() for ref in refs}
    seen = set()
    parts = []

    def reserve(key, effect, refs):
        entries = {(key, effect, ref) for ref in refs}
        if seen & entries:
            raise Blocked("Один и тот же параметр элемента выбран дважды.")
        seen.update(entries)

    for edit in edits:
        part = dict(edit)
        choice = part["visual"]
        effect = choice["effect"]
        validate_visual_value(choice, part["after"])
        copies = choice.get("copies") or []
        if (copies and effect not in ("content", "background", "text", "frame", "background-image")) or (choice.get("layout") and effect != "block"):
            raise Blocked("Проверьте параметры выбранной правки.")
        name, target = resolve(part, files)
        selected_pages = edit.get("pages")
        if selected_pages is not None:
            if (edit.get("all_pages") or target["selector"] != "body" or effect not in PAGE_EFFECTS
                    or not selected_pages or len(set(selected_pages)) != len(selected_pages)
                    or not set(selected_pages) <= known_refs):
                raise Blocked("Проверьте выбранные страницы оформления.")
            for page, refs in refs_by_page.items():
                selected = [ref for ref in refs if ref in selected_pages]
                if selected:
                    body = next(item for item in targets(files, page) if item["selector"] == "body")
                    reserve(body["id"], effect, selected)
                    parts.append((dict(part, visual=dict(choice, target=body["id"]), files=[page],
                                       page_refs=selected), page, body))
            continue
        if edit.get("all_pages"):
            if target["selector"] != "body" or effect not in ("background", "background-image"):
                raise Blocked("На все страницы можно применить фон страницы.")
            for page, title in pages.items():
                body = next(item for item in targets(files, page) if item["selector"] == "body")
                reserve(body["id"], effect, refs_by_page[page])
                parts.append((dict(part, page=title, visual=dict(choice, target=body["id"]), files=[page]), page, body))
            continue
        ids = [choice["target"], *copies]
        for key in ids:
            reserve(key, effect, refs_by_page[name] if target["selector"] == "body" else [None])
        paths = list(dict.fromkeys(key.rsplit("/", 1)[0] for key in ids))
        part["files"] = ["catalog.js"] if effect == "content" and target.get("catalog_field") else paths
        parts.append((part, name, target))
    return parts


def markup_offsets(source):
    parser = Elements(source)
    parser.feed(source)
    return {item["selector"]: item["offset"] for item in parser.items}


def compile_visual_batch(edits, files):
    """Compose text, insertions and styles without changing the selected scope."""
    parts = batch_parts(edits, files)
    work = dict(files)
    inserts = {}
    rebased = {}
    for part, name, target in parts:
        eff = part["visual"]["effect"]
        if eff == "content" or (eff == "image" and part["visual"].get("placement") == "replace"):
            work.update(visual_html(part, work, (name, target)))
    for part, name, target in parts:
        eff = part["visual"]["effect"]
        if eff == "block" or (eff == "image" and part["visual"].get("placement") != "replace"):
            inserts.setdefault(name, []).append(visual_insertion(part, work, name, target))
    for name, operations in inserts.items():
        source = work[name]
        offsets = markup_offsets(source)
        for index, markup in sorted(reversed(operations), key=lambda operation: operation[0], reverse=True):
            source = source[:index] + markup + source[index:]
        work[name] = source
        selectors = {offset: selector for selector, offset in markup_offsets(source).items()}
        rebased[name] = {
            selector: selectors.get(offset + sum(len(markup) for index, markup in operations if index <= offset))
            for selector, offset in offsets.items()
        }
    for part, name, target in parts:
        if part["visual"]["effect"] in ("content", "image", "block"):
            continue
        selector = rebased.get(name, {}).get(target["selector"], target["selector"])
        current = next((item for item in targets(work, name) if item["selector"] == selector), None)
        if not current:
            raise Blocked("После вставки элемент изменился. Уточните место правки.")
        work.update(visual_html(part, work, (name, current)))
    changes = {name: source for name, source in work.items() if source != files[name]}
    if not changes:
        raise Blocked("Список правок не меняет сайт.")
    return changes


def task_options(files, original):
    """Offer the actual scope of a structured task without changing the operation."""
    if original["questions"]:
        return options(files)
    operation = original.get("operation", "label")
    lesson_id = None
    if operation == "typo":
        corrected_description(files["catalog.js"], original)
        lesson_id = original["lesson_id"]
    pages = []
    names = list(PAGES) if operation == "year" else ["lesson.html" if operation == "typo" else "index.html"]
    for name in names:
        count = 1
        text = original["before"]
        if operation == "label":
            group = next((t for t in targets(files, name)
                          if t["kind"] == "Кнопка" and t.get("count")), None)
            if not group:
                raise Blocked("Не найдены кнопки каталога. Проверьте рабочую версию.")
            selector, count = group["selector"], group["count"]
            text = group["caption"]
            label = f"Кнопки «{text}» во всех карточках ({count})"
        elif operation == "filter":
            if 'id="catalogFilter"' in files[name]:
                raise Blocked("Фильтр уже есть в каталоге.")
            selector, label = "#catalog", "Список занятий в каталоге"
        elif operation == "year":
            selector, label = "footer", "Подвал на всех четырёх страницах"
        elif operation == "typo":
            selector, label = "#lesson > p:first-of-type", f'Описание занятия «{original["lesson"]}»'
        else:
            raise Blocked("Не удалось определить область правки.")
        kind = {"label":"Подпись", "year":"Год", "typo":"Текст", "filter":"Фильтр"}[operation]
        item = dict(id=f"{name}/{operation}", selector=selector, label=label, count=count,
                    kind=kind, text=text)
        pages.append(dict(name=name, title=PAGES[name], targets=[item], lessonId=lesson_id))
    return dict(revision=snapshot_hash(files), pages=pages, focus=operation)


def verify_anchor(card, files, original):
    choices = task_options(files, original)
    anchor = card["anchor"]
    if anchor["revision"] != choices["revision"]:
        raise Blocked("Сайт изменился. Выберите элемент заново.")
    match = next(((p, t) for p in choices["pages"] for t in p["targets"]
                  if t["id"] == anchor["target"]), None)
    if not match:
        raise Blocked("Повторите выбор на сайте.")
    page, target = match
    if not choices.get("focus"):
        if card.get("visual") or anchor["label"] != target["kind"] + " · " + target["label"]:
            raise Blocked("Проверьте выбранный элемент.")
        if card["page"] != page["title"]:
            raise Blocked("Проверьте страницу выбранного элемента.")
        return page["name"]
    if choices["focus"] != card.get("operation", "label"):
        raise Blocked("Вид правки не совпадает с выбранным элементом.")
    if target["label"] != anchor["label"] or card["before"] != target["text"]:
        raise Blocked("Выбранный элемент изменился. Повторите выбор на сайте.")
    if card["page"] != original["page"]:
        raise Blocked("Проверьте страницу выбранного элемента.")
    return None


def preset(files, operation, *, year=None, lesson=None):
    """Derive a single allowed operation from current site data, independently of example IDs."""
    if operation == "label":
        return dict(operation="label", page="Каталог", files=["index.html"], before="", after="",
                    title="Подписи кнопок каталога")
    if operation == "filter":
        return filter_fields("Бесплатно")
    if operation == "year":
        footer_years = [re.findall(r"<footer>[^<>]*?\b(\d{4})\b[^<>]*</footer>", files[path]) for path in PAGES]
        if any(len(x)!=1 or x!=footer_years[0] for x in footer_years):
            raise Blocked("В подвалах нет одного общего года.")
        old = footer_years[0][0]
        if year is not None and not re.fullmatch(r"[0-9]{4}",year):
            raise Blocked("Введите год из четырёх цифр.")
        return year_fields(old, year or old)
    if operation == "typo":
        matches = re.findall(r'\btitle:\s*"([^"]+)"[^{}]*?description:\s*"[^"]*програмирования[^"]*"', files["catalog.js"])
        if lesson not in matches:
            if len(matches) != 1:
                raise Blocked("Нет однозначной опечатки в описании.")
            lesson = matches[0]
        return typo_fields(lesson)
    raise Blocked("Выберите инструмент редактора.")


def editor_options(files, original, training=True):
    data = options(files)
    data["tools"] = {}
    data["movement"] = "free"
    for page in data["pages"]:
        add_placements(files[page["name"]], page["targets"])
    data["images"] = images(files)
    data["lessons"] = lesson_pages(files)
    if not training:
        return data
    default = None if original["questions"] else original.get("operation", "label")
    data["suggestion"] = default
    for op in ("label", "year", "filter", "typo"):
        try:
            values = preset(files, op, year=original.get("after") if default=="year" else None,
                            lesson=original.get("lesson"))
            operation = task_options(files, dict(values, questions=[]))
            if op == "label":
                values["before"] = operation["pages"][0]["targets"][0]["text"]
                values["after"] = original["after"] if default == op else values["before"]
            data["tools"][op] = dict(pages=operation["pages"], values=values)
        except Blocked as error:
            data["tools"][op] = dict(error=str(error))
    return data
