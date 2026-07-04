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


INHERIT_SRC = '''\
class BaseAuth:
    def authorize(self, user):
        if not user.is_admin:           # load-bearing guard
            raise PermissionError("denied")
        return True

class AdminAuth(BaseAuth):
    def authorize(self, user):
        return super().authorize(user) and self.extra_check(user)

    def extra_check(self, user):
        return user.token_valid

def endpoint(user):
    return AdminAuth().authorize(user)
'''


def test_closure_super_call_pulls_same_file_base_class_bodies():
    # gate-1 BLOCKER: super().authorize's guard body must not elide away
    keep = closure({"endpoint"}, INHERIT_SRC)
    assert {"BaseAuth", "BaseAuth.authorize"} <= keep


def test_closure_selecting_subclass_pulls_same_file_base():
    keep = closure({"AdminAuth"}, INHERIT_SRC)
    assert "BaseAuth.authorize" in keep


def test_closure_selecting_only_the_super_calling_method_pulls_base():
    keep = closure({"AdminAuth.authorize"}, INHERIT_SRC)
    assert "BaseAuth.authorize" in keep


CLASSBODY_SRC = '''\
def _strict_check(req):
    return req.signed and req.fresh

class Middleware:
    validator = _strict_check

    def process(self, req):
        if not self.validator(req):
            raise PermissionError
        return req

def entry(req):
    return Middleware().process(req)
'''


def test_closure_class_body_function_ref_assign_pulls_target_body():
    # gate-1 IMPORTANT: class bodies always render, so 'validator = _strict_check'
    # visibly points at a body that must therefore be kept
    keep = closure({"entry"}, CLASSBODY_SRC)
    assert "_strict_check" in keep


def test_assign_edges_read_value_side_only_not_targets():
    # gate-1 NOTE: 'config = 5' rebinds the name; it must NOT pull a top-level
    # function that happens to share the target's name
    src = (
        "def config():\n"
        "    return 1\n"
        "\n"
        "config = 5\n"
        "\n"
        "def user(x):\n"
        "    return x\n"
    )
    keep = closure({"user"}, src)
    assert "config" not in keep


SELF_INHERIT_SRC = '''\
class Base:
    def guard(self):
        return check()          # load-bearing body

class Sub(Base):
    def run(self):
        return self.guard()     # guard defined ONLY on Base

def check():
    return 1
'''


def test_closure_self_call_to_inherited_method_pulls_base_body():
    # gate-1 re-review: same silent-body-loss class as super(), via self.attr
    keep = closure({"Sub.run"}, SELF_INHERIT_SRC)
    assert {"Base.guard", "check"} <= keep


GRANDPARENT_SRC = '''\
class A:
    def guard(self):
        return deep_check()

class B(A):
    pass

class C(B):
    def run(self):
        return self.guard()

def deep_check():
    return 1
'''


def test_closure_self_inherited_resolves_across_two_levels():
    keep = closure({"C.run"}, GRANDPARENT_SRC)
    assert {"A.guard", "deep_check"} <= keep


META_SRC = '''\
class Meta(type):
    def __call__(cls, *a):
        audit(cls)
        return super().__call__(*a)

class C(metaclass=Meta):
    pass

def audit(x):
    return x

def entry():
    return C()
'''


def test_closure_metaclass_keyword_base_pulled_via_class_edge():
    keep = closure({"entry"}, META_SRC)
    assert {"Meta", "Meta.__call__", "audit"} <= keep


DIAMOND_SRC = '''\
class L:
    def guard(self):
        return left_check()

class R:
    def guard(self):
        return right_check()

class D(L, R):
    def run(self):
        return self.guard()

def left_check():
    return 1

def right_check():
    return 2
'''


def test_closure_diamond_inheritance_pulls_all_candidate_bodies():
    # gate-1 closing: first-hit over set-ordered bases was nondeterministic and
    # could elide the MRO-executing body (under-pull). Accumulate-all: both
    # candidates kept, deterministic, MRO question mooted.
    keep = closure({"D.run"}, DIAMOND_SRC)
    assert {"L.guard", "R.guard", "left_check", "right_check"} <= keep


from agenty.slicer import render_slice, ELIDE_MARK, SLICE_HEADER

RENDER_SRC = '''\
"""Module doc."""
import os

# Auth disabled — kept on disk (comment-borne evidence, must survive)
API_MODE = "dev"

@app.get("/keep")
def kept(x):
    # inline comment inside kept body must survive verbatim
    return x + 1

def elided(y):
    """Docstring stays."""
    secret = y * 2
    return secret

class C:
    attr = 1
    def m_kept(self):
        return 1
    def m_elided(self):
        return 2
'''


