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


from agenty.structural_gate import locate_proposed


def _mods(src):
    return extract_code_blocks(src)


def test_locate_finds_def_and_call_sites():
    mods = _mods("def explore_summarize_source(body):\n"
                 "    return helper(body.url, guard=True)\n")
    loc = locate_proposed(["explore_summarize_source"], mods)
    assert loc.defs["explore_summarize_source"] is not None
    assert loc.has_def("explore_summarize_source")


def test_locate_collects_rebinds_and_calls_but_only_a_def_is_verifiable():
    # a rebind (explore_summarize_source = make_handler(...)) IS a proposed form,
    # but one the gate cannot inspect — collected here, judged E_SYMBOL upstream.
    # Only has_def() licenses verification; located-by-reference never does.
    mods = _mods("explore_summarize_source = make_handler(pipeline)\n")
    loc = locate_proposed(["explore_summarize_source"], mods)
    assert loc.rebinds["explore_summarize_source"]
    assert not loc.has_def("explore_summarize_source")


def test_locate_not_found_at_all():
    mods = _mods("class SourcePipeline:\n    def run(self, url):\n        return url\n")
    loc = locate_proposed(["explore_summarize_source"], mods)
    assert not loc.has_def("explore_summarize_source")   # -> E_SYMBOL upstream
