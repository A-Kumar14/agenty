import json
from agenty.models import NodeOutput, Finding
from agenty.persist import write_cell, cell_path, CellNode


def test_write_cell_persists_outputs_and_split(tmp_path):
    out = NodeOutput(findings=[Finding(id="F1", title="t", severity="low",
                     location="x:1", evidence="e", proposed_fix="f")], summary="s")
    nodes = [CellNode(node_id="recon", status="ok", model="haiku",
                      output=out, input_tokens=100, output_tokens=50,
                      file_input_tokens=70, upstream_input_tokens=0,
                      cost_usd=0.0001, wall_clock_s=1.0, validation_retries=0)]
    p = write_cell(tmp_path, task="engel_security", arm="A", run=1, nodes=nodes)

    assert p == cell_path(tmp_path, "engel_security", "A", 1)
    data = json.loads(p.read_text())
    assert data["task"] == "engel_security" and data["arm"] == "A" and data["run"] == 1
    n0 = data["nodes"][0]
    assert n0["node_id"] == "recon"
    assert n0["file_input_tokens"] == 70 and n0["upstream_input_tokens"] == 0
    # the actual NodeOutput is persisted (grading needs it)
    assert n0["output"]["findings"][0]["title"] == "t"


def test_cell_path_is_stable_and_nested(tmp_path):
    assert cell_path(tmp_path, "t", "C", 3) == tmp_path / "t" / "C" / "run3.json"


def test_failed_node_persists_null_output(tmp_path):
    nodes = [CellNode(node_id="sec", status="failed", model="sonnet", output=None,
                      input_tokens=0, output_tokens=0, file_input_tokens=0,
                      upstream_input_tokens=0, cost_usd=0.0, wall_clock_s=0.5,
                      validation_retries=0)]
    p = write_cell(tmp_path, task="t", arm="A", run=2, nodes=nodes)
    data = json.loads(p.read_text())
    assert data["nodes"][0]["status"] == "failed" and data["nodes"][0]["output"] is None
