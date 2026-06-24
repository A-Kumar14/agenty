from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import Callable

from agenty.bundle import assemble_bundle
from agenty.goaltree import topological_order
from agenty.models import ContextBundle, GoalTree, NodeOutput, Status, Subgoal
from agenty.prices import cost_usd
from agenty.record import NodeRecord, RunSummary, write_records

# runner(node, bundle) -> (output, usage, retries)
Runner = Callable[[Subgoal, ContextBundle], tuple[NodeOutput, dict, int]]


def run_tree(tree: GoalTree, runner: Runner, repo_root: str, out_path: Path
             ) -> dict[str, Status]:
    by_id = {sg.id: sg for sg in tree.subgoals}
    order = topological_order(tree)

    completed: dict[str, NodeOutput] = {}
    statuses: dict[str, Status] = {}
    records: list[NodeRecord] = []

    for nid in order:
        node = by_id[nid]

        # Skip only when every dependency failed or was skipped (no survivors).
        if node.depends_on and all(
            statuses.get(dep) in ("failed", "skipped") for dep in node.depends_on
        ):
            statuses[nid] = "skipped"
            records.append(NodeRecord(
                node_id=nid, status="skipped", model=node.agent_type,
                input_tokens=0, output_tokens=0, cost_usd=0.0,
                wall_clock_s=0.0, validation_retries=0))
            continue

        start = time.monotonic()
        try:
            bundle = assemble_bundle(node, completed, tree.edges, repo_root=Path(repo_root))
            output, usage, retries = runner(node, bundle, NodeOutput)
            completed[nid] = output
            statuses[nid] = "ok"
            in_tok = usage.get("input_tokens", 0)
            out_tok = usage.get("output_tokens", 0)
            records.append(NodeRecord(
                node_id=nid, status="ok", model=node.agent_type,
                input_tokens=in_tok, output_tokens=out_tok,
                cost_usd=cost_usd(node.agent_type, in_tok, out_tok),
                wall_clock_s=time.monotonic() - start, validation_retries=retries))
        except Exception:                                  # noqa: BLE001 - non-fatal
            statuses[nid] = "failed"
            records.append(NodeRecord(
                node_id=nid, status="failed", model=node.agent_type,
                input_tokens=0, output_tokens=0, cost_usd=0.0,
                wall_clock_s=time.monotonic() - start, validation_retries=0))

    summary = RunSummary(
        run_id=uuid.uuid4().hex[:8],
        total_input_tokens=sum(r.input_tokens for r in records),
        total_output_tokens=sum(r.output_tokens for r in records),
        total_cost_usd=sum(r.cost_usd for r in records),
        total_wall_clock_s=sum(r.wall_clock_s for r in records),
    )
    write_records(out_path, records, summary)
    return statuses
