"""Tests for agenty.roles — the D2 LLM role-assignment pass.

The tri-state guardrail at this layer: liveness is NOT an LLM output. It is a pure
function of the extractor's caller_status, so the LLM cannot even express an opinion
that would need clamping. test_llm_schema_cannot_express_liveness is the test that
fails if someone re-adds the field and reopens the §2 failure at this consumer.
"""
import os
from pathlib import Path

import pytest
from pydantic import ValidationError

from agenty.roles import (
    FileRoleLLM,
    Liveness,
    Role,
    liveness_for,
    render_roles_prompt,
)
from agenty.staticgraph import CallerStatus, build_graph, file_skeleton

FIXTURES = Path(__file__).parent / "fixtures"
ENGEL = Path("/Users/arsshkumar/projects/engel/backend")


# --- liveness: pure function of caller_status, no LLM involvement -------------

def test_liveness_mapping_is_total_and_deterministic():
    assert liveness_for(CallerStatus.HAS_CALLERS) is Liveness.LIVE
    assert liveness_for(CallerStatus.UNKNOWN_DYNAMIC) is Liveness.UNKNOWN
    assert liveness_for(CallerStatus.CONFIRMED_ZERO) is Liveness.DORMANT_OR_DEAD


def test_llm_schema_cannot_express_liveness():
    """GUARDRAIL: the LLM output schema must have no liveness field. If this fails,
    someone made liveness an LLM opinion again — the exact reopening of the §2
    failure (model asserting live/dead beyond what its context supports) that the
    clamp-in-code decision exists to prevent. Derive it; never ask for it."""
    assert "liveness" not in FileRoleLLM.model_fields


# --- vocabulary escape valve ---------------------------------------------------

def test_other_role_requires_substantive_rationale():
    with pytest.raises(ValidationError):
        FileRoleLLM(path="x.py", roles=[Role.OTHER], rationale="")
    with pytest.raises(ValidationError):
        FileRoleLLM(path="x.py", roles=[Role.OTHER], rationale="misc")  # too thin
    ok = FileRoleLLM(
        path="x.py", roles=[Role.OTHER],
        rationale="celery beat schedule definition; no vocabulary label covers task scheduling",
    )
    assert ok.roles == [Role.OTHER]


def test_named_role_needs_no_long_rationale():
    ok = FileRoleLLM(path="x.py", roles=[Role.DATA_MODEL], rationale="ORM models")
    assert ok.rationale == "ORM models"


# --- prompt rendering ------------------------------------------------------------

@pytest.fixture(scope="module")
def mini_prompt():
    root = FIXTURES / "minirepo"
    graph = build_graph(root)
    skeletons = {rel: file_skeleton(root / rel) for rel in graph}
    return render_roles_prompt(graph, skeletons)


def test_prompt_carries_graph_facts(mini_prompt):
    assert "pkg/core.py" in mini_prompt
    assert "imported_by" in mini_prompt
    assert "has_callers" in mini_prompt


def test_prompt_flags_unknown_dynamic_files_explicitly(mini_prompt):
    # api.py is unknown_dynamic: the prompt must carry its markers and the
    # may-be-live warning so roles/rationale don't assume it is dead
    assert "unknown_dynamic" in mini_prompt
    assert "decorator:@router.get" in mini_prompt
    assert "may be invoked dynamically" in mini_prompt


def test_prompt_carries_confirmed_zero_fact(mini_prompt):
    assert "confirmed_zero" in mini_prompt


def test_prompt_includes_skeleton_not_bodies(mini_prompt):
    assert "def helper(x)" in mini_prompt      # signature present
    assert "return x + 1" not in mini_prompt   # body absent


# --- live smoke (billed; skipped without a key) ---------------------------------

@pytest.mark.skipif(
    not os.environ.get("ANTHROPIC_API_KEY") or not ENGEL.exists(),
    reason="needs ANTHROPIC_API_KEY + engel repo",
)
def test_live_assign_roles_engel():
    from agenty.roles import assign_roles
    roles = assign_roles(ENGEL)
    by_path = {r.path: r for r in roles}
    assert by_path["app/services/twilio_verify.py"].liveness is Liveness.DORMANT_OR_DEAD
    assert Role.HTTP_ENDPOINTS in by_path["app/api/routes.py"].roles
    assert Role.CONFIG_SECRETS in by_path["app/core/config.py"].roles
    # every repo file got labeled; no hallucinated paths
    assert set(by_path) == set(build_graph(ENGEL))


# --- deterministic pre-labeling (from the first live coverage run) --------------

def test_empty_init_prelabeled_without_llm():
    """Empty __init__.py files burned LLM calls and surfaced as OTHER noise in the
    coverage run. They are deterministically labelable: package_init, no LLM."""
    from agenty.roles import _deterministic_labels
    root = FIXTURES / "minirepo"
    graph = build_graph(root)
    skeletons = {rel: file_skeleton(root / rel) for rel in graph}
    pre = _deterministic_labels(graph, skeletons)
    assert "pkg/__init__.py" in pre
    assert pre["pkg/__init__.py"].roles == [Role.PACKAGE_INIT]
    # non-init and non-empty files are NOT pre-labeled — they go to the LLM
    assert "pkg/core.py" not in pre
