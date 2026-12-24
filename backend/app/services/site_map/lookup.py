"""Pure search and compact summaries for an already built map."""

import unicodedata
from collections import Counter

from agent.routing import TOOLS

from .build import PARTIAL_NOTICE, STATIC_NOTICE, TEMPLATE_NOTICE


_QUOTES = str.maketrans({mark: " " for mark in '«»„“”‟‹›‘’"\''})
_MAX_MATCHES = 50
_MAX_DESCRIPTION_CHARS = 12_000


def _normalize(value):
    value = unicodedata.normalize("NFC", value).translate(_QUOTES).casefold().replace("ё", "е")
    return " ".join(value.split())


def _select_pages(site_map, page):
    pages = site_map["pages"]
    if page is None:
        return pages, site_map["complete"]
    chosen = [item for item in pages if item["path"] == page]
    return chosen, chosen[0]["complete"] if chosen else site_map["complete"]


def find_elements(site_map: dict, query: str, *, page: str | None = None,
                  kind: str | None = None, limit: int = 8) -> dict:
    """Prefer exact labels, then substrings of at least three normalized characters."""
    pages, complete = _select_pages(site_map, page)
    search = _normalize(query)
    category = _normalize(kind) if kind is not None else None
    exact, partial = [], []
    if search:
        for item in pages:
            for element in item["elements"]:
                if category is not None and _normalize(element["kind"]) != category:
                    continue
                label = _normalize(element["label"])
                if search == label:
                    exact.append({"path": item["path"], **element})
                elif len(search) >= 3 and search in label:
                    partial.append({"path": item["path"], **element})
    candidates = exact or partial
    total = len(candidates)
    status = "not_found" if total == 0 else "unique" if total == 1 and complete else "ambiguous"
    return {
        "status": status, "matches": candidates[:max(0, min(limit, _MAX_MATCHES))],
        "total": total, "complete": complete,
    }


def _list(values, limit):
    joined = "; ".join(values[:limit])
    return f"{joined}; ещё {len(values) - limit}" if len(values) > limit else joined


def _page_name(page):
    if page["title_source"] == "path":
        return f'{page["path"]} (заголовок не указан)'
    return f'{page["title"]} ({page["path"]})'


def _repeat_labels(elements):
    counts = Counter((item["kind"], _normalize(item["label"])) for item in elements)
    display = {(item["kind"], _normalize(item["label"])): item["label"] for item in elements}
    return [f'{kind} «{display[kind, label]}» — {count}'
            for (kind, label), count in counts.most_common() if count > 1]


def describe_site(site_map: dict, *, page: str | None = None, max_chars: int = 2400) -> dict:
    """Summarize saved facts within a character budget."""
    selected, complete = _select_pages(site_map, page)
    elements = [element for item in selected for element in item["elements"]]
    lines = []
    if page is None:
        lines.append(f'Страниц в снимке — {site_map["page_count"]}.')
    if not complete:
        lines.append(PARTIAL_NOTICE)
    if any(element.get("source") == "editor-template" for element in elements):
        lines.append(TEMPLATE_NOTICE)
    lines.append(STATIC_NOTICE)

    if not selected:
        lines.append("Для запрошенной страницы нет сведений в карте." if page is not None else "Доступных страниц в карте нет.")
    elif page is not None:
        item = selected[0]
        lines.append(f"Страница {_page_name(item)}.")
        lines.append("Основные разделы — " + _list(item["headings"], 12) + "."
                     if item["headings"] else "Видимых заголовков в карте нет.")
        for form in item["forms"]:
            fields = _list(form["fields"], 12) or "видимые подписи полей не найдены"
            lines.append(f'{form["label"]}. Поля — {fields}.')
        if not item["forms"]:
            lines.append("Формы в карте не найдены.")
    else:
        lines.append("Страницы — " + _list([_page_name(item) for item in selected], len(selected)) + ".")
        headings = list(dict.fromkeys(label for item in selected for label in item["headings"]))
        forms = [f'{form["label"]} ({item["path"]})' for item in selected for form in item["forms"]]
        if headings:
            lines.append("Основные разделы — " + _list(headings, 8) + ".")
        lines.append("Формы — " + _list(forms, 6) + "." if forms else "Формы в карте не найдены.")

    repeated = _repeat_labels(elements)
    if repeated:
        lines.append("Повторяющиеся элементы — " + _list(repeated, 5) + ".")
    supported = {tool for element in elements for tool in element["tools"]}
    if supported:
        lines.append("Инструменты для найденных мест — " + ", ".join(tool for tool in TOOLS if tool in supported) + ".")
    elif selected:
        lines.append("Доступных целей редактора в карте нет.")

    text = "\n".join(lines)
    budget = max(0, min(max_chars, _MAX_DESCRIPTION_CHARS))
    truncated = len(text) > budget
    if truncated:
        text = text[:budget - 1].rstrip() + "…" if budget else ""
    return {"text": text, "truncated": truncated}
