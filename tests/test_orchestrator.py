import json

from agenty.goaltree import load_tree
from agenty.models import NodeOutput, Finding
from agenty.orchestrator import run_tree


def _ok_output(nid):
    return NodeOutput(
        findings=[Finding(id=f"{nid}-1", title=f"f-{nid}", severity="low",
                          location="x:1", evidence="e", proposed_fix="p")],
        summary=f"summary-{nid}",
    )


def test_happy_path_runs_all_nodes_in_order(tmp_path):
    tree = load_tree("trees/engel_security.json")

    def fake_runner(node, bundle):                       # returns (output, usage, retries)
        return _ok_output(node.id), {"input_tokens": 10, "output_tokens": 5}, 0

    out = tmp_path / "run.jsonl"
    statuses = run_tree(tree, runner=fake_runner, repo_root=".", out_path=out)

    assert statuses["recon"] == "ok"
    assert statuses["synthesize"] == "ok"
    lines = out.read_text().strip().splitlines()
    assert len(lines) == len(tree.subgoals) + 1          # nodes + summary
    assert json.loads(lines[-1])["kind"] == "run_summary"


def test_retries_are_recorded(tmp_path):
    tree = load_tree("trees/engel_security.json")

    def fake_runner(node, bundle):
        retries = 1 if node.id == "recon" else 0
        return _ok_output(node.id), {"input_tokens": 10, "output_tokens": 5}, retries

    out = tmp_path / "run.jsonl"
    run_tree(tree, runner=fake_runner, repo_root=".", out_path=out)

    recon_rec = next(json.loads(l) for l in out.read_text().splitlines()
                     if json.loads(l).get("node_id") == "recon")
    assert recon_rec["validation_retries"] == 1          # threaded out of run_node, not hardcoded


def test_node_that_raises_is_marked_failed_run_continues(tmp_path):
    tree = load_tree("trees/engel_security.json")

    def fake_runner(node, bundle):
        if node.id == "sec_secrets":
            raise RuntimeError("boom")
        return _ok_output(node.id), {"input_tokens": 10, "output_tokens": 5}, 0

    statuses = run_tree(tree, runner=fake_runner, repo_root=".",
                        out_path=tmp_path / "run.jsonl")

    assert statuses["sec_secrets"] == "failed"
    assert statuses["sec_injection"] == "ok"            # siblings still run
    assert statuses["synthesize"] == "ok"               # runs on survivors


def test_dependency_failure_skips_dependents(tmp_path):
    tree = load_tree("trees/engel_security.json")

    def fake_runner(node, bundle):
        if node.id == "recon":
            raise RuntimeError("recon down")
        return _ok_output(node.id), {"input_tokens": 10, "output_tokens": 5}, 0

    statuses = run_tree(tree, runner=fake_runner, repo_root=".",
                        out_path=tmp_path / "run.jsonl")

    assert statuses["recon"] == "failed"
    assert statuses["sec_secrets"] == "skipped"
    assert statuses["sec_injection"] == "skipped"
    assert statuses["sec_authinput"] == "skipped"
    assert statuses["synthesize"] == "skipped"
