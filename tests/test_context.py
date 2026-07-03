import json
import pytest

from agenty.models import FileRef, Finding, NodeOutput, Edge, Subgoal, GoalTree
from agenty.bundle import render_prompt
from agenty.context import build_context, ContextError


def _repo(tmp_path):
    (tmp_path / "a.py").write_text("A_CONTENT=1\n")
    (tmp_path / "b.py").write_text("B_CONTENT=2\n")
    return tmp_path


class _Inputs:
    """Minimal stand-in for TaskInputs used by build_context."""
    def __init__(self, tree, repo_root, arm_a_files=None, arm_c=None):
        self.tree = tree; self.repo_root = str(repo_root)
        self.arm_a_files = arm_a_files; self.arm_c = arm_c


def _tree():
    sg = lambda i, d: Subgoal(id=i, description=i, depends_on=d, agent_type="haiku",
                              code_context=[FileRef(path="a.py", reason="r")], constraints=["c"])
    return GoalTree(goal="g", subgoals=[sg("recon", []), sg("sec", ["recon"])],
                    edges=[Edge(from_id="recon", to_id="sec", select=["summary"])])


def test_dump_gives_whole_a_set_and_full_upstream(tmp_path):
    repo = _repo(tmp_path)
    tree = _tree()
    sec = tree.subgoals[1]
    recon_out = NodeOutput(findings=[Finding(id="R1", title="RAWFIND", severity="low",
                           location="x:1", evidence="e", proposed_fix="f")], summary="SUM")
    inp = _Inputs(tree, repo, arm_a_files=["a.py", "b.py"])

    bundle = build_context(sec, {"recon": recon_out}, inp, arm="A")

    paths = sorted(cf.path for cf in bundle.code_context)
    assert paths == ["a.py", "b.py"]                       # whole independent set, not scoped
    prompt = render_prompt(bundle)
    assert "RAWFIND" in prompt                              # FULL upstream NodeOutput forwarded
    assert "SUM" in prompt


def test_curated_uses_existing_edge_logic(tmp_path):
    repo = _repo(tmp_path)
    tree = _tree()
    sec = tree.subgoals[1]
    recon_out = NodeOutput(findings=[Finding(id="R1", title="RAWFIND", severity="low",
                           location="x:1", evidence="e", proposed_fix="f")], summary="SUM")
    inp = _Inputs(tree, repo)

    bundle = build_context(sec, {"recon": recon_out}, inp, arm="B")

    prompt = render_prompt(bundle)
    assert "SUM" in prompt and "RAWFIND" not in prompt     # only edge-selected summary flows
    assert [cf.path for cf in bundle.code_context] == ["a.py"]   # node's scoped file only


def test_ideal_reads_authored_per_node_context(tmp_path):
    repo = _repo(tmp_path)
    tree = _tree()
    sec = tree.subgoals[1]
    recon_out = NodeOutput(findings=[], summary="IDEAL-SUM")
    inp = _Inputs(tree, repo, arm_c={
        "recon": {"files": [], "upstream": []},
        "sec": {"files": ["b.py"], "upstream": [{"from_id": "recon", "fields": ["summary"]}]},
    })

    bundle = build_context(sec, {"recon": recon_out}, inp, arm="C")

    assert [cf.path for cf in bundle.code_context] == ["b.py"]
    assert any("IDEAL-SUM" in u for u in bundle.upstream_findings)


def test_dump_without_authored_a_set_hard_fails(tmp_path):
    inp = _Inputs(_tree(), _repo(tmp_path), arm_a_files=None)
    with pytest.raises(ContextError):
        build_context(_tree().subgoals[1], {}, inp, arm="A")


def test_build_context_arm_p2_dispatches_to_bundle(tmp_path):
    # final-review BLOCKER: P2 must reach assemble_bundle like B/P (only the tree
    # differs) — the dispatch gap made every P2 node fail as 'unknown arm'
    from agenty.context import build_context
    from agenty.models import FileRef, Subgoal

    (tmp_path / "f.py").write_text(
        "def keep_me(x):\n    return x + 1\n\n"
        "def drop_me(y):\n    body = y * 2\n    return body\n")
    node = Subgoal(id="n", description="d", depends_on=[], agent_type="sonnet",
                   code_context=[FileRef(path="f.py", symbols=["keep_me"],
                                         reason="r")],
                   constraints=[])

    class _Inp:
        repo_root = str(tmp_path)

        class tree:
            edges = []

    bundle = build_context(node, {}, _Inp, arm="P2")
    assert "return x + 1" in bundle.code_context[0].content
    assert "body = y * 2" not in bundle.code_context[0].content   # sliced en route
