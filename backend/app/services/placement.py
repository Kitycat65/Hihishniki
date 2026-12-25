"""Finite, responsive layouts for the training site's independent blocks."""
import re

from agent.cards import Blocked, FREE_PERCENT, FREE_PIXEL, FREE_POSITION

ALIGN = ("слева", "по центру", "справа")


def zones(items):
    groups = {}
    for item in items:
        selector = item["selector"]
        parent, _, child = selector.rpartition(" > ")
        if item.get("count"):
            continue
        if parent.endswith("nav:nth-of-type(1)") and child.startswith("a:"):
            key = "navigation"
        elif parent.endswith("main:nth-of-type(1)") and child.startswith(("h1:", "h2:", "p:")):
            key = "intro"
        elif parent.endswith("form:nth-of-type(1) > p:nth-of-type(1)") and child.startswith("button:"):
            key = "submit"
        elif parent == "#lesson":
            key = "lesson"
        elif item.get("group") and (match := re.search(r'lesson.html\?id=(\d+)', parent)):
            key = "card-" + match[1]
        elif (
            item["kind"] in (
                "Кнопка", "Ссылка", "Заголовок", "Текст", "Изображение",
                "Объявление", "Подвал", "Подпись поля", "Поле формы",
                "Пункт списка", "Список", "Блок",
            )
            and item["selector"] != "body"
            and not parent.startswith("#")
        ):
            key = "item-" + item["id"].rsplit("/",1)[1]
        else:
            continue
        groups.setdefault(key, []).append(item)
    # Avoid reordering unrelated containers or generating quadratic menu layouts.
    for key, group in list(groups.items()):
        if len(group) > 9 or len({i["selector"].rpartition(" > ")[0] for i in group})>1:
            del groups[key]
            for item in group:
                groups["item-" + item["id"].rsplit("/",1)[1]] = [item]
    return groups


def position(index, align, count, menu):
    if menu:
        return f"Пункт {index+1} из {count}"
    if count == 1:
        return ALIGN[align].capitalize()
    return f"Строка {index+1} из {count}, {ALIGN[align]}"


def rules(key, items, order, aligns):
    """Only derived selectors, integer ranks and predefined styles reach the page."""
    parent = items[0]["selector"].rsplit(" > ", 1)[0]
    reordered = order != list(range(len(items)))
    css = []
    if reordered:
        if key == "navigation":
            css.append(f"{parent} {{ display:flex; flex-wrap:wrap; reading-flow:flex-visual; }}")
        elif key.startswith("card-"):
            css.append(f"{parent} {{ reading-flow:flex-visual; }}")
        else:
            css.append(f"{parent} {{ display:flex; flex-direction:column; reading-flow:flex-visual; }}")
    for number, item in enumerate(items):
        props = []
        if reordered:
            # Keep unrelated following siblings (table or form) after the movable rows.
            props.append(f"order:{order.index(number)-len(items)}")
            if key.startswith("card-") and item["kind"] == "Кнопка" and order[-1] != number:
                props.append("margin-top:0")
            if key == "lesson" and item["kind"] == "Кнопка":
                props.extend(["align-self:flex-start", "margin-bottom:8px"])
        align = aligns[number]
        if align:
            start = "auto"
            end = "auto" if align == 1 else "0"
            text = "center" if align == 1 else "right"
            props.extend(["display:block", "width:fit-content", "max-width:100%",
                          f"margin-inline:{start} {end}", f"text-align:{text}"])
        if props:
            css.append(item["selector"] + " { " + "; ".join(props) + "; }")
    return " ".join(css)


def layout(source, key, items):
    count = len(items)
    original = list(range(count))
    order, aligns = original, [0] * count
    pattern = rf'  <style data-layout="{key}" data-order="([0-9]+)" data-align="([012]+)">[^<]*</style>\n'
    found = list(re.finditer(pattern, source))
    previous = ""
    if not found and f'<style data-layout="{key}"' in source:
        raise Blocked("Проверьте сохранённое расположение блока.")
    if found:
        match = found[0]
        order, aligns = list(map(int, match[1])), list(map(int, match[2]))
        if len(found) != 1 or sorted(order) != original or len(aligns) != count:
            raise Blocked("Изменилась структура блока. Проверьте расположение элементов.")
        previous = match[0]
    return order, aligns, previous


