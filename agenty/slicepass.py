"""M2 Stage 1 — LLM symbol selection + the pre-registered slice-freeze protocol.

Sampling protocol (spec, frozen 2026-07-02): run Stage 1 `samples` times (3 per
task, 5 on engel_refactor — the thin-margin task), enforce each, freeze the sample
with the MEDIAN total sliced tokens; the others exist only to measure spread. The
choice rule is pre-registered so it can't cherry-pick after seeing costs. Per-sample
per-file kept sets are logged — for engel_refactor that log answers the named
question: was build_weekly_insight elided in k/5 samples?

Blindness: reads ONLY meta.json and tree_p.json. Never ground truth, checklists,
grades. LLM token cost accumulates into planner-overhead usage, reported separately
from execution cost (with a running cumulative tally — the product number nets it).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from agenty.slicer import _est_tokens, enforce_slices, render_slice
from agenty.staticgraph import file_skeleton


class SliceChoice(BaseModel):
    path: str
    mode: Literal["whole", "slice"]
    symbols: list[str]
    edit_target: bool
    reason: str


class NodeSliceChoices(BaseModel):
    node_id: str
    files: list[SliceChoice]


class SlicePlan(BaseModel):
    nodes: list[NodeSliceChoices]


_INSTRUCTIONS = """\
You are narrowing per-node file context for a team of analysis agents. The FILES per
node are already chosen and FIXED — you only decide, per file, whether the node needs
the WHOLE file or only specific top-level symbols (functions, classes, or
Class.method) from it. Rules:
- Name symbols exactly as they appear in the skeleton.
- mode="slice" with the minimal symbol set the node's sub-task needs; dependencies
  are closed automatically — do not pad.
- Files whose reason is an existence/scope-boundary check usually need very few
  symbols.
- mode="whole" when the node genuinely needs most of the file.
- edit_target=true iff the node proposes changes IN that file. When unsure, true.
"""

# Sampling round 1 (2026-07-03) proved 2000 starves the pass: the biggest real
# skeleton is 9,336 chars (routers/explore.py) and truncation hit exactly the
# files slicing targets — the LLM couldn't name unseen symbols and defaulted to
# whole/select-all. 20000 = 2x headroom over the observed max; the cap stays as
# a logged safety valve, not an expected code path.
_SKELETON_CAP = 20000


def _render_prompt(tree: dict, task_type: str,
                   repo_root: Path) -> tuple[str, list[dict]]:
    """Returns (prompt, truncations). A truncated skeleton means the LLM never
    saw later symbols and can't select them — over-inclusion or a bad slice on
    that file is then explainable from the log instead of mysterious."""
    parts = [_INSTRUCTIONS, f"## TASK GOAL\n{tree['goal']}",
             f"task_type: {task_type}", "## NODES AND THEIR FIXED FILES"]
    seen: set[str] = set()
    for sg in tree["subgoals"]:
        parts.append(f"### node {sg['id']}: {sg['description']}")
        for ref in sg["code_context"]:
            parts.append(f"- {ref['path']} (reason: {ref['reason']})")
            seen.add(ref["path"])
    parts.append("## FILE SKELETONS")
    truncations: list[dict] = []
    for rel in sorted(seen):
        sk = file_skeleton(repo_root / rel)
        if len(sk) > _SKELETON_CAP:
            truncations.append({"file": rel, "skeleton_chars": len(sk),
                                "cap": _SKELETON_CAP})
        parts.append(f"### {rel}\n{sk[:_SKELETON_CAP]}")
    return "\n".join(parts), truncations


def _sample_total(tree2: dict, repo_root: Path) -> int:
    """Total post-enforcement file tokens across all nodes (the quantity the cost
    bar moves on)."""
    total = 0
    for sg in tree2["subgoals"]:
        for ref in sg["code_context"]:
            src = (repo_root / ref["path"]).read_text(errors="replace")
            text = render_slice(src, set(ref["symbols"])) if ref["symbols"] else src
            total += _est_tokens(text)
    return total


def slice_task(task_folder: str, samples: int = 3,
               model: str = "claude-haiku-4-5", llm=None) -> dict:
    """Run Stage 1 `samples` times, enforce each, freeze the median-total sample.
    Writes tree_p2.json + slicer_log.json. `llm` is injectable for tests:
    callable(prompt) -> SlicePlan; production default uses llmcall."""
    assert samples % 2 == 1, \
        "samples must be odd — the median-freeze protocol is defined on odd counts"
    d = Path(task_folder)
    meta = json.loads((d / "meta.json").read_text())
    tree_p = json.loads((d / "tree_p.json").read_text())
    repo_root = Path(meta["repo_root"])
    task_type = meta["task_type"]
    usage: dict = {}

    if llm is None:
        from agenty.llmcall import get_client, parse_structured
        client = get_client()

        def llm(prompt: str) -> SlicePlan:
            return parse_structured(client, prompt, SlicePlan, model, usage=usage)

    prompt, truncations = _render_prompt(tree_p, task_type, repo_root)
    results = []
    for i in range(samples):
        plan = llm(prompt)
        choices = {n.node_id: [f.model_dump() for f in n.files] for n in plan.nodes}
        tree2, log = enforce_slices(tree_p, choices, repo_root, task_type)
        kept_by_file = {
            f"{sg['id']}:{ref['path']}": ref["symbols"]
            for sg in tree2["subgoals"] for ref in sg["code_context"]
        }
        results.append({"sample": i,
                        "total_sliced_tokens": _sample_total(tree2, repo_root),
                        "kept_by_file": kept_by_file, "tree": tree2, "log": log})

    # deterministic tie-break: equal totals resolve by lowest sample index —
    # likely in practice (stable pass + size-floor fallbacks give identical
    # totals), and the frozen choice must never look like sort-order luck
    order = sorted(range(samples),
                   key=lambda i: (results[i]["total_sliced_tokens"], i))
    frozen_index = order[samples // 2]     # median position; samples asserted odd
    frozen = results[frozen_index]

    (d / "tree_p2.json").write_text(json.dumps(frozen["tree"], indent=2))
    (d / "slicer_log.json").write_text(json.dumps({
        "task": d.name,
        "protocol": ("median-of-odd-samples by (total_sliced_tokens, sample_index); "
                     "tie-break = lowest index (pre-registered)"),
        "skeleton_truncations": truncations,
        "samples": [{k: s[k] for k in ("sample", "total_sliced_tokens", "kept_by_file")}
                    for s in results],
        "frozen_index": frozen_index,
        "frozen_sample": frozen["sample"],
        "spread_tokens": results[order[-1]]["total_sliced_tokens"]
                         - results[order[0]]["total_sliced_tokens"],
        "decisions": frozen["log"],
        "planner_usage": usage,
    }, indent=2))
    return {"task": d.name, "frozen_index": frozen_index,
            "total_sliced_tokens": frozen["total_sliced_tokens"],
            "spread_tokens": results[order[-1]]["total_sliced_tokens"]
                             - results[order[0]]["total_sliced_tokens"],
            "planner_usage": usage}
