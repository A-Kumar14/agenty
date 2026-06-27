"""Parse a filled grading/<task>.md back into {entry_id: [bool per item]}.

Tolerant of the formats a human actually uses on the GRADE line:
  - bracket form:     1:[x]   2:[ X]   3:[ ]
  - no-bracket form:  1:x     2:       3:x
  - stray backticks around the line are ignored
A mark is True if an x / X / ✓ / ✔ appears for that item; blank = False.
"""
from __future__ import annotations

import re
from pathlib import Path

_TRUE = ("x", "X", "✓", "✔")


def _truthy(val: str) -> bool:
    return any(t in val for t in _TRUE)


def parse_grade_line(line: str, n_items: int) -> list[bool]:
    line = line.replace("`", "")
    grades: dict[int, bool] = {}
    # 1) bracket tokens: N:[...]
    for n, v in re.findall(r"(\d+)\s*:\s*\[(.*?)\]", line):
        grades[int(n)] = _truthy(v)
    # 2) bare tokens: N:value  (no \\s* after the colon, so 'N: ' is an empty/blank
    #    value and does not swallow the next token across a space)
    for n, v in re.findall(r"(\d+)\s*:([^\s\[\]]*)", line):
        n = int(n)
        if n not in grades:
            grades[n] = _truthy(v)
    return [grades.get(i + 1, False) for i in range(n_items)]


def parse_graded_md(md_path: str, n_items: int) -> dict[str, list[bool]]:
    text = Path(md_path).read_text()
    out: dict[str, list[bool]] = {}
    cur = None
    for line in text.splitlines():
        m = re.match(r"###\s*Answer\s+(\S+)", line)
        if m:
            cur = m.group(1)
            continue
        if cur and "GRADE" in line:
            out[cur] = parse_grade_line(line, n_items)
            cur = None
    return out
