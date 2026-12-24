"""Derive the map from the same snapshot and targets as the current editor."""

from collections import Counter, defaultdict
from collections.abc import Mapping

from agent.cards import Blocked
from agent.routing import TOOLS
from app.services.git_sandbox import snapshot_hash
from app.services.placement import layout, zones
from app.services.visual import images, pages_for, targets

from .markup import HEADINGS, MAX_TEXT, ReadablePage, clean_text


MAX_PAGES = 48
MAX_PAGE_CHARS = 256 * 1024
MAX_HTML_CHARS = 2 * 1024 * 1024
MAX_ELEMENTS_PER_PAGE = 160
MAX_ELEMENTS = 1400
MAX_HEADINGS = 24
MAX_FORMS = 16
MAX_FIELDS = 32
MAX_MOVEMENT_TARGETS = 300
STATIC_NOTICE = "Статический анализ: стили и JavaScript не выполнялись, действия элементов и форм не проверялись."
PARTIAL_NOTICE = "Часть карты недоступна или ограничена по объёму. Поиск учитывает только сохранённые сведения."
TEMPLATE_NOTICE = "Кнопки учебных шаблонов определены по правилам редактора, без запуска JavaScript."

_INSERT_TOOLS = {"note", "list", "cards", "table", "faq"}
_CATALOG_BUTTONS = "#catalog > .card > a.button"
_LESSON_LINKS = {"a.button-secondary", "a[href='index.html']"}


def _move_ids(source, editor_targets):
    if len(editor_targets) > MAX_MOVEMENT_TARGETS or source.count("</head>") > 1:
        return set()
    result = set()
    for key, group in zones(editor_targets).items():
        try:
            order, aligns, _ = layout(source, key, group)
        except Blocked:
            continue
        if aligns and len(order) == len(group):
            result.update(item["id"] for item in group)
    return result


def _element(kind, label, target, move_ids, *, has_images, can_style, template=False):
    tools = set()
    if target:
        if can_style:
            tools.add("style")
        if target.get("content"):
            tools.add("content")
        if target["id"] in move_ids:
            tools.add("move")
        if target.get("canInsert"):
            tools.update(_INSERT_TOOLS)
            if has_images:
                tools.add("image")
    result = {
        "id": target["id"] if target and tools else None,
        "kind": kind,
        "label": label,
        "tools": [name for name in TOOLS if name in tools],
    }
    if template:
        result["source"] = "editor-template"
    return result


def _forms(reader, heading, title):
    names = defaultdict(list)
    for label in reader.labels:
        if label.target and reader.control_ids.get(label.target) == 1:
            names[label.target].append(label)

    forms, fields, used = [], [], set()
    for form in reader.forms:
        field_names = []
        for control in form.fields:
            attached = list(names.get(control.key, ()))
            if control.wrapper and (control.wrapper.target is None or control.wrapper.target == control.key):
                if control.wrapper not in attached:
                    attached.append(control.wrapper)
            parts = [reader.display(label.element.text) for label in attached]
            label = " ".join(dict.fromkeys(part for part in parts if part))
            if not label:
                continue
            if len(label) > MAX_TEXT:
                reader.partial = True
            label = label[:MAX_TEXT].rstrip()
            used.update(id(item.element) for item in attached)
            field_names.append(label)
            fields.append((label, control.selector))
        form_name = next((name for record in form.names if (name := reader.display(record))), "")
        if not form_name:
            reference = heading or title
            form_name = f"Форма на странице «{reference}»" if reference else "Форма"
        if len(form_name) > MAX_TEXT or len(field_names) > MAX_FIELDS:
            reader.partial = True
        forms.append({"label": form_name[:MAX_TEXT].rstrip(), "fields": field_names[:MAX_FIELDS]})
    if len(forms) > MAX_FORMS:
        reader.partial = True
    return forms[:MAX_FORMS], fields, used


