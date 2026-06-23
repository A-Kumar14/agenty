import pytest
from pydantic import ValidationError

from agenty.models import (
    FileRef, CodeFile, ContextBundle, Finding, NodeOutput, Edge, Subgoal, GoalTree,
)


def test_context_bundle_carries_resolved_content():
    # The bundle is self-contained: code_context holds file CONTENT, not bare refs,
    # so render has a single source and the leakage tests cover what the model sees.
    b = ContextBundle(
        task="t",
        code_context=[CodeFile(path="a.py", reason="r", content="X=1")],
        upstream_findings=["summary text"],
        constraints=["c"],
    )
    assert b.code_context[0].content == "X=1"


def test_node_output_round_trips():
    out = NodeOutput(
        findings=[
            Finding(
                id="F1", title="Hardcoded key", severity="high",
                location="core/config.py:12", evidence="API_KEY = 'sk-...'",
                proposed_fix="Load from env.",
            )
        ],
        summary="One secret found in config.",
    )
    restored = NodeOutput.model_validate_json(out.model_dump_json())
    assert restored == out


def test_malformed_node_output_fails_validation():
    with pytest.raises(ValidationError):
        NodeOutput.model_validate(
            {"findings": [{"id": "F1", "title": "x", "severity": "spicy",
                           "location": "a:1", "evidence": "e", "proposed_fix": "f"}],
             "summary": "s"}
        )


def test_subgoal_defaults_output_none():
    sg = Subgoal(id="recon", description="map surface", depends_on=[],
                 agent_type="haiku", code_context=[], constraints=[])
    assert sg.output is None
