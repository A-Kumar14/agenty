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
