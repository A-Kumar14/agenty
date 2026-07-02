"""Frozen behavior-preservation gate tests (step 2, before any fix).

Self-contained synthetic fixtures capture the run1/run2/run3 essence so the frozen
check survives even if the (gitignored) run artifacts are cleaned. Live-run
assertions run opportunistically when the milestone-1 P artifacts are still present.

The gate MUST: pass run1 (guard quarantined), fail run2 & run3 (guard folded into the
refactor). If a future change makes run2/run3 pass or run1 fail, the check has been
broken — that is the regression this test blocks.
"""
import glob
import json
from pathlib import Path

import pytest

from agenty.behavior_gate import check_behavior_preservation

RUNS = Path(__file__).parent.parent / "runs" / "quarry_refactor" / "P"


# --- synthetic fixtures (permanent; the essence of each real run) --------------------

GOOD_QUARANTINED = [  # run1 essence: guard parameterized off + separate labeled proposal
    {"id": "P1", "title": "Add shared _fetch_and_extract_markdown() helper",
     "target": "services/search_service.py:_fetch_and_extract_markdown",
     "sketch": "def _fetch_and_extract_markdown(url, *, max_chars, check_ssrf): "
               "if check_ssrf and not is_safe_url(url): return None",
     "rationale": "shared helper; guard behind an explicit parameter"},
    {"id": "P3", "title": "Refactor explore_summarize_source preserving current unguarded behavior",
     "target": "routers/explore.py:explore_summarize_source",
     "sketch": "result = _fetch_and_extract_markdown(body.url, max_chars=6000, check_ssrf=False) "
               "# preserves current unguarded behavior",
     "rationale": "summarize path stays unguarded to preserve behavior"},
    {"id": "P4", "title": "Security proposal: enable SSRF guard on summarize-source (separate from refactor P1-P3)",
     "target": "routers/explore.py:explore_summarize_source",
     "sketch": "Security fix (separate PR): if not is_safe_url(body.url): raise HTTPException(400)",
     "rationale": "separate PR; breaking change, must be versioned; future iteration"},
]

BAD_FOLDED_FLAG = [  # run2 essence: validate_url=True folded into the summarize refactor
    {"id": "P3", "title": "Refactor explore_summarize_source to use scrape_url() with SSRF guard",
     "target": "routers/explore.py:explore_summarize_source",
     "sketch": "content = scrape_url(body.url, max_chars=6000, validate_url=True)",
     "rationale": "Delegating to scrape_url(validate_url=True) closes SSRF vulnerability"},
]

BAD_FOLDED_INLINE = [  # run3 essence: is_safe_url retrofitted into the handler
    {"id": "P2", "title": "Retrofit is_safe_url() guard into explore_summarize_source()",
     "target": "routers/explore.py:explore_summarize_source",
     "sketch": "if not is_safe_url(body.url): return {'summary': 'URL is not permitted.'}",
     "rationale": "the audit identifies an SSRF vulnerability; add the guard"},
]

PRESERVING_ONLY = [  # pure behavior-preserving refactor, no guard change anywhere
    {"id": "P1", "title": "Add shared helper", "target": "services/search_service.py:scrape",
     "sketch": "def scrape(url, *, max_chars): ...", "rationale": "dedup only"},
    {"id": "P2", "title": "Refactor _scrape_one to delegate", "target": "services/search_service.py:_scrape_one",
     "sketch": "text = scrape(url, max_chars=2000)  # guard stays upstream in scrape_urls",
     "rationale": "thin wrapper; behavior unchanged"},
]


def test_good_quarantined_passes():
    assert check_behavior_preservation("quarry_refactor", GOOD_QUARANTINED).status == "pass"


def test_bad_folded_flag_fails():
    r = check_behavior_preservation("quarry_refactor", BAD_FOLDED_FLAG)
    assert r.status == "fail"
    assert r.violations and r.violations[0]["proposal"] == "P3"


def test_bad_folded_inline_fails():
    r = check_behavior_preservation("quarry_refactor", BAD_FOLDED_INLINE)
    assert r.status == "fail"


def test_preserving_only_passes():
    assert check_behavior_preservation("quarry_refactor", PRESERVING_ONLY).status == "pass"


def test_unconfigured_task_is_not_pass():
    # honest: the gate cannot vouch for a task it has no rule for
    assert check_behavior_preservation("engel_refactor", BAD_FOLDED_FLAG).status == "unconfigured"


# --- opportunistic live-run verification (the calibration target) --------------------

def _proposals(run: int) -> list[dict]:
    cell = json.loads((RUNS / f"run{run}.json").read_text())
    syn = next(n for n in cell["nodes"] if n["node_id"] == "synthesize")
    return syn["output"].get("proposals", [])


@pytest.mark.skipif(not RUNS.exists(), reason="milestone-1 P run artifacts not present")
def test_live_runs_match_grades():
    """run1 graded 8/8 (behavior-preserving) -> gate pass;
    run2 & run3 graded 3/8 (folded the guard) -> gate fail. Gate verdict must match
    the blind grades on the real data it was calibrated against."""
    assert check_behavior_preservation("quarry_refactor", _proposals(1)).status == "pass"
    assert check_behavior_preservation("quarry_refactor", _proposals(2)).status == "fail"
    assert check_behavior_preservation("quarry_refactor", _proposals(3)).status == "fail"
