"""Compare literal href/action attributes, including tags in JS templates."""

import re
from bisect import bisect_right
from collections import Counter


_TAG = re.compile(r'''<!--.*?(?:-->|$)|<[a-z][\w:-]*\b((?:"[^"]*"|'[^']*'|[^"'<>])*)>''',
                  re.I | re.S)
_ATTRIBUTE = re.compile(r'''\s+([^\s=/>]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?''')


def _addresses(source):
    endings = [match.end() for match in re.finditer(r"\r\n|\r|\n", source)]
    for tag in _TAG.finditer(source):
        if tag[1] is None:
            continue
        for attr in _ATTRIBUTE.finditer(tag[1]):
            name = attr[1].lower()
            if name in {"href", "action"}:
                value = next((value for value in attr.groups()[1:] if value is not None), None)
                start = bisect_right(endings, tag.start(1) + attr.start(1)) + 1
                end = bisect_right(endings, tag.start(1) + attr.end() - 1) + 1
                yield (name, value), start, end


def compare_addresses(changes, changed_rows):
    """Return changed addresses by file and evidence of edits with preserved addresses."""
    differences = []
    preserved = []
    for path, before, after in changes:
        rows = changed_rows.get(path)
        if not rows:
            continue
        sides = {"before": list(_addresses(before)), "after": list(_addresses(after))}
        old = [value for value, _, _ in sides["before"]]
        new = [value for value, _, _ in sides["after"]]
        if not old and not new:
            continue

        touched = []
        for side, source, other in (("before", old, new), ("after", new, old)):
            candidates = Counter(source) - Counter(other)
            spans = [(start, end) for value, start, end in sides[side]
                     if not candidates or value in candidates]
            matching = [row for row in rows if row.side == side
                        and any(start <= row.line <= end for start, end in spans)]
            touched.extend(matching[:2])
        if old != new:
            # The change can also invalidate a tag on a line preceding its address.
            differences.append(touched or rows[:1])
        else:
            preserved.extend(touched or rows[:1])
    return differences, preserved
