import json
import pytest

from agenty.models import FileRef, Finding, NodeOutput, Edge, Subgoal
from agenty.bundle import assemble_bundle, render_prompt, BundleError, _select_field


def _write_repo(tmp_path):
    (tmp_path / "core").mkdir()
    (tmp_path / "core" / "config.py").write_text("API_KEY = 'sk-LEAK'\n")
    (tmp_path / "db.py").write_text("QUERY = 'SELECT 1'\n")
    return tmp_path


def test_leakage_nonselected_fields_never_reach_what_model_sees(tmp_path):
    sentinel = "ZZZ_RAW_TRANSCRIPT_SENTINEL_8f3a1c_NEVER_FORWARD"
    repo = _write_repo(tmp_path)
    node = Subgoal(id="sec_secrets", description="find secrets", depends_on=["recon"],
                   agent_type="sonnet",
                   code_context=[FileRef(path="core/config.py", reason="secrets")],
                   constraints=["do not edit code"])
    recon = NodeOutput(
        findings=[Finding(id="R1", title=sentinel, severity="low",
                          location="x:1", evidence=sentinel, proposed_fix=sentinel)],
        summary="Entry points: /waitlist. DB via sqlalchemy.",   # clean: no sentinel
    )
    edges = [Edge(from_id="recon", to_id="sec_secrets", select=["summary"])]

    bundle = assemble_bundle(node, {"recon": recon}, edges, repo_root=repo)

    assert sentinel not in bundle.model_dump_json()
    assert sentinel not in render_prompt(bundle)   # what the model actually sees


def test_only_the_literal_summary_string_flows_not_findings(tmp_path):
    repo = _write_repo(tmp_path)
    node = Subgoal(id="sec_secrets", description="find secrets", depends_on=["recon"],
                   agent_type="sonnet",
                   code_context=[FileRef(path="core/config.py", reason="secrets")],
                   constraints=[])
    recon = NodeOutput(findings=[Finding(id="R1", title="RAW-FINDING-TITLE",
                       severity="low", location="x:1", evidence="raw", proposed_fix="raw")],
                       summary="THE-SUMMARY")
    edges = [Edge(from_id="recon", to_id="sec_secrets", select=["summary"])]

    bundle = assemble_bundle(node, {"recon": recon}, edges, repo_root=repo)

    assert any("THE-SUMMARY" in f for f in bundle.upstream_findings)
    assert all("RAW-FINDING-TITLE" not in f for f in bundle.upstream_findings)
    assert "RAW-FINDING-TITLE" not in render_prompt(bundle)


def test_synthesize_gets_findings_as_lossless_json_not_summary(tmp_path):
    repo = _write_repo(tmp_path)
    node = Subgoal(id="synthesize", description="merge", depends_on=["sec_secrets"],
                   agent_type="haiku", code_context=[], constraints=[])
    dep = NodeOutput(findings=[Finding(id="S1", title="real finding", severity="high",
                     location="core/config.py:1", evidence="API_KEY", proposed_fix="env")],
                     summary="INTERNAL-REASONING-DO-NOT-FORWARD")
    edges = [Edge(from_id="sec_secrets", to_id="synthesize", select=["findings"])]

    bundle = assemble_bundle(node, {"sec_secrets": dep}, edges, repo_root=repo)

    joined = "\n".join(bundle.upstream_findings)
    parsed = json.loads(joined)
    assert parsed[0]["location"] == "core/config.py:1"
    assert parsed[0]["severity"] == "high"
    assert "INTERNAL-REASONING-DO-NOT-FORWARD" not in render_prompt(bundle)


def test_missing_selected_field_is_explicit_error(tmp_path):
    repo = _write_repo(tmp_path)
    node = Subgoal(id="sec_secrets", description="x", depends_on=["recon"],
                   agent_type="sonnet", code_context=[], constraints=[])
    recon = NodeOutput(findings=[], summary="s")
    edges = [Edge(from_id="recon", to_id="sec_secrets", select=["nonexistent_field"])]

    with pytest.raises(BundleError):
        assemble_bundle(node, {"recon": recon}, edges, repo_root=repo)


def test_only_scoped_files_are_embedded(tmp_path):
    repo = _write_repo(tmp_path)   # contains core/config.py AND db.py
    node = Subgoal(id="sec_secrets", description="x", depends_on=[],
                   agent_type="sonnet",
                   code_context=[FileRef(path="core/config.py", reason="secrets")],
                   constraints=[])

    bundle = assemble_bundle(node, {}, [], repo_root=repo)

    paths = [cf.path for cf in bundle.code_context]
    assert paths == ["core/config.py"]
    assert "API_KEY = 'sk-LEAK'" in bundle.code_context[0].content
    assert "SELECT 1" not in render_prompt(bundle)


def test_select_star_returns_whole_output_json():
    out = NodeOutput(findings=[Finding(id="F1", title="t", severity="low",
                     location="x:1", evidence="e", proposed_fix="f")], summary="s")
    whole = _select_field("recon", out, "*")
    restored = NodeOutput.model_validate_json(whole)
    assert restored == out


def test_select_summary_still_returns_plain_string():
    out = NodeOutput(findings=[], summary="THE-SUMMARY")
    assert _select_field("recon", out, "summary") == "THE-SUMMARY"


def test_select_unknown_field_raises_bundleerror():
    out = NodeOutput(findings=[], summary="s")
    with pytest.raises(BundleError):
        _select_field("recon", out, "nope")


from agenty.slicer import ELIDE_MARK, SLICE_HEADER

SLICEABLE = (
    "import os\n\ndef keep_me(x):\n    return x + 1\n\n"
    "def drop_me(y):\n    body = y * 2\n    return body\n"
)


def test_symbols_empty_is_byte_identical_to_whole_file(tmp_path):
    # THE confound-isolation invariant: symbols=[] must reproduce the M1 bundle
    # exactly, so any P2-vs-M1 delta is attributable to granularity alone
    (tmp_path / "f.py").write_text(SLICEABLE)
    node = Subgoal(id="n", description="d", depends_on=[], agent_type="sonnet",
                   code_context=[FileRef(path="f.py", reason="r")], constraints=[])
    bundle = assemble_bundle(node, {}, [], repo_root=tmp_path)
    assert bundle.code_context[0].content == SLICEABLE


def test_symbols_nonempty_renders_elided_slice(tmp_path):
    (tmp_path / "f.py").write_text(SLICEABLE)
    node = Subgoal(id="n", description="d", depends_on=[], agent_type="sonnet",
                   code_context=[FileRef(path="f.py", symbols=["keep_me"],
                                         reason="r")],
                   constraints=[])
    bundle = assemble_bundle(node, {}, [], repo_root=tmp_path)
    content = bundle.code_context[0].content
    assert content.startswith(SLICE_HEADER)
    assert "return x + 1" in content
    assert "body = y * 2" not in content
    assert ELIDE_MARK in content
    assert "def drop_me(y):" in content              # signature visible, not a hole
