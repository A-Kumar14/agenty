"""Tests for agenty.planner — milestone-1 planner (scoping only, fixed topology).

The D1-handler tests are the guardrail set at this layer: they fail if option (b)
degrades to warn-and-best-topic-match (the silent no-op the carry-over addendum
prohibits) or if the size split stops firing.
"""
import json
from pathlib import Path

import pytest

from agenty.planner import (
    XCTX_THRESHOLD_TOKENS,
    enforce,
    usage_context,
)
from agenty.staticgraph import build_graph

FIXTURES = Path(__file__).parent / "fixtures"
MINIREPO = FIXTURES / "minirepo"


def _template_tree() -> dict:
    """Synthetic fixed-topology tree matching the Phase 0 shapes."""
    return {
        "goal": "test goal",
        "subgoals": [
            {"id": "recon", "description": "map", "depends_on": [],
             "agent_type": "haiku", "code_context": [], "constraints": []},
            {"id": "analyze", "description": "analyze", "depends_on": ["recon"],
             "agent_type": "sonnet", "code_context": [], "constraints": []},
            {"id": "synthesize", "description": "merge", "depends_on": ["analyze"],
             "agent_type": "haiku", "code_context": [], "constraints": []},
        ],
        "edges": [
            {"from_id": "recon", "to_id": "analyze", "select": ["summary"]},
            {"from_id": "analyze", "to_id": "synthesize", "select": ["findings"]},
        ],
    }


@pytest.fixture(scope="module")
def graph():
    return build_graph(MINIREPO)


# --- usage-context detection ----------------------------------------------------

def test_usage_context_finds_static_importers(graph):
    assert "pkg/api.py" in usage_context("pkg/core.py", graph, MINIREPO)


def test_usage_context_finds_text_mentions(graph):
    # core.py holds the string "pkg.plugin" — that's plugin.py's usage context
    # (the twilio case: usage visible only in text, not in import edges)
    assert "pkg/core.py" in usage_context("pkg/plugin.py", graph, MINIREPO)


# --- R3: sink never gets files ---------------------------------------------------

def test_sink_files_are_stripped(graph):
    scopes = {"analyze": [{"path": "pkg/core.py", "reason": "r"}],
              "synthesize": [{"path": "pkg/core.py", "reason": "sneaked in"}]}
    tree, log = enforce(_template_tree(), scopes, graph, MINIREPO)
    sink = next(s for s in tree["subgoals"] if s["id"] == "synthesize")
    assert sink["code_context"] == []
    assert any(e["action"] == "strip-sink-files" for e in log)


# --- D1 handler: both branches, and never the silent no-op ------------------------

def test_d1_widen_small_usage_file(graph):
    """plugin.py (liveness unknown) scoped WITHOUT its usage context; usage file
    core.py is small -> widen branch: core.py pulled into the node."""
    scopes = {"analyze": [{"path": "pkg/plugin.py", "reason": "suspicious"}]}
    tree, log = enforce(_template_tree(), scopes, graph, MINIREPO)
    analyze = next(s for s in tree["subgoals"] if s["id"] == "analyze")
    paths = [f["path"] for f in analyze["code_context"]]
    assert "pkg/plugin.py" in paths
    assert "pkg/core.py" in paths                      # widened in
    entry = next(e for e in log if e["action"] == "d1-widen")
    assert entry["file"] == "pkg/plugin.py"            # observability: which + why


def test_d1_cross_context_node_for_big_usage_file(graph):
    """GUARDRAIL: plugin2.py's only usage context is bigcaller.py (>3K tokens) ->
    cross-context branch: dedicated node holding file+usage, file REMOVED from the
    original node, edges wired to recon and synthesize. If this test fails because
    plugin2 stayed in 'analyze' with only a log line, that is exactly the
    warn-and-best-topic-match no-op the carry-over addendum prohibits."""
    scopes = {"analyze": [{"path": "pkg/plugin2.py", "reason": "suspicious"}]}
    tree, log = enforce(_template_tree(), scopes, graph, MINIREPO)

    analyze = next(s for s in tree["subgoals"] if s["id"] == "analyze")
    assert "pkg/plugin2.py" not in [f["path"] for f in analyze["code_context"]]

    xctx = next(s for s in tree["subgoals"] if s["id"].startswith("xctx_"))
    xpaths = [f["path"] for f in xctx["code_context"]]
    assert "pkg/plugin2.py" in xpaths
    assert "pkg/bigcaller.py" in xpaths                # definition + usage together
    assert xctx["id"] != "synthesize"                  # NOT the sink (D1 guardrail)

    edge_pairs = [(e["from_id"], e["to_id"]) for e in tree["edges"]]
    assert ("recon", xctx["id"]) in edge_pairs         # gets upstream like siblings
    assert (xctx["id"], "synthesize") in edge_pairs    # findings reach the sink
    xedge = next(e for e in tree["edges"] if e["from_id"] == xctx["id"])
    assert xedge["select"] == ["findings"]             # same select as sibling edges

    assert any(e["action"] == "d1-cross-context" for e in log)


def test_d1_orphan_is_logged_not_silently_kept(graph):
    """orphan.py: confirmed_zero, no usage context anywhere (dead.py does NOT
    qualify — api.py's commented import mentions it, which is usage context by
    the twilio mechanism). Nothing to bundle — but the decision must be visible
    in the log, not silent."""
    scopes = {"analyze": [{"path": "pkg/orphan.py", "reason": "suspicious"}]}
    _, log = enforce(_template_tree(), scopes, graph, MINIREPO)
    assert any(e["action"] == "d1-orphan-no-usage-context" for e in log)


