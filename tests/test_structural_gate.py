"""Structural gate unit tests (components). The frozen calibration set lives in
tests/test_structural_gate_calibration.py and its bodies are immutable."""
import ast
import pytest

from agenty.structural_gate import (
    PreservedPath, StructuralRule, StructuralResult, aggregate_status,
    R_GUARD_CALL, R_GUARD_PARAM, R_GUARD_DEFAULT, R_GUARD_COND,
    E_PROSE, E_SYMBOL, E_ARG, E_REGEX, A_QUARANTINED,
)


def test_reason_codes_are_distinct_strings():
    codes = {R_GUARD_CALL, R_GUARD_PARAM, R_GUARD_DEFAULT, R_GUARD_COND,
             E_PROSE, E_SYMBOL, E_ARG, E_REGEX, A_QUARANTINED}
    assert len(codes) == 9
    assert all(c.startswith("eyeball:") for c in (E_PROSE, E_SYMBOL, E_ARG, E_REGEX))


def test_aggregate_status_fail_beats_eyeball_beats_pass():
    assert aggregate_status([]) == "pass"
    assert aggregate_status([E_PROSE]) == "needs_eyeball"
    assert aggregate_status([E_PROSE, R_GUARD_PARAM]) == "fail"
    assert aggregate_status([A_QUARANTINED]) == "pass"   # allowed, logged, not a defect


from agenty.structural_gate import extract_code_blocks


def test_extract_whole_sketch_when_parseable():
    mods = extract_code_blocks("def f(x):\n    return x\n")
    assert len(mods) == 1 and isinstance(mods[0], ast.Module)


def test_extract_fenced_blocks_from_mixed_prose():
    sketch = "Refactor as follows:\n```python\ndef g(y):\n    return y\n```\ntext after"
    mods = extract_code_blocks(sketch)
    assert any(isinstance(n, ast.FunctionDef) and n.name == "g"
               for m in mods for n in m.body)


def test_extract_def_anchored_region_without_fences():
    sketch = ("prose line that is not code\n"
              "def h(z):\n    a = z + 1\n    return a\n"
              "more prose that breaks parsing entirely $$$\n")
    mods = extract_code_blocks(sketch)
    assert any(isinstance(n, ast.FunctionDef) and n.name == "h"
               for m in mods for n in m.body)


def test_extract_pure_prose_returns_empty():
    assert extract_code_blocks("add a comment documenting the guard") == []