def test_render_parses_and_elides_only_unselected_bodies():
    out = render_slice(RENDER_SRC, {"kept", "C.m_kept"})
    ast.parse(out)                                   # linter precondition
    assert "return x + 1" in out                     # kept body verbatim
    assert "# inline comment inside kept body" in out
    assert "secret = y * 2" not in out               # elided body gone
    assert ELIDE_MARK in out
    assert "def m_kept" in out and "return 1" in out
    assert "return 2" not in out


def test_render_keeps_signatures_decorators_docstrings_module_level():
    out = render_slice(RENDER_SRC, {"kept"})
    assert 'def elided(y):' in out                   # signature visible
    assert '"""Docstring stays."""' in out
    assert '@app.get("/keep")' in out                # decorator verbatim
    assert "# Auth disabled — kept on disk" in out   # module-level comment
    assert 'API_MODE = "dev"' in out
    assert "class C:" in out and "attr = 1" in out


def test_render_header_note_present_and_file_still_parses():
    out = render_slice(RENDER_SRC, {"kept"})
    assert out.startswith(SLICE_HEADER)
    ast.parse(out)


def test_render_dynamic_dispatch_target_signature_visible():
    # second half of the designed degradation: closure didn't pull impl_a,
    # but the render still SHOWS it exists (signature, not hole)
    out = render_slice(CHAIN_SRC, closure({"dyn"}, CHAIN_SRC))
    assert "def impl_a(x):" in out
    assert ELIDE_MARK in out


def test_render_docstring_only_body_left_intact():
    src = 'def d():\n    """only doc."""\n'
    out = render_slice(src, set())
    ast.parse(out)
    assert '"""only doc."""' in out


from agenty.slicer import lint_slice


def test_lint_passes_a_good_render():
    keep = {"kept", "C.m_kept"}
    out = render_slice(RENDER_SRC, keep)
    assert lint_slice(RENDER_SRC, out, keep) == []


def test_lint_catches_unparseable_and_missing_kept_body_and_lost_imports():
    keep = {"kept"}
    good = render_slice(RENDER_SRC, keep)
    assert lint_slice(RENDER_SRC, "def broken(:", keep) != []
    assert lint_slice(RENDER_SRC, good.replace("return x + 1", ""), keep) != []
    assert lint_slice(RENDER_SRC, good.replace("import os\n", ""), keep) != []


import json
from agenty.slicer import enforce_slices, SLICE_MIN_FILE_TOKENS


def _bulk(n=2000):
    # bulk must be an ELIDABLE BODY, not module-level padding: the renderer
    # preserves module-level content verbatim, so module padding makes the token
    # keep-fraction ~1 and (correctly) forces whole — a fixture padded that way
    # asserts the wrong outcome for a happy-path slice
    return "\n\ndef bulk_data():\n" + "    x = 1\n" * n


def _mk_repo(tmp_path):
    (tmp_path / "big.py").write_text(RENDER_SRC + _bulk())              # > floor
    (tmp_path / "small.py").write_text("X = 1\n")                        # < floor
    (tmp_path / "chain.py").write_text(CHAIN_SRC + _bulk())
    return tmp_path


def _tree(reason_big="analysis surface", task_type="security"):
    return {
        "goal": "g",
        "subgoals": [
            {"id": "n1", "description": "d", "depends_on": [], "agent_type": "sonnet",
             "code_context": [
                 {"path": "big.py", "symbols": [], "reason": reason_big},
                 {"path": "small.py", "symbols": [], "reason": "tiny"}],
             "constraints": []},
            {"id": "sink", "description": "merge", "depends_on": ["n1"],
             "agent_type": "sonnet", "code_context": [], "constraints": []},
        ],
        "edges": [{"from_id": "n1", "to_id": "sink", "select": ["findings"]}],
    }


def _choices(big_syms=("kept",), mode="slice", edit_target=False):
    return {"n1": [
        {"path": "big.py", "mode": mode, "symbols": list(big_syms),
         "edit_target": edit_target, "reason": "r"},
        {"path": "small.py", "mode": "slice", "symbols": ["anything"],
         "edit_target": False, "reason": "r"},
    ]}


def test_enforce_slices_happy_path_fills_symbols_and_logs_kept_tokens(tmp_path):
    repo = _mk_repo(tmp_path)
    tree2, log = enforce_slices(_tree(), _choices(), repo, task_type="security")
    n1 = tree2["subgoals"][0]
    big = next(f for f in n1["code_context"] if f["path"] == "big.py")
    assert "kept" in big["symbols"]                  # selected ∪ closure, final
    assert big["reason"] == "analysis surface"       # reason (liveness carrier) untouched
    sliced = [e for e in log if e["action"] == "slice"]
    assert sliced and {"kept_tokens", "whole_tokens"} <= set(sliced[0])