def test_live_files_do_not_trigger_d1(graph):
    """core.py is LIVE (has callers) — D1 is for non-live judgment targets only."""
    scopes = {"analyze": [{"path": "pkg/core.py", "reason": "topical"}]}
    tree, log = enforce(_template_tree(), scopes, graph, MINIREPO)
    assert not any(e["action"].startswith("d1-") for e in log)


# --- J2 width guard ---------------------------------------------------------------

def test_width_guard_warns_when_scope_approaches_dump(graph):
    scopes = {"analyze": [{"path": p, "reason": "r"} for p in
                          ("pkg/core.py", "pkg/api.py", "pkg/rel.py", "pkg/bigcaller.py")]}
    arm_a = ["pkg/core.py", "pkg/api.py", "pkg/rel.py", "pkg/bigcaller.py"]
    _, log = enforce(_template_tree(), scopes, graph, MINIREPO, arm_a_paths=arm_a)
    assert any(e["action"] == "width-warning" for e in log)


# --- hallucinated paths ------------------------------------------------------------

def test_hallucinated_paths_dropped_and_logged(graph):
    scopes = {"analyze": [{"path": "pkg/does_not_exist.py", "reason": "made up"},
                          {"path": "pkg/core.py", "reason": "real"}]}
    tree, log = enforce(_template_tree(), scopes, graph, MINIREPO)
    analyze = next(s for s in tree["subgoals"] if s["id"] == "analyze")
    assert [f["path"] for f in analyze["code_context"]] == ["pkg/core.py"]
    assert any(e["action"] == "drop-hallucinated-path" for e in log)


# --- threshold is a named, visible constant ----------------------------------------

def test_threshold_constant_exists():
    # D1: "~3K is a guess — name it, validate at milestone 1, expect to tune"
    assert XCTX_THRESHOLD_TOKENS == 3000


# --- output round-trips through the real tree loader --------------------------------

def test_enforced_tree_loads_via_goaltree(tmp_path, graph):
    from agenty.goaltree import load_tree
    scopes = {"analyze": [{"path": "pkg/plugin2.py", "reason": "suspicious"}]}
    tree, _ = enforce(_template_tree(), scopes, graph, MINIREPO)
    p = tmp_path / "tree_p.json"
    p.write_text(json.dumps(tree))
    gt = load_tree(str(p))                             # validates DAG + dangling refs
    assert any(s.id.startswith("xctx_") for s in gt.subgoals)


# --- liveness facts travel WITH the file to the executor ----------------------------

def test_nonlive_files_carry_liveness_annotation_in_reason(graph):
    """The §2 mechanism, closed end-to-end: the planner knows plugin.py is
    unknown_dynamic, but the executing agent only reads code_context reasons.
    The fact must travel into the reason, or the executor judges blind."""
    scopes = {"analyze": [{"path": "pkg/plugin.py", "reason": "suspicious"}]}
    tree, _ = enforce(_template_tree(), scopes, graph, MINIREPO)
    analyze = next(s for s in tree["subgoals"] if s["id"] == "analyze")
    plugin = next(f for f in analyze["code_context"] if f["path"] == "pkg/plugin.py")
    assert "liveness:" in plugin["reason"]
    assert "dynamically" in plugin["reason"]


def test_orphan_kept_with_annotation(graph):
    """Orphans are KEPT (dropping would remove legit reference material — e.g.
    test files in an impact node) but annotated with the zero-callers fact,
    and logged."""
    scopes = {"analyze": [{"path": "pkg/orphan.py", "reason": "suspicious"}]}
    tree, log = enforce(_template_tree(), scopes, graph, MINIREPO)
    analyze = next(s for s in tree["subgoals"] if s["id"] == "analyze")
    orphan = next(f for f in analyze["code_context"] if f["path"] == "pkg/orphan.py")
    assert "liveness:" in orphan["reason"]
    assert any(e["action"] == "d1-orphan-no-usage-context" for e in log)


def test_live_files_reasons_untouched(graph):
    scopes = {"analyze": [{"path": "pkg/core.py", "reason": "topical"}]}
    tree, _ = enforce(_template_tree(), scopes, graph, MINIREPO)
    analyze = next(s for s in tree["subgoals"] if s["id"] == "analyze")
    core = next(f for f in analyze["code_context"] if f["path"] == "pkg/core.py")
    assert core["reason"] == "topical"


# --- behavior-preservation fix: deterministic, task_type-gated injection --------------

def test_refactor_constraint_injected_into_every_node():
    from agenty.planner import inject_refactor_constraints, _REFACTOR_BEHAVIOR_CONSTRAINT
    tmpl = _template_tree()
    injected = inject_refactor_constraints(tmpl, "refactor")
    assert injected == [_REFACTOR_BEHAVIOR_CONSTRAINT]
    for s in tmpl["subgoals"]:
        assert _REFACTOR_BEHAVIOR_CONSTRAINT in s["constraints"]  # reaches the executor


def test_non_refactor_tasks_untouched():
    from agenty.planner import inject_refactor_constraints
    for tt in ("security", "add-feature"):
        tmpl = _template_tree()
        assert inject_refactor_constraints(tmpl, tt) == []
        for s in tmpl["subgoals"]:
            assert all("BEHAVIOR-PRESERVING" not in c for c in s.get("constraints", []))


def test_injection_is_pure_function_of_task_type_not_content():
    # same task_type -> same result, regardless of tree content (no model judgment)
    from agenty.planner import inject_refactor_constraints
    a, b = _template_tree(), _template_tree()
    b["goal"] = "totally different refactor goal about caching"
    assert inject_refactor_constraints(a, "refactor") == inject_refactor_constraints(b, "refactor")
