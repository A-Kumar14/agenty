import json
import pytest

from agenty.goaltree import load_tree, topological_order, TreeError


ENGEL = "trees/engel_security.json"


def test_loads_engel_tree_and_orders_it():
    tree = load_tree(ENGEL)
    order = topological_order(tree)
    assert order[0] == "recon"
    assert order[-1] == "synthesize"
    pos = {nid: i for i, nid in enumerate(order)}
    for sg in tree.subgoals:
        for dep in sg.depends_on:
            assert pos[dep] < pos[sg.id]


def test_cycle_is_rejected(tmp_path):
    bad = {"goal": "g", "subgoals": [
        {"id": "a", "description": "", "depends_on": ["b"], "agent_type": "haiku",
         "code_context": [], "constraints": []},
        {"id": "b", "description": "", "depends_on": ["a"], "agent_type": "haiku",
         "code_context": [], "constraints": []}],
        "edges": []}
    p = tmp_path / "cycle.json"
    p.write_text(json.dumps(bad))
    with pytest.raises(TreeError):
        topological_order(load_tree(str(p)))


def test_dangling_depends_on_is_rejected(tmp_path):
    bad = {"goal": "g", "subgoals": [
        {"id": "a", "description": "", "depends_on": ["ghost"], "agent_type": "haiku",
         "code_context": [], "constraints": []}],
        "edges": []}
    p = tmp_path / "dangling.json"
    p.write_text(json.dumps(bad))
    with pytest.raises(TreeError):
        load_tree(str(p))


def test_dangling_edge_endpoint_is_rejected(tmp_path):
    bad = {"goal": "g", "subgoals": [
        {"id": "a", "description": "", "depends_on": [], "agent_type": "haiku",
         "code_context": [], "constraints": []}],
        "edges": [{"from_id": "a", "to_id": "ghost", "select": ["summary"]}]}
    p = tmp_path / "edge.json"
    p.write_text(json.dumps(bad))
    with pytest.raises(TreeError):
        load_tree(str(p))
