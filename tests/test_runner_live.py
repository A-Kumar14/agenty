import pytest

from agenty.bundle import assemble_bundle
from agenty.goaltree import load_tree
from agenty.runner import run_node

ENGEL_REPO = "/Users/arsshkumar/projects/engel/backend"
pytestmark = pytest.mark.live


def test_recon_smoke_produces_summary():
    tree = load_tree("trees/engel_security.json")
    recon = next(sg for sg in tree.subgoals if sg.id == "recon")
    bundle = assemble_bundle(recon, {}, tree.edges, repo_root=ENGEL_REPO)

    output, usage, retries = run_node(recon, bundle)

    # recon's contract is `summary`, NOT findings — assert against the real contract.
    assert output.summary.strip() != ""
    assert len(output.summary) > 80                    # substantive, not a stub
    assert usage["input_tokens"] > 0 and usage["output_tokens"] > 0
    assert retries >= 0