def _template_buttons(path, reader, editor_targets):
    """Keep actual editor targets for known visible lesson template containers."""
    if not reader.catalog_script:
        return []
    if path == "index.html" and "catalog" in reader.template_anchors:
        group = next((item for item in editor_targets if item["selector"] == _CATALOG_BUTTONS), None)
        if group and group.get("caption") in reader.catalog_captions:
            label = clean_text(group["caption"])
            if len(label) > MAX_TEXT:
                reader.partial = True
            if label:
                return [(label[:MAX_TEXT], item) for item in editor_targets if item.get("group") == _CATALOG_BUTTONS]
    if path == "lesson.html" and "lesson" in reader.template_anchors:
        return [
            (item["label"], item) for item in editor_targets
            if item["selector"].startswith("#lesson > ")
            and item["selector"].split(" > ", 1)[1] in _LESSON_LINKS
            and item["label"] in reader.lesson_captions
        ]
    return []


def _read_page(files, path, source, element_limit, has_images):
    reader = ReadablePage(source)
    reader.read()
    editor_targets = []
    if reader.editor_available:
        try:
            editor_targets = targets(files, path)
        except Blocked:
            reader.editor_available = False

    counts = Counter(item["selector"] for item in editor_targets)
    indexed = {item["selector"]: item for item in editor_targets if counts[item["selector"]] == 1}
    move_ids = _move_ids(source, editor_targets)
    can_style = source.count("</head>") <= 1
    headings = [label for item in reader.elements if item.tag in HEADINGS and (label := reader.display(item.text))]
    title = next((label for item in reader.titles if (label := reader.display(item))), "")
    title_source = "title" if title else "heading" if headings else "path"
    forms, fields, attached = _forms(reader, headings[0] if headings else "", title)

    def element(kind, label, target=None, *, template=False):
        return _element(kind, label, target, move_ids, has_images=has_images, can_style=can_style, template=template)

    elements = [element("Форма", form["label"]) for form in forms]
    elements.extend(element("Поле формы", label, indexed.get(selector)) for label, selector in fields)
    for item in reader.elements:
        if item.tag == "label" and id(item) not in attached:
            continue
        if label := reader.display(item.text):
            elements.append(element(item.kind, label, indexed.get(item.selector)))

    templates = _template_buttons(path, reader, editor_targets)
    elements.extend(element(target["kind"], label, target if counts[target["selector"]] == 1 else None, template=True)
                    for label, target in templates)
    return {
        "path": path, "title": title or (headings[0] if headings else path), "title_source": title_source,
        "headings": headings[:MAX_HEADINGS], "forms": forms, "elements": elements[:element_limit],
        "complete": reader.editor_available and not reader.partial
        and len(headings) <= MAX_HEADINGS and len(elements) <= element_limit,
    }, bool(templates)


def build_site_map(files: Mapping[str, str | bytes]) -> dict:
    """Return read-only facts from a previously authorized snapshot."""
    paths = pages_for(files)
    pages = []
    complete = len(paths) <= MAX_PAGES
    templates_found = False
    html_chars = 0
    elements_left = MAX_ELEMENTS
    has_images = bool(images(files))
    for path in list(paths)[:MAX_PAGES]:
        source = files[path]
        if not isinstance(source, str) or len(source) > MAX_PAGE_CHARS or html_chars + len(source) > MAX_HTML_CHARS:
            pages.append({
                "path": path, "title": path, "title_source": "path",
                "headings": [], "forms": [], "elements": [], "complete": False,
            })
            complete = False
            continue
        html_chars += len(source)
        page, discovered = _read_page(files, path, source, min(elements_left, MAX_ELEMENTS_PER_PAGE), has_images)
        pages.append(page)
        elements_left -= len(page["elements"])
        templates_found |= discovered
        complete &= page["complete"]
    warnings = [STATIC_NOTICE]
    if templates_found:
        warnings.append(TEMPLATE_NOTICE)
    if not complete:
        warnings.append(PARTIAL_NOTICE)
    return {
        "revision": snapshot_hash(files), "pages": pages, "warnings": warnings,
        "page_count": len(paths), "complete": complete,
    }