def test_trigger1_size_floor_forces_whole(tmp_path):
    repo = _mk_repo(tmp_path)
    tree2, log = enforce_slices(_tree(), _choices(), repo, task_type="security")
    small = next(f for f in tree2["subgoals"][0]["code_context"]
                 if f["path"] == "small.py")
    assert small["symbols"] == []                    # whole
    assert any(e["action"] == "whole" and e["trigger"] == "size-floor"
               and e["file"] == "small.py" for e in log)


def test_trigger3_empty_or_whole_mode_forces_whole(tmp_path):
    repo = _mk_repo(tmp_path)
    _, log = enforce_slices(_tree(), _choices(big_syms=()), repo, "security")
    assert any(e["trigger"] == "empty-selection" for e in log)


def test_trigger4_refactor_edit_target_forces_whole(tmp_path):
    repo = _mk_repo(tmp_path)
    _, log = enforce_slices(_tree(task_type="refactor"),
                            _choices(edit_target=True), repo, task_type="refactor")
    assert any(e["trigger"] == "refactor-edit-target" for e in log)
    # NOT triggered on non-refactor tasks
    _, log2 = enforce_slices(_tree(), _choices(edit_target=True), repo, "security")
    assert not any(e.get("trigger") == "refactor-edit-target" for e in log2)


def test_trigger5_matches_exact_d1_markers_only(tmp_path):
    repo = _mk_repo(tmp_path)
    for marker_reason in ("usage context of x.py (D1 widen)",
                          "usage context (D1 cross-context)"):
        _, log = enforce_slices(_tree(reason_big=marker_reason), _choices(),
                                repo, "security")
        assert any(e["trigger"] == "d1-usage-context" for e in log), marker_reason


def test_trigger5_no_false_positive_on_usage_prose(tmp_path):
    # real phrasing from the frozen engel_security tree — LLM prose containing
    # 'usage' must NOT force whole-file (a prose match silently kills the slice)
    repo = _mk_repo(tmp_path)
    tree = _tree(reason_big="shows credential usage and request construction")
    _, log = enforce_slices(tree, _choices(), repo, "security")
    assert not any(e.get("trigger") == "d1-usage-context" for e in log)
    assert any(e["action"] == "slice" for e in log)


def test_trigger5_markers_match_what_planner_actually_generates():
    # pins the cross-module coupling: if planner.py ever rephrases its generated
    # D1 reasons, this fails at build time instead of silently reopening the
    # engel_security false-alarm mechanism at grading time. The markers are
    # code-generated constants (planner.py d1-widen / d1-cross-context branches),
    # not prose — that's what makes exact matching sound.
    import inspect
    from agenty import planner as planner_mod
    from agenty.slicer import D1_MARKERS
    src = inspect.getsource(planner_mod)
    for m in D1_MARKERS:
        assert m in src, f"planner no longer generates marker {m!r}"


def test_xctx_nodes_are_never_sliced(tmp_path):
    repo = _mk_repo(tmp_path)
    tree = _tree()
    tree["subgoals"].insert(1, {
        "id": "xctx_dead", "description": "judge with usage", "depends_on": ["n1"],
        "agent_type": "sonnet",
        "code_context": [{"path": "big.py", "symbols": [],
                          "reason": "definition site"}],
        "constraints": []})
    choices = _choices()
    choices["xctx_dead"] = [{"path": "big.py", "mode": "slice", "symbols": ["kept"],
                             "edit_target": False, "reason": "r"}]
    tree2, log = enforce_slices(tree, choices, repo, "security")
    x = next(s for s in tree2["subgoals"] if s["id"] == "xctx_dead")
    assert x["code_context"][0]["symbols"] == []
    assert any(e["trigger"] == "xctx-node" for e in log)


def test_trigger2_keep_fraction_forces_whole(tmp_path):
    repo = _mk_repo(tmp_path)
    (repo / "big.py").write_text(RENDER_SRC)  # small file, no pad: keep most of it
    tree = _tree()
    # select everything -> kept fraction ~1 -> whole  (floor lowered for test)
    import agenty.slicer as S
    old = S.SLICE_MIN_FILE_TOKENS
    S.SLICE_MIN_FILE_TOKENS = 1
    try:
        _, log = enforce_slices(tree, _choices(big_syms=("kept", "elided", "C")),
                                repo, "security")
    finally:
        S.SLICE_MIN_FILE_TOKENS = old
    kf = [e for e in log if e["trigger"] == "keep-fraction"]
    assert kf
    # Cause-A/B discriminator (sampling gate): the raw LLM selection and the
    # post-closure keep-set must both be visible on the trip, so "LLM selected
    # large" (wants whole) is distinguishable from "small selection, closure
    # ballooned" (genuine entanglement)
    assert {"selected", "kept"} <= set(kf[0])


