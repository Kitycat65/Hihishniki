"""Build a bounded diff and keep its evidence tied to source coordinates."""

import json
from collections import Counter
from dataclasses import dataclass
from difflib import SequenceMatcher
from io import StringIO


DIFF_LIMIT = 12_000
SOURCE_LIMIT = 512_000
MATCH_LIMIT = 1_000_000


class DiffTooLarge(ValueError):
    pass


@dataclass(frozen=True)
class Row:
    path: str
    side: str
    line: int
    source: str
    changed: bool

    def evidence(self):
        return dict(path=self.path, side=self.side, line=self.line,
                    excerpt=self.source.rstrip("\r\n"))


def _groups(before, after):
    # Trim identical edges before counting matches. This keeps small changes
    # in large repetitive files cheap without treating repeated lines as junk.
    start = 0
    end = 0
    shared = min(len(before), len(after))
    while start < shared and before[start] == after[start]:
        start += 1
    while end < shared - start and before[-end - 1] == after[-end - 1]:
        end += 1
    left = before[start:len(before) - end]
    right = after[start:len(after) - end]
    counts = Counter(right)
    if sum(count * counts[line] for line, count in Counter(left).items()) > MATCH_LIMIT:
        raise DiffTooLarge
    diff = SequenceMatcher(None, left, right, autojunk=False)
    if start:
        yield "equal", start - 1, start, start - 1, start
    for tag, i, j, k, m in diff.get_opcodes():
        yield tag, start + i, start + j, start + k, start + m
    if end:
        yield "equal", len(before) - end, len(before) - end + 1, len(after) - end, len(after) - end + 1


def build_diff(changes):
    if sum(len(path) + len(before) + len(after) for path, before, after in changes) > SOURCE_LIMIT:
        raise DiffTooLarge
    rows = {}
    diff = {}
    size = 0
    for path, original, updated in sorted(changes):
        if original == updated:
            continue
        before = StringIO(original, newline="").readlines()
        after = StringIO(updated, newline="").readlines()
        rendered = []
        groups = list(_groups(before, after))
        for index, (tag, i, j, k, m) in enumerate(groups):
            if tag == "equal":
                # Show one unchanged line at each edge of a changed block.
                positions = set()
                if index:
                    positions.add(k)
                if index < len(groups) - 1:
                    positions.add(m - 1)
                sections = [("=", "after", after, sorted(positions))]
            else:
                sections = [("-", "before", before, range(i, j)),
                            ("+", "after", after, range(k, m))]
            for marker, side, source, positions in sections:
                for position in positions:
                    line = source[position]
                    excerpt = line.rstrip("\r\n")
                    ending = {"\n": "", "\r\n": " [CRLF]", "\r": " [CR]",
                              "": " [без перевода строки]"}[line[len(excerpt):]]
                    key = f"L{len(rows) + 1}"
                    label = f"{key} {marker} {position + 1}{ending} | {excerpt}"
                    size += len(label) + 1
                    if size > DIFF_LIMIT:
                        raise DiffTooLarge
                    rows[key] = Row(path, side, position + 1, line, marker != "=")
                    rendered.append(label)
        diff[path] = "\n".join(rendered)
    if len(json.dumps(diff, ensure_ascii=False)) > DIFF_LIMIT:
        raise DiffTooLarge
    return diff, rows
