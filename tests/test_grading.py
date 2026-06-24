import json
from pathlib import Path

import pytest

from agenty.goaltree import find_sink, TreeError
from agenty.models import Edge, GoalTree, Subgoal
from agenty.grading import export_grading_sheet, rejoin_grades


def _cell(runs, task, arm, run, summary, node_id="synthesize"):
    p = Path(runs) / task / arm / f"run{run}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"task": task, "arm": arm, "run": run, "nodes": [
        {"node_id": "recon", "status": "ok", "output": {"findings": [], "summary": "recon-text"}},
        {"node_id": node_id, "status": "ok", "output": {"findings": [], "summary": summary}}]}))


def _sg(i, d):
    return Subgoal(id=i, description=i, depends_on=d, agent_type="haiku",
                   code_context=[], constraints=[])


def test_find_sink_returns_terminal_node():
    tree = GoalTree(goal="g", subgoals=[_sg("recon", []), _sg("synthesize", ["recon"])],
                    edges=[Edge(from_id="recon", to_id="synthesize", select=["summary"])])
    assert find_sink(tree) == "synthesize"


def test_find_sink_rejects_multiple_sinks():
    bad = GoalTree(goal="g", subgoals=[_sg("a", []), _sg("b", [])], edges=[])
    with pytest.raises(TreeError):
        find_sink(bad)


def test_export_is_blind_shuffled_and_grades_the_sink(tmp_path):
    runs = tmp_path / "runs"
    for arm in ("A", "C"):
        for r in (1, 2, 3):
            _cell(runs, "engel_security", arm, r, f"{arm}-run{r}-SINK")
    checklist = [f"item{i}" for i in range(8)]

    sheet = export_grading_sheet(runs, "engel_security", checklist, arms=["A", "C"],
                                 sink_node_id="synthesize", out_dir=tmp_path / "grading", seed=0)

    assert all("arm" not in e for e in sheet["entries"])          # no arm label leaks
    assert "checklist" in sheet and len(sheet["checklist"]) == 8
    assert len(sheet["entries"]) == 6                             # 2 arms x 3 runs
    assert all("SINK" in e["output"] for e in sheet["entries"])   # graded the sink, not recon
    assert all("recon-text" not in e["output"] for e in sheet["entries"])
    keyfile = json.loads((tmp_path / "grading" / "engel_security.key.json").read_text())
    assert set(map(tuple, keyfile.values())) == {
        ("A", 1), ("A", 2), ("A", 3), ("C", 1), ("C", 2), ("C", 3)}


def test_rejoin_maps_grades_back_to_arms(tmp_path):
    key = {"e0": ["A", 1], "e1": ["C", 2]}
    (tmp_path / "engel_security.key.json").write_text(json.dumps(key))
    graded = {"e0": [True, False, True], "e1": [True, True, True]}
    joined = rejoin_grades(tmp_path / "engel_security.key.json", graded)
    assert joined[("A", 1)] == [True, False, True]
    assert joined[("C", 2)] == [True, True, True]
