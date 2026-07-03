"""slice_task orchestration tests — LLM injected as a fake; no network.

Pre-registered protocol under test: N samples, freeze the MEDIAN-total-sliced-tokens
sample, log per-sample per-file kept sets (the named-symbol fragility evidence),
never read keys/grades.
"""
import json
from pathlib import Path

import pytest

from agenty.slicepass import slice_task, SlicePlan, NodeSliceChoices, SliceChoice

BIG = ("import os\n\ndef a(x):\n    return b(x)\n\ndef b(x):\n    return x\n\n"
       "def c(x):\n    return x * 3\n\ndef bulk():\n" + "    y = 1\n" * 3000)


def _task_dir(tmp_path):
    repo = tmp_path / "repo"; repo.mkdir()
    (repo / "big.py").write_text(BIG)
    d = tmp_path / "task"; d.mkdir()
    (d / "meta.json").write_text(json.dumps(
        {"task_type": "security", "repo_root": str(repo)}))
    (d / "tree_p.json").write_text(json.dumps({
        "goal": "g",
        "subgoals": [
            {"id": "n1", "description": "d", "depends_on": [], "agent_type": "sonnet",
             "code_context": [{"path": "big.py", "symbols": [], "reason": "r"}],
             "constraints": []},
            {"id": "sink", "description": "m", "depends_on": ["n1"],
             "agent_type": "sonnet", "code_context": [], "constraints": []}],
        "edges": [{"from_id": "n1", "to_id": "sink", "select": ["findings"]}],
    }))
    return d


def _fake_llm_seq(symbol_lists):
    """Returns a fake llm(prompt) cycling through per-sample symbol choices."""
    it = iter(symbol_lists)

    def fake(prompt: str) -> SlicePlan:
        syms = next(it)
        return SlicePlan(nodes=[NodeSliceChoices(node_id="n1", files=[
            SliceChoice(path="big.py", mode="slice", symbols=syms,
                        edit_target=False, reason="r")])])
    return fake


def test_slice_task_freezes_median_by_ordering_property(tmp_path):
    # assert the ORDERING PROPERTY, not a literal index: the frozen sample's
    # total must be the median of the three totals, whatever closure or a
    # trigger flip did to the absolute numbers (a literal-index assertion would
    # encode assumptions about closure output the test doesn't control)
    d = _task_dir(tmp_path)
    fake = _fake_llm_seq([["a"], ["a", "c"], ["a", "b", "c"]])
    out = slice_task(str(d), samples=3, llm=fake)
    log = json.loads((d / "slicer_log.json").read_text())
    totals = [s["total_sliced_tokens"] for s in log["samples"]]
    assert out["total_sliced_tokens"] == sorted(totals)[1]
    assert log["frozen_sample"] == log["samples"][log["frozen_index"]]["sample"]
    for s in log["samples"]:
        assert "total_sliced_tokens" in s
        assert "kept_by_file" in s          # named-symbol fragility evidence
    tree2 = json.loads((d / "tree_p2.json").read_text())
    assert tree2["subgoals"][0]["code_context"][0]["path"] == "big.py"


def test_slice_task_tie_break_is_lowest_sample_index(tmp_path):
    # identical samples -> identical totals; the tie must resolve to the lowest
    # index deterministically, never to sort-order luck
    d = _task_dir(tmp_path)
    fake = _fake_llm_seq([["a"], ["a"], ["a"]])
    out = slice_task(str(d), samples=3, llm=fake)
    assert out["frozen_index"] == 1   # median position of (total, idx)-sorted
    log = json.loads((d / "slicer_log.json").read_text())
    assert "tie-break" in log["protocol"]


def test_slice_task_rejects_even_sample_counts(tmp_path):
    d = _task_dir(tmp_path)
    with pytest.raises(AssertionError, match="odd"):
        slice_task(str(d), samples=4, llm=_fake_llm_seq([["a"]] * 4))


def test_slice_task_never_reads_keys_or_grades(tmp_path):
    d = _task_dir(tmp_path)
    (d / "ground_truth.json").write_text('{"SPOILER": 1}')
    (d / "checklist.json").write_text('{"SPOILER": 1}')
    seen = []

    def fake(prompt: str) -> SlicePlan:
        seen.append(prompt)
        return SlicePlan(nodes=[])
    slice_task(str(d), samples=1, llm=fake)
    assert all("SPOILER" not in p for p in seen)
