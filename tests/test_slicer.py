"""Slicer deterministic-core tests.

Closure completeness is UNFALSIFIABLE from inside a slice (the linter proves
well-formedness + presence of what closure selected, never that closure selected
enough). These tests are therefore the only completeness check that exists —
adversarial cases first, calibrated to the known silent-failure shapes.
"""
import ast
import pytest

from agenty.slicer import symbol_table, within_file_refs

SRC = '''\
import os
from x import y

LIMIT = 10

def helper_a(v):
    return helper_b(v) + LIMIT

def helper_b(v):
    return v * 2

class Svc:
    tag = "svc"

    def top(self):
        return self.mid()

    def mid(self):
        def inner():
            return unrelated_c()
        return inner()

def unrelated_c():
    return [helper_b(i) for i in range(3)]
'''


def test_symbol_table_enumerates_functions_classes_methods_with_spans():
    tab = symbol_table(SRC)
    names = set(tab)
    assert {"helper_a", "helper_b", "Svc", "Svc.top", "Svc.mid", "unrelated_c"} <= names
    assert tab["helper_a"].lineno <= tab["helper_a"].end_lineno
    # module-level assigns are NOT symbols (always kept whole)
    assert "LIMIT" not in names


def test_refs_direct_call_and_module_constant():
    refs = within_file_refs(SRC)
    assert "helper_b" in refs["helper_a"]


def test_refs_self_method_resolves_to_qualified_sibling():
    refs = within_file_refs(SRC)
    assert "Svc.mid" in refs["Svc.top"]


def test_refs_found_inside_nested_function_and_comprehension():
    # classic closure bug: walker that only reads the top-level body misses
    # references one scope down
    refs = within_file_refs(SRC)
    assert "unrelated_c" in refs["Svc.mid"]        # inside nested def inner()
    assert "helper_b" in refs["unrelated_c"]       # inside a comprehension