def anchor_for(selector):
    if selector.startswith(("body > main", "main", "#catalog", "#lesson")) or " > main" in selector:
        return "main"
    if selector.startswith(("body > header", "header")) or " > header" in selector:
        return "header"
    if selector.startswith(("body > footer", "footer")) or " > footer" in selector:
        return "footer"
    return "body"


def floating(source, key, selector):
    # The identifier is a stable zone + original child index, independent of display order.
    saved = re.search(rf'  <style data-free="{key}" data-at="([^"]+)">[^<]*</style>\n', source)
    anchor = anchor_for(selector)
    host = ("body { position:relative; min-height:100vh; display:flow-root; } "
            if anchor == "body" else f"{anchor} {{ position:relative; }} ")
    template = (host
                + selector + " { position:absolute !important; z-index:2; margin:0 !important; "
                "left:@xpx; top:@ypx; "
                "width:max-content; max-width:min(100%, 32rem); overflow-wrap:anywhere; }")
    percent_template = ("body { position:relative; min-height:100vh; display:flow-root; } "
                        + selector + " { position:absolute !important; z-index:2; margin:0 !important; "
                        "left:@x%; top:@y%; transform:translate(-@x%,-@y%); "
                        "width:max-content; max-width:min(100%, 32rem); overflow-wrap:anywhere; }")
    return dict(key=key, anchor=anchor, unit="px", template=template,
                percentTemplate=percent_template, current=saved[1] if saved else ""), saved[0] if saved else ""


def placements(source, items, only=None):
    """Generate the same choices for the preview and for the trusted compiler."""
    for key, group in zones(items).items():
        if only and only not in group:
            continue
        count = len(group)
        menu = key == "navigation"
        order, aligns, previous = layout(source, key, group)
        peers = [group[n]["selector"] for n in order]
        for number, item in enumerate(group):
            if only and item != only:
                continue
            index = order.index(number)
            choices = []
            for slot in range(count):
                placed = order.copy()
                placed.remove(number)
                placed.insert(slot, number)
                for align in range(1 if menu else 3):
                    if (index, aligns[number]) == (slot, align):
                        continue
                    aligned = aligns.copy()
                    aligned[number] = align
                    css = rules(key, group, placed, aligned)
                    value = position(slot, align, count, menu)
                    choice = dict(slot=slot, align=align, value=value, css=css)
                    if only:
                        choice.update(sequence="".join(map(str, placed)), sides="".join(map(str, aligned)))
                    choices.append(choice)
            free, previous_free = floating(source, f"{key}-{number}", item["selector"])
            current = position(index, aligns[number], count, menu)
            if free["current"]:
                choices.append(dict(slot=index, align=aligns[number], value=current,
                                    css=rules(key, group, order, aligns),
                                    sequence="".join(map(str, order)), sides="".join(map(str, aligns))))
            yield item, dict(key=key, peers=peers, menu=menu, slot=index, align=aligns[number],
                             free=free, value=free["current"] or current, choices=choices), previous, previous_free


def add_placements(source, items):
    for item, move, _, _ in placements(source, items):
        item["move"] = move


def move_html(source, items, target, value):
    if "</head>" not in source:
        source = re.sub(r"^(\s*(?:<!doctype[^>]*>\s*)?(?:<html[^>]*>\s*)?)", r"\1<head></head>",source,count=1,flags=re.I)
    if source.count("</head>") != 1:
        raise Blocked("Проверьте структуру страницы.")
    for _, move, previous, previous_free in placements(source, items, target):
        if previous_free:
            source = source.replace(previous_free, "")
        px = FREE_PIXEL.fullmatch(value)
        pct = FREE_PERCENT.fullmatch(value)
        if px or pct:
            free = move["free"]
            if free["current"] == value:
                raise Blocked("Элемент уже на этом месте.")
            match = px or pct
            tpl = free["template"] if px else free["percentTemplate"]
            css = tpl.replace("@x", match[1]).replace("@y", match[2])
            line = f'  <style data-free="{free["key"]}" data-at="{value}">{css}</style>\n'
            return source.replace("</head>", line + "</head>")
        choice = next((c for c in move["choices"] if c["value"] == value), None)
        if not choice:
            break
        key = move["key"]
        sequence, sides = choice["sequence"], choice["sides"]
        css = choice["css"]
        line = (f'  <style data-layout="{key}" data-order="{sequence}" '
                f'data-align="{sides}">{css}</style>\n') if css else ""
        if previous:
            source = source.replace(previous, "")
        return source.replace("</head>", line + "</head>")
    raise Blocked("Выберите новое место внутри выделенного блока.")
