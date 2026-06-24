import json
import pytest
from agenty.taskinputs import load_task, TaskInputError


def _write_task(tmp_path, *, with_a=True, with_c=True, checklist_n=8):
    d = tmp_path / "engel_security"
    d.mkdir()
    (d / "meta.json").write_text(json.dumps(
        {"task_type": "security", "repo_root": str(tmp_path / "repo")}))
    (tmp_path / "repo").mkdir()
    tree = {"goal": "g", "subgoals": [
        {"id": "recon", "description": "map", "depends_on": [], "agent_type": "haiku",
         "code_context": [], "constraints": []},
        {"id": "sec", "description": "find", "depends_on": ["recon"], "agent_type": "sonnet",
         "code_context": [], "constraints": []}],
        "edges": [{"from_id": "recon", "to_id": "sec", "select": ["summary"]}]}
    (d / "tree.json").write_text(json.dumps(tree))
    (d / "checklist.json").write_text(json.dumps({"items": [f"item{i}" for i in range(checklist_n)]}))
    (d / "ground_truth.json").write_text(json.dumps({"items": ["v1"], "complete": True}))
    if with_a:
        (d / "arm_a_files.json").write_text(json.dumps({"files": ["f.py"]}))
    if with_c:
        (d / "arm_c.json").write_text(json.dumps({"recon": {"files": [], "upstream": []},
                                                  "sec": {"files": [], "upstream": []}}))
    return d


def test_loads_valid_task(tmp_path):
    d = _write_task(tmp_path)
    t = load_task(str(d), arms=["A", "C"])
    assert t.task_type == "security"
    assert t.tree.subgoals[0].id == "recon"
    assert len(t.checklist) == 8
    assert t.ground_truth_complete is True


def test_checklist_outside_8_to_12_rejected(tmp_path):
    d = _write_task(tmp_path, checklist_n=5)
    with pytest.raises(TaskInputError):
        load_task(str(d), arms=["A", "C"])


def test_missing_arm_a_files_hard_fails_when_A_requested(tmp_path):
    d = _write_task(tmp_path, with_a=False)
    with pytest.raises(TaskInputError, match="arm_a_files"):
        load_task(str(d), arms=["A", "C"])


def test_missing_arm_c_not_required_when_only_B(tmp_path):
    d = _write_task(tmp_path, with_a=False, with_c=False)
    t = load_task(str(d), arms=["B"])   # B uses the tree only
    assert t.task_type == "security"