def test_hallucinated_symbols_dropped_then_empty_forces_whole(tmp_path):
    repo = _mk_repo(tmp_path)
    _, log = enforce_slices(_tree(), _choices(big_syms=("no_such_fn",)),
                            repo, "security")
    assert any(e["action"] == "drop-hallucinated-symbol" for e in log)
    assert any(e["trigger"] == "empty-selection" for e in log)


def test_file_set_is_frozen_choices_cannot_add_files(tmp_path):
    repo = _mk_repo(tmp_path)
    ch = _choices()
    ch["n1"].append({"path": "chain.py", "mode": "slice", "symbols": ["gate"],
                     "edit_target": False, "reason": "r"})
    tree2, log = enforce_slices(_tree(), ch, repo, "security")
    paths = {f["path"] for f in tree2["subgoals"][0]["code_context"]}
    assert "chain.py" not in paths                   # frozen M1 file set
    assert any(e["action"] == "drop-file-not-in-tree" for e in log)


def test_missing_choice_defaults_whole(tmp_path):
    repo = _mk_repo(tmp_path)
    tree2, log = enforce_slices(_tree(), {"n1": []}, repo, "security")
    big = next(f for f in tree2["subgoals"][0]["code_context"]
               if f["path"] == "big.py")
    assert big["symbols"] == []
    assert any(e["trigger"] == "no-choice-default-whole" for e in log)


def test_lint_allows_body_level_imports_to_vanish_with_elided_bodies():
    # round-2 sampling bug: quarry files lazy-import inside function bodies
    # (17-21 in explore.py); eliding those bodies legitimately removes the
    # imports. The linter must count MODULE-LEVEL imports only — body-level
    # losses are the elision working, not a splicing bug.
    src = (
        "import os\n"
        "\n"
        "def kept(x):\n"
        "    return x\n"
        "\n"
        "def elided(y):\n"
        "    import json\n"
        "    from pathlib import Path\n"
        "    return json.dumps(str(Path(str(y))))\n"
    )
    out = render_slice(src, {"kept"})
    assert "import json" not in out                    # body import elided
    assert lint_slice(src, out, {"kept"}) == []        # and that is FINE
    # module-level import loss must still be caught
    assert lint_slice(src, out.replace("import os\n", ""), {"kept"}) != []


def test_refactor_goal_named_files_forced_whole_in_non_root_nodes(tmp_path):
    # round-3 sampling: the LLM set edit_target=false on the files the plan/risk
    # nodes propose edits IN — a mislabel the old code trusted. Deterministic
    # backstop: refactor task + file named in the goal + non-root node = whole,
    # no LLM opinion consulted. Root (recon) may still slice: it analyzes, it
    # does not propose edits (spec appendix blessed this for engel_refactor).
    repo = _mk_repo(tmp_path)
    tree = _tree(task_type="refactor")
    tree["goal"] = "Refactor the duplicated logic in big.py into one helper."
    tree["subgoals"].insert(1, {
        "id": "plan", "description": "propose the refactor", "depends_on": ["n1"],
        "agent_type": "sonnet",
        "code_context": [{"path": "big.py", "symbols": [], "reason": "edit site"}],
        "constraints": []})
    choices = _choices()                      # n1 (root) slices big.py
    choices["plan"] = [{"path": "big.py", "mode": "slice", "symbols": ["kept"],
                        "edit_target": False, "reason": "r"}]   # mislabeled
    tree2, log = enforce_slices(tree, choices, repo, task_type="refactor")
    plan_big = next(s for s in tree2["subgoals"] if s["id"] == "plan")["code_context"][0]
    root_big = next(f for f in tree2["subgoals"][0]["code_context"]
                    if f["path"] == "big.py")
    assert plan_big["symbols"] == []          # forced whole despite mislabel
    assert any(e.get("trigger") == "refactor-goal-named" and e["node"] == "plan"
               for e in log)
    assert root_big["symbols"] != []          # root may slice
    # non-refactor tasks: no such trigger even with the same goal
    tree_sec = _tree()
    tree_sec["goal"] = tree["goal"]
    _, log2 = enforce_slices(tree_sec, _choices(), repo, task_type="security")
    assert not any(e.get("trigger") == "refactor-goal-named" for e in log2)
