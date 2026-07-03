import json
from pathlib import Path

from agenty.models import NodeOutput, Finding
from agenty.experiment import run_cell, cell_done


def _ok(nid):
    return NodeOutput(findings=[Finding(id=f"{nid}1", title="t", severity="low",
                      location="x:1", evidence="e", proposed_fix="f")], summary=f"s{nid}")


def _task(tmp_path):
    d = tmp_path / "engel_security"; d.mkdir()
    (tmp_path / "repo").mkdir()
    (tmp_path / "repo" / "a.py").write_text("X=1\n")
    (d / "meta.json").write_text(json.dumps({"task_type": "security",
        "repo_root": str(tmp_path / "repo")}))
    tree = {"goal": "g", "subgoals": [
        {"id": "recon", "description": "map", "depends_on": [], "agent_type": "haiku",
         "code_context": [], "constraints": []}], "edges": []}
    (d / "tree.json").write_text(json.dumps(tree))
    (d / "checklist.json").write_text(json.dumps({"items": [f"i{i}" for i in range(8)]}))
    (d / "ground_truth.json").write_text(json.dumps({"items": ["v"], "complete": True}))
    (d / "arm_a_files.json").write_text(json.dumps({"files": ["a.py"]}))
    return d


def test_run_cell_persists_and_is_detected_done(tmp_path):
    d = _task(tmp_path)
    runs = tmp_path / "runs"

    def fake_runner(node, bundle, schema):
        return _ok(node.id), {"input_tokens": 10, "output_tokens": 5}, 0

    assert not cell_done(runs, "engel_security", "A", 1)
    run_cell(str(d), arm="A", run=1, runs_root=runs, runner=fake_runner,
             counter=lambda text, model=None: len(text.split()))
    assert cell_done(runs, "engel_security", "A", 1)
    data = json.loads((runs / "engel_security" / "A" / "run1.json").read_text())
    assert data["nodes"][0]["output"]["summary"] == "srecon"
    assert data["nodes"][0]["file_input_tokens"] == len("X=1\n".split())


def test_tree_name_mapping():
    from agenty.experiment import _tree_name
    assert _tree_name("A") == "tree.json"
    assert _tree_name("B") == "tree.json"
    assert _tree_name("P") == "tree_p.json"
    assert _tree_name("P2") == "tree_p2.json"
