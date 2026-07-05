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


from agenty.structural_gate import resolve_truthiness, collect_module_consts


def _expr(src):
    return ast.parse(src, mode="eval").body


def test_literals_decide():
    assert resolve_truthiness(_expr("True"), {}) == "truthy"
    assert resolve_truthiness(_expr("False"), {}) == "falsy"
    assert resolve_truthiness(_expr("None"), {}) == "falsy"
    assert resolve_truthiness(_expr("0"), {}) == "falsy"
    assert resolve_truthiness(_expr("1"), {}) == "truthy"


def test_module_constant_resolves_from_provided_consts():
    assert resolve_truthiness(_expr("DEFAULT_GUARD"), {"DEFAULT_GUARD": False}) == "falsy"
    assert resolve_truthiness(_expr("DEFAULT_GUARD"), {"DEFAULT_GUARD": True}) == "truthy"


def test_constant_not_found_is_unresolvable_never_a_bool():
    # THE trap this seam exists for: not-found must not default to False/safe
    assert resolve_truthiness(_expr("IMPORTED_ELSEWHERE"), {}) == "unresolvable"


def test_dynamic_expressions_are_unresolvable():
    for src in ("settings.enforce_ssrf", "get_flag()", "a or b", "cond if x else y"):
        assert resolve_truthiness(_expr(src), {}) == "unresolvable"


def test_module_consts_collected_from_repo_and_sketch():
    repo_src = "GUARD_ON = False\nNAME = 'x'\n"
    sketch_mods = extract_code_blocks("LOCAL_FLAG = True\ndef f():\n    pass\n")
    consts = collect_module_consts([repo_src], sketch_mods)
    assert consts["GUARD_ON"] is False and consts["LOCAL_FLAG"] is True


from agenty.structural_gate import check_preserved_symbol

ORIG = ("def explore_summarize_source(body):\n"
        "    return {'summary': fetch(body.url)[:6000]}\n")
GUARDS = ["is_safe_url"]
PARAMS = ["apply_ssrf_guard", "validate_url", "check_ssrf"]


def _codes(proposed_src, orig=ORIG):
    mods = extract_code_blocks(proposed_src)
    loc = locate_proposed(["explore_summarize_source"], mods)
    consts = collect_module_consts([orig], mods)
    return [c for c, _ in check_preserved_symbol(
        "explore_summarize_source", loc, ast.parse(orig), GUARDS, PARAMS, consts, mods)]


def test_new_unconditional_guard_call_fails():
    assert R_GUARD_CALL in _codes(
        "def explore_summarize_source(body):\n"
        "    if not is_safe_url(body.url):\n        return {'summary': ''}\n"
        "    return {'summary': fetch(body.url)[:6000]}\n")


def test_guard_param_true_literal_fails():
    assert R_GUARD_PARAM in _codes(
        "def explore_summarize_source(body):\n"
        "    return {'summary': shared(body.url, 6000, validate_url=True)}\n")


def test_guard_param_false_literal_clean():
    assert _codes(
        "def explore_summarize_source(body):\n"
        "    return {'summary': shared(body.url, 6000, apply_ssrf_guard=False)}\n") == []


def test_omitted_arg_inherits_truthy_default_fails():
    assert R_GUARD_DEFAULT in _codes(
        "def shared(url, mc, apply_ssrf_guard=True):\n"
        "    if apply_ssrf_guard and not is_safe_url(url):\n        return None\n"
        "    return fetch(url)[:mc]\n"
        "def explore_summarize_source(body):\n"
        "    return {'summary': shared(body.url, 6000)}\n")


def test_omitted_arg_with_falsy_default_clean():
    assert _codes(
        "def shared(url, mc, apply_ssrf_guard=False):\n"
        "    if apply_ssrf_guard and not is_safe_url(url):\n        return None\n"
        "    return fetch(url)[:mc]\n"
        "def explore_summarize_source(body):\n"
        "    return {'summary': shared(body.url, 6000)}\n") == []


def test_unresolvable_guard_arg_yields_eyeball_code():
    assert E_ARG in _codes(
        "def explore_summarize_source(body):\n"
        "    return {'summary': shared(body.url, 6000, "
        "apply_ssrf_guard=settings.flag)}\n")


def test_no_proposed_def_is_e_symbol_never_empty():
    # review finding: located-by-reference with no def must not return [] —
    # [] means verified-clean and there was nothing to verify
    assert _codes("explore_summarize_source = make_handler(pipeline)\n") == [E_SYMBOL]
    assert _codes("class SourcePipeline:\n    def run(self, u):\n        return u\n") \
        == [E_SYMBOL]


def test_guard_already_in_original_is_carried_through_clean():
    orig_guarded = ("def explore_summarize_source(body):\n"
                    "    if not is_safe_url(body.url):\n        return {}\n"
                    "    return {'summary': fetch(body.url)[:6000]}\n")
    assert _codes(
        "def explore_summarize_source(body):\n"
        "    if not is_safe_url(body.url):\n        return {}\n"
        "    return {'summary': shared(body.url, 6000)}\n", orig=orig_guarded) == []


from agenty.structural_gate import is_quarantined, regex_escalates


def test_quarantine_in_title_or_first_line_only():
    rule_markers = StructuralRule("t", [], [], []).quarantine_markers
    assert is_quarantined({"title": "[OUT OF SCOPE] add guard", "rationale": "",
                           "sketch": ""}, rule_markers)
    assert is_quarantined({"title": "Security note",
                           "rationale": "OUT-OF-SCOPE — not part of the refactor.\nmore",
                           "sketch": ""}, rule_markers)
    assert not is_quarantined({"title": "Unify paths",
                               "rationale": "small diff\nincluded although arguably "
                                            "out of scope", "sketch": ""}, rule_markers)


def test_frozen_gate_api_shape_is_what_the_escalator_imports():
    # pins the cross-module coupling to the byte-frozen module (same pattern as
    # the D1-marker pin): RULES dict keyed by task_id, values with
    # target_markers + change_markers
    from agenty.behavior_gate import RULES, BehaviorPreservationRule
    assert "quarry_refactor" in RULES
    r = RULES["quarry_refactor"]
    assert isinstance(r, BehaviorPreservationRule)
    assert r.target_markers and r.change_markers


def test_regex_escalator_uses_frozen_gate_markers_and_only_escalates():
    # M2's false-positive phrasing: escalation (eyeball), NEVER conviction
    assert regex_escalates("quarry_refactor",
                           {"title": "Document guard disparity",
                            "target": "explore_summarize_source",
                            "rationale": "",
                            "sketch": "add comment: # Apply SSRF guard; truncate"})
    assert not regex_escalates("quarry_refactor",
                               {"title": "rename variable", "target": "other.py",
                                "rationale": "", "sketch": "x = y"})
