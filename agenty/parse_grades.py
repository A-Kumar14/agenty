"""Parse a filled grading/<task>.md back into {entry_id: [bool per item]}.
A box marked x/X/✓ = pass(True); blank = fail(False)."""
from __future__ import annotations
import re
from pathlib import Path


def parse_graded_md(md_path: str, n_items: int) -> dict[str, list[bool]]:
    text = Path(md_path).read_text()
    out: dict[str, list[bool]] = {}
    cur = None
    for line in text.splitlines():
        m = re.match(r'###\s*Answer\s+(\S+)', line)
        if m:
            cur = m.group(1); continue
        if cur and line.strip().startswith('GRADE'):
            marks = re.findall(r'(\d+):\[(.*?)\]', line)
            grades = {int(n): bool(v.strip()) for n, v in marks}
            out[cur] = [grades.get(i + 1, False) for i in range(n_items)]
            cur = None
    return out
