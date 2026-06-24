import json
import os

import pytest

from agenty.goaltree import load_tree
from agenty.models import Edge, Finding, GoalTree, NodeOutput, Subgoal
from agenty.orchestrator import run_tree

# Real Engel repo — used only by the guarded integration test below.
ENGEL_REPO = "/Users/arsshkumar/projects/engel/backend"


def _ok_output(nid):
    return NodeOutput(
        findings=[Finding(id=f"{nid}-1", title=f"f-{nid}", severity="low",
                          location="x:1", evidence="e", proposed_fix="p")],
        summary=f"summary-{nid}",
    )


def _tree():
    """Synthetic tree with the same recon -> {3 analysis} -> synthesize shape as
    the Engel tree, but empty code_context so orchestrator logic is tested in
    isolation from any real files on disk."""
    def sg(nid, deps):
        return Subgoal(id=nid, description=nid, depends_on=deps,
                       agent_type="haiku", code_context=[], constraints=[])

    subgoals = [
        sg("recon", []),
        sg("sec_secrets", ["recon"]),
        sg("sec_injection", ["recon"]),
        sg("sec_authinput", ["recon"]),
        sg("synthesize", ["sec_secrets", "sec_injection", "sec_authinput"]),
    ]
    edges = [
        Edge(from_id="recon", to_id="sec_secrets", select=["summary"]),
        Edge(from_id="recon", to_id="sec_injection", select=["summary"]),
        Edge(from_id="recon", to_id="sec_authinput", select=["summary"]),
        Edge(from_id="sec_secrets", to_id="synthesize", select=["findings"]),
        Edge(from_id="sec_injection", to_id="synthesize", select=["findings"]),
        Edge(from_id="sec_authinput", to_id="synthesize", select=["findings"]),
    ]
    return GoalTree(goal="test", subgoals=subgoals, edges=edges)


def test_happy_path_runs_all_nodes_in_order(tmp_path):
    tree = _tree()

    def fake_runner(node, bundle, schema=None):                       # returns (output, usage, retries)
        return _ok_output(node.id), {"input_tokens": 10, "output_tokens": 5}, 0

    out = tmp_path / "run.jsonl"
    statuses = run_tree(tree, runner=fake_runner, repo_root=".", out_path=out)

    assert statuses["recon"] == "ok"
    assert statuses["synthesize"] == "ok"
    lines = out.read_text().strip().splitlines()
    assert len(lines) == len(tree.subgoals) + 1          # nodes + summary
    assert json.loads(lines[-1])["kind"] == "run_summary"


def test_retries_are_recorded(tmp_path):
    tree = _tree()

    def fake_runner(node, bundle, schema=None):
        retries = 1 if node.id == "recon" else 0
        return _ok_output(node.id), {"input_tokens": 10, "output_tokens": 5}, retries

    out = tmp_path / "run.jsonl"
    run_tree(tree, runner=fake_runner, repo_root=".", out_path=out)

    recon_rec = next(json.loads(l) for l in out.read_text().splitlines()
                     if json.loads(l).get("node_id") == "recon")
    assert recon_rec["validation_retries"] == 1          # threaded out of run_node, not hardcoded


def test_node_that_raises_is_marked_failed_run_continues(tmp_path):
    tree = _tree()

    def fake_runner(node, bundle, schema=None):
        if node.id == "sec_secrets":
            raise RuntimeError("boom")
        return _ok_output(node.id), {"input_tokens": 10, "output_tokens": 5}, 0

    statuses = run_tree(tree, runner=fake_runner, repo_root=".",
                        out_path=tmp_path / "run.jsonl")

    assert statuses["sec_secrets"] == "failed"
    assert statuses["sec_injection"] == "ok"            # siblings still run
    assert statuses["synthesize"] == "ok"               # runs on survivors


def test_dependency_failure_skips_dependents(tmp_path):
    tree = _tree()

    def fake_runner(node, bundle, schema=None):
        if node.id == "recon":
            raise RuntimeError("recon down")
        return _ok_output(node.id), {"input_tokens": 10, "output_tokens": 5}, 0

    statuses = run_tree(tree, runner=fake_runner, repo_root=".",
                        out_path=tmp_path / "run.jsonl")

    assert statuses["recon"] == "failed"
    # all three analysis nodes depend only on recon -> every dep failed -> skipped
    assert statuses["sec_secrets"] == "skipped"
    assert statuses["sec_injection"] == "skipped"
    assert statuses["sec_authinput"] == "skipped"
    # synthesize's deps are all skipped -> it too is skipped
    assert statuses["synthesize"] == "skipped"


@pytest.mark.skipif(not os.path.isdir(ENGEL_REPO), reason="engel repo not present")
def test_engel_tree_file_paths_all_resolve(tmp_path):
    """Integration: loads the REAL engel tree against the REAL repo with a fake
    runner. Every node ends 'ok' only if all its scoped files actually exist —
    catches a mis-authored path in engel_security.json before the live run."""
    tree = load_tree("trees/engel_security.json")

    def fake_runner(node, bundle, schema=None):
        return _ok_output(node.id), {"input_tokens": 1, "output_tokens": 1}, 0

    statuses = run_tree(tree, runner=fake_runner, repo_root=ENGEL_REPO,
                        out_path=tmp_path / "run.jsonl")

    assert all(s == "ok" for s in statuses.values()), statuses
