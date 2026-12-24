"""Collect bounded, visible text without treating markup or code as instructions."""

import re
import unicodedata
from dataclasses import dataclass, field

from agent.cards import Blocked
from app.services.visual import Elements, KINDS, VOID


HEADINGS = frozenset(f"h{level}" for level in range(1, 7))
CONTROLS = {"input", "select", "textarea"}
WITHHOLD_BODY = {
    "script", "style", "template", "noscript", "svg", "math", "iframe", "object",
    "pre", "code", "select", "option", "textarea", "datalist",
}
HIDDEN_STYLE = re.compile(
    r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*(?:hidden|collapse))\s*(?:!important)?\s*(?=;|$)",
    re.I,
)
PRIVATE_TEXT = re.compile(
    r"""(?:[a-z][a-z0-9+.-]*://|www\.|mailto:)[^\s<>"«»]+"""
    r"""|[^\s<>"«»]*\?[^\s<>"«»]*=[^\s<>"«»]*"""
    r"""|\bBearer\s+[^\s<>"«»]+"""
    r"""|\b(?:api[ _-]?(?:key|token)|(?:access|refresh|csrf)[ _-]?token|token|password|sessionid|токен|пароль)"""
    r"""\s*[:=]\s*(?:"[^"]*"|'[^']*'|[^\s<>;,]+)"""
    r"""|\beyJ[\w-]+\.[\w-]+\.[\w-]+\b"""
    r"""|\b(?:gh[pousr]_|github_pat_|sk-|AIza|xox[baprs]-)[a-z0-9_-]{12,}\b""",
    re.I,
)
MARKUP = re.compile(r"<!--.*?(?:-->|$)|<[/!?a-zA-Z][^>]*(?:>|$)", re.S)
MAX_TEXT = 240
MAX_CAPTURE = 1024
MAX_TAGS = 2_500
MAX_DEPTH = 100
_SCRIPT_TYPES = {"", "text/javascript", "application/javascript", "module"}
_CATALOG_CAPTION = re.compile(r"""lesson\.id \+ "'>([^<>]+)</a>""")
_LESSON_ANCHORS = {
    "Записаться": "<a class='button button-secondary' href='signup.html?lesson=",
    "Вернуться в каталог": "<a class='button' href='index.html'>Вернуться в каталог</a>",
}


def clean_text(text):
    """Keep short display text, never URL parameters or recognized credentials."""
    text = MARKUP.sub(" ", text)
    text = PRIVATE_TEXT.sub(" ", text)
    text = "".join(
        char if unicodedata.category(char) not in {"Cc", "Cf"} else " " if char.isspace() else ""
        for char in text
    )
    return " ".join(text.split())


@dataclass(slots=True)
class _Text:
    value: str = ""
    clipped: bool = False

    def add(self, data):
        room = MAX_CAPTURE - len(self.value)
        self.value += data[:room]
        self.clipped |= len(data) > room


@dataclass(slots=True)
class _Element:
    tag: str
    kind: str
    selector: str | None
    text: _Text = field(default_factory=_Text)


@dataclass(slots=True)
class _Label:
    element: _Element
    target: str | None


@dataclass(slots=True)
class _Field:
    key: str | None
    selector: str | None
    wrapper: _Label | None


@dataclass(slots=True)
class _Form:
    names: list[_Text] = field(default_factory=list)
    fields: list[_Field] = field(default_factory=list)


@dataclass(slots=True)
class _Frame:
    tag: str
    hidden: bool
    in_head: bool
    text: _Text | None
    form: _Form | None
    label: _Label | None
    inline_script: bool
    collapsed: bool


class _PageLimit(Exception):
    pass


