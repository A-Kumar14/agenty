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


from agenty.slicer import closure

CHAIN_SRC = '''\
def gate(f):
    def wrap(*a):
        if not check():
            raise PermissionError
        return f(*a)
    return wrap

def check():
    return probe()

def probe():
    return True

HANDLER = _validate

def _validate(x):
    return sanitize(x)

def sanitize(x):
    return x.strip()

@gate
def handler(x):
    return HANDLER(x)

class Svc:
    def top(self):
        return self.mid()
    def mid(self):
        return self.deep()
    def deep(self):
        return leaf()

def leaf():
    return 1

def dyn(x):
    fn = getattr(__import__("m"), "impl_" + x)   # unresolvable by design
    return fn(x)

def impl_a(x):
    return x
'''


def test_closure_transitive_self_method_chain_depth_3():
    # A calls B calls C via self; selecting A must pull B AND C — a depth-1
    # graph is the classic silent closure bug
    keep = closure({"Svc.top"}, CHAIN_SRC)
    assert {"Svc.top", "Svc.mid", "Svc.deep", "leaf"} <= keep


def test_closure_pulls_decorator_definition_and_its_transitive_guards():
    # the guard lives in the decorator body (and two hops down); eliding it would
    # hide exactly the security-evidence class M2 must not hide
    keep = closure({"handler"}, CHAIN_SRC)
    assert {"gate", "check", "probe"} <= keep


def test_closure_module_constant_indirection_pulls_target():
    # handler calls HANDLER; HANDLER = _validate is a module assign (always kept);
    # the assign's reference pulls _validate's BODY, transitively sanitize too
    keep = closure({"handler"}, CHAIN_SRC)
    assert {"_validate", "sanitize"} <= keep


def test_dynamic_dispatch_degrades_to_signature_visible_NOT_resolved():
    # DESIGNED DEGRADATION — do not "fix" into a resolver. getattr/string dispatch
    # is out of scope for pure-AST closure; impl_a must NOT be pulled by closure.
    # Task 3 asserts the other half: its signature stays visible in the render.
    keep = closure({"dyn"}, CHAIN_SRC)
    assert "impl_a" not in keep


def test_closure_selecting_class_keeps_all_its_methods():
    keep = closure({"Svc"}, CHAIN_SRC)
    assert {"Svc.top", "Svc.mid", "Svc.deep"} <= keep
