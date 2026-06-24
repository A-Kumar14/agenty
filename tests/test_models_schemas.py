import pytest
from agenty.models import ProposalOutput, Proposal, NodeOutput, OUTPUT_SCHEMAS


def test_proposal_output_round_trips():
    p = ProposalOutput(
        proposals=[Proposal(id="P1", title="Add rate limit", target="app/api/waitlist.py",
                            rationale="public endpoint unprotected", sketch="add slowapi limiter")],
        summary="one change proposed",
    )
    assert ProposalOutput.model_validate_json(p.model_dump_json()) == p


def test_output_schemas_maps_task_types():
    assert OUTPUT_SCHEMAS["security"] is NodeOutput
    assert OUTPUT_SCHEMAS["add-feature"] is ProposalOutput
    assert OUTPUT_SCHEMAS["refactor"] is ProposalOutput


def test_unknown_task_type_is_keyerror():
    with pytest.raises(KeyError):
        OUTPUT_SCHEMAS["mystery"]
