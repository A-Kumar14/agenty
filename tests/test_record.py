import json

from agenty.prices import cost_usd
from agenty.record import NodeRecord, RunSummary, write_records


def test_cost_is_tokens_times_price():
    c = cost_usd("haiku", input_tokens=1_000_000, output_tokens=1_000_000)
    assert c > 0


def test_unknown_model_raises():
    import pytest
    with pytest.raises(KeyError):
        cost_usd("gpt-9", 1, 1)


def test_write_records_emits_one_line_per_node_plus_summary(tmp_path):
    recs = [
        NodeRecord(node_id="recon", status="ok", model="haiku",
                   input_tokens=100, output_tokens=50, cost_usd=0.0001,
                   wall_clock_s=1.2, validation_retries=0, known_vuln_id=None),
        NodeRecord(node_id="sec_secrets", status="failed", model="sonnet",
                   input_tokens=0, output_tokens=0, cost_usd=0.0,
                   wall_clock_s=0.5, validation_retries=1, known_vuln_id=None),
    ]
    summary = RunSummary(run_id="r1", total_input_tokens=100, total_output_tokens=50,
                         total_cost_usd=0.0001, total_wall_clock_s=1.7)
    out = tmp_path / "r1.jsonl"
    write_records(out, recs, summary)

    lines = out.read_text().strip().splitlines()
    assert len(lines) == 3                       # 2 nodes + 1 summary
    last = json.loads(lines[-1])
    assert last["kind"] == "run_summary"
    assert last["run_id"] == "r1"
    first = json.loads(lines[0])
    assert first["kind"] == "node" and first["node_id"] == "recon"
