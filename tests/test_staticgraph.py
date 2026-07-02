"""Tests for agenty.staticgraph — the D3 extractor.

The tri-state guardrail test (test_decorator_registration_is_unknown_dynamic) is the
one that fails if UNKNOWN_DYNAMIC ever degrades to CONFIRMED_ZERO. See
docs/superpowers/phase1/01-design-decisions.md D2.
"""
from pathlib import Path

import pytest

from agenty.staticgraph import CallerStatus, build_graph

FIXTURES = Path(__file__).parent / "fixtures"
ENGEL = Path("/Users/arsshkumar/projects/engel/backend")
QUARRY = Path("/Users/arsshkumar/projects/quarry/backend")


@pytest.fixture(scope="module")
def mini():
    return build_graph(FIXTURES / "minirepo")


@pytest.fixture(scope="module")
def dyn():
    return build_graph(FIXTURES / "dynrepo")


# --- import-edge resolution -------------------------------------------------

def test_absolute_from_import_resolves(mini):
    assert "pkg/core.py" in mini["pkg/api.py"].imports
    assert "pkg/api.py" in mini["pkg/core.py"].imported_by


def test_relative_import_resolves(mini):
    assert "pkg/core.py" in mini["pkg/rel.py"].imports
    assert "pkg/rel.py" in mini["pkg/core.py"].imported_by


def test_commented_import_is_not_an_edge(mini):
    # api.py contains '# from pkg.dead import x' — comments must never create edges
    assert "pkg/api.py" not in mini["pkg/dead.py"].imported_by
    assert mini["pkg/dead.py"].imported_by == []


# --- tri-state caller status --------------------------------------------------

def test_has_callers(mini):
    assert mini["pkg/core.py"].caller_status is CallerStatus.HAS_CALLERS


def test_confirmed_zero(mini):
    node = mini["pkg/dead.py"]
    assert node.caller_status is CallerStatus.CONFIRMED_ZERO
    assert node.dynamic_markers == []
    assert node.has_unresolved_dynamic is False


def test_decorator_registration_is_unknown_dynamic(mini):
    """GUARDRAIL (D2): blocks the regression where a decorator-registered file with
    zero static in-edges collapses to CONFIRMED_ZERO. That regression recreates the
    engel_security §2 failure with a graph fact as false corroboration — a confident
    false 'dead code' signal that looks MORE rigorous than no signal at all."""
    node = mini["pkg/api.py"]
    assert node.caller_status is CallerStatus.UNKNOWN_DYNAMIC
    assert node.caller_status is not CallerStatus.CONFIRMED_ZERO
    assert any("decorator" in m for m in node.dynamic_markers)


def test_string_literal_module_ref_is_unknown_dynamic(mini):
    # core.py holds the literal "pkg.plugin" — plugin.py cannot be confirmed dead
    node = mini["pkg/plugin.py"]
    assert node.caller_status is CallerStatus.UNKNOWN_DYNAMIC
    assert any("string-ref" in m for m in node.dynamic_markers)


# --- dynamic check runs on the NONZERO branch too (reviewer's ordering fix) ---

def test_unresolved_dynamic_flags_file_with_callers(dyn):
    """b.py has a real static caller (a.py) AND the repo has an unresolved
    importlib.import_module(<non-literal>). Status stays HAS_CALLERS (edges are
    real) but has_unresolved_dynamic must be True: the caller list may be
    incomplete. HAS_CALLERS must never mask the unknown."""
    node = dyn["b.py"]
    assert node.caller_status is CallerStatus.HAS_CALLERS
    assert node.has_unresolved_dynamic is True
    assert any("unresolved-dynamic-import" in m for m in node.dynamic_markers)


def test_unresolved_dynamic_prevents_confirmed_zero(dyn):
    # dead2.py has zero edges, but the repo-wide unresolved dynamic import means
    # it can't be confirmed dead
    assert dyn["dead2.py"].caller_status is CallerStatus.UNKNOWN_DYNAMIC


# --- symbols_called_from (best-effort, milestone-2 feed) ----------------------

def test_symbols_called_from(mini):
    callers = mini["pkg/core.py"].symbols_called_from.get("helper", [])
    assert "pkg/api.py" in callers
    assert "pkg/rel.py" in callers


# --- live-repo tests (D3-binding) ---------------------------------------------

@pytest.mark.skipif(not ENGEL.exists(), reason="engel repo not present")
def test_engel_twilio_verify_confirmed_zero():
    """The verified motivating fact (01-design-decisions.md D2): twilio_verify.py has
    zero live importers; its only reference is a commented-out import."""
    g = build_graph(ENGEL)
    node = g["app/services/twilio_verify.py"]
    assert node.imported_by == []
    assert node.caller_status is CallerStatus.CONFIRMED_ZERO


@pytest.mark.skipif(not QUARRY.exists(), reason="quarry repo not present")
def test_quarry_search_service_has_callers():
    g = build_graph(QUARRY)
    node = g["services/search_service.py"]
    assert node.caller_status is CallerStatus.HAS_CALLERS
    assert "routers/explore.py" in node.imported_by  # function-level import counts
    assert "routers/chat.py" in node.imported_by


# --- file_skeleton (grounds the D2 role pass; bodies stripped, decorators verbatim) ---

def test_skeleton_keeps_signatures_docstrings_drops_bodies():
    from agenty.staticgraph import file_skeleton
    src = FIXTURES / "minirepo" / "pkg" / "core.py"
    sk = file_skeleton(src)
    assert "def helper(x)" in sk
    assert "Imported by api.py" in sk          # module docstring kept
    assert "return x + 1" not in sk            # body stripped


def test_skeleton_keeps_decorator_arguments_verbatim():
    """@router.get("/thing") — the route path is the single most useful fact for
    http_endpoints labeling; truncating at the decorator name would starve D2."""
    from agenty.staticgraph import file_skeleton
    sk = file_skeleton(FIXTURES / "minirepo" / "pkg" / "api.py")
    assert "@router.get('/thing')" in sk or '@router.get("/thing")' in sk


def test_skeleton_keeps_module_and_class_level_assignments():
    # config-style fields (name: str = "") are the signal for config_secrets
    from agenty.staticgraph import file_skeleton
    sk = file_skeleton(FIXTURES / "minirepo" / "pkg" / "core.py")
    assert "PLUGIN_MODULE" in sk


# --- liveness truth fixes (from the first live coverage run) -------------------

def test_package_init_gets_implicit_ancestor_edges():
    """Importing pkg.core EXECUTES pkg/__init__.py at runtime — the ancestor
    package inits must receive in-edges, or the graph asserts dormant_or_dead
    for files that run on every import (a confidently-wrong liveness fact)."""
    g = build_graph(FIXTURES / "minirepo")
    node = g["pkg/__init__.py"]
    assert "pkg/api.py" in node.imported_by
    assert node.caller_status is CallerStatus.HAS_CALLERS


def test_pytest_convention_is_unknown_dynamic():
    """Test files have zero static in-edges but pytest invokes them by discovery
    convention — dynamic dispatch the import graph cannot see. dormant_or_dead
    here is factually wrong; unknown_dynamic is the honest arm."""
    g = build_graph(FIXTURES / "minirepo")
    node = g["tests/test_thing.py"]
    assert node.caller_status is CallerStatus.UNKNOWN_DYNAMIC
    assert any("convention:pytest" in m for m in node.dynamic_markers)