class ReadablePage(Elements):
    """Observe the editor's selectors at their source tags; project visibility separately."""

    def __init__(self, source):
        super().__init__(source)
        self.frames: list[_Frame] = []
        self.elements: list[_Element] = []
        self.titles: list[_Text] = []
        self.forms: list[_Form] = []
        self.labels: list[_Label] = []
        self.control_ids: dict[str, int] = {}
        self.template_anchors: set[str] = set()
        self.catalog_script = False
        self.catalog_captions: set[str] = set()
        self.lesson_captions: set[str] = set()
        self.partial = False
        self.editor_available = True
        self.tag_count = 0

    def read(self):
        try:
            self.feed(self.source)
            self.close()
        except (_PageLimit, AssertionError, ValueError):
            # HTMLParser can reject malformed declarations. Keep the facts collected so far.
            self.partial = True
            self.editor_available = False
        if any(frame.tag in WITHHOLD_BODY for frame in self.frames):
            self.partial = True

    def _editor_item(self, tag, attrs):
        if not self.editor_available:
            return None
        start = len(self.items)
        try:
            super().handle_starttag(tag, attrs)
        except Blocked:
            self.editor_available = False
            return None
        return self.items[start] if start < len(self.items) else None

    def handle_starttag(self, tag, attrs):
        self.tag_count += 1
        if self.tag_count > MAX_TAGS or len(self.frames) >= MAX_DEPTH:
            raise _PageLimit
        editor_item = self._editor_item(tag, attrs)
        selector = editor_item["selector"] if editor_item else None
        attributes = dict(attrs)
        parent = self.frames[-1] if self.frames else None
        in_head = tag == "head" or bool(parent and parent.in_head)
        hidden = bool(parent and parent.hidden) or (
            "hidden" in attributes or "inert" in attributes
            or (attributes.get("aria-hidden") or "").strip().lower() == "true"
            or bool(HIDDEN_STYLE.search(attributes.get("style") or ""))
            or (tag == "dialog" and "open" not in attributes)
            or bool(parent and parent.collapsed and tag != "summary")
        )
        form = parent.form if parent else None
        label = parent.label if parent else None
        text = None
        inline_script = False
        control_type = (attributes.get("type") or "").strip().lower()
        control_id = attributes.get("id")
        if tag in CONTROLS and control_id:
            self.control_ids[control_id] = self.control_ids.get(control_id, 0) + 1

        if not hidden and tag == "title":
            text = _Text()
            self.titles.append(text)
        elif tag == "script" and not hidden and (attributes.get("type") or "").strip().lower() in _SCRIPT_TYPES:
            src = attributes.get("src")
            self.catalog_script |= src in {"catalog.js", "./catalog.js"}
            inline_script = "src" not in attributes
        elif not hidden and not in_head:
            if control_id in {"catalog", "lesson"} and tag == "div":
                self.template_anchors.add(control_id)
            if tag == "form":
                form = _Form()
                self.forms.append(form)
            elif tag == "legend" and form is not None:
                text = _Text()
                form.names.append(text)
            elif tag in CONTROLS and form is not None and control_type not in {"hidden", "submit", "reset", "button", "image"}:
                form.fields.append(_Field(control_id, selector, label))
            elif editor_item and tag not in CONTROLS:
                element = _Element(tag, editor_item["kind"], selector)
                self.elements.append(element)
                text = element.text
                if tag == "img":
                    text.add(attributes.get("alt") or "Фото")
                if tag == "label":
                    label = _Label(element, attributes.get("for"))
                    self.labels.append(label)
            elif tag in KINDS:
                # The editor can give up on malformed input while some text is still readable.
                element = _Element(tag, KINDS[tag], None)
                self.elements.append(element)
                text = element.text
                if tag == "label":
                    label = _Label(element, attributes.get("for"))
                    self.labels.append(label)
            if tag == "br":
                self._add_text(" ")

        if tag not in VOID:
            collapsed = tag == "details" and "open" not in attributes
            self.frames.append(_Frame(tag, hidden or tag in WITHHOLD_BODY, in_head, text, form, label, inline_script,
                                      collapsed))

    def handle_endtag(self, tag):
        if self.editor_available:
            super().handle_endtag(tag)
        for index in range(len(self.frames) - 1, -1, -1):
            if self.frames[index].tag == tag:
                del self.frames[index:]
                break

    def _add_text(self, data):
        if not self.frames or self.frames[-1].hidden or self.frames[-1].collapsed:
            return
        if self.frames[-1].in_head and self.frames[-1].tag != "title":
            return
        for frame in self.frames:
            if frame.text is not None:
                frame.text.add(data)

    def handle_data(self, data):
        if self.editor_available:
            super().handle_data(data)
        if self.frames and self.frames[-1].inline_script:
            if 'getElementById("catalog")' in data and "container.appendChild(card)" in data:
                self.catalog_captions.update(_CATALOG_CAPTION.findall(data))
            if 'getElementById("lesson")' in data and "box.innerHTML" in data:
                self.lesson_captions.update(label for label, anchor in _LESSON_ANCHORS.items()
                                            if anchor in data and f"'>{label}</a>" in data)
        self._add_text(data)

    def display(self, text):
        visible = clean_text(text.value)
        if text.clipped or len(visible) > MAX_TEXT:
            self.partial = True
        return visible[:MAX_TEXT].rstrip()
