from __future__ import annotations

import time
from pathlib import Path

from agenty.context import build_context
from agenty.goaltree import topological_order
from agenty.persist import CellNode, cell_path, write_cell
from agenty.prices import cost_usd
from agenty.taskinputs import load_task
from agenty.tokensplit import split_input_tokens
from agenty import runner as runner_mod


def cell_done(runs_root: Path, task: str, arm: str, run: int) -> bool:
    return cell_path(runs_root, task, arm, run).exists()


def run_cell(task_folder: str, arm: str, run: int, runs_root: Path,
             runner=None, counter=None) -> Path:
    """Run one (task, arm, run) cell to completion and persist it.
    `runner` and `counter` are injectable for tests; production passes the real ones."""
    runner = runner or runner_mod.run_node
    inp = load_task(task_folder, arms=[arm])
    by_id = {sg.id: sg for sg in inp.tree.subgoals}
    schema = inp.output_schema

    completed: dict[str, object] = {}
    statuses: dict[str, str] = {}
    cell_nodes: list[CellNode] = []

    for nid in topological_order(inp.tree):
        node = by_id[nid]
        # Non-fatal skip: all hard deps are failed/skipped
        if node.depends_on and all(
            statuses.get(d) in ("failed", "skipped") for d in node.depends_on
        ):
            statuses[nid] = "skipped"
            cell_nodes.append(CellNode(nid, "skipped", node.agent_type, None,
                0, 0, 0, 0, 0.0, 0.0, 0))
            continue

        start = time.monotonic()
        try:
            bundle = build_context(node, completed, inp, arm=arm)
            split = (
                split_input_tokens(bundle, runner_mod.MODEL_FOR[node.agent_type], counter)
                if counter
                else {"file_input_tokens": 0, "upstream_input_tokens": 0}
            )
            output, usage, retries = runner(node, bundle, schema)
            completed[nid] = output
            statuses[nid] = "ok"
            in_tok = usage.get("input_tokens", 0)
            out_tok = usage.get("output_tokens", 0)
            cell_nodes.append(CellNode(
                nid, "ok", node.agent_type, output,
                in_tok, out_tok,
                split["file_input_tokens"], split["upstream_input_tokens"],
                cost_usd(node.agent_type, in_tok, out_tok),
                time.monotonic() - start, retries,
            ))
        except Exception:  # noqa: BLE001 - non-fatal
            statuses[nid] = "failed"
            cell_nodes.append(CellNode(nid, "failed", node.agent_type, None,
                0, 0, 0, 0, 0.0, time.monotonic() - start, 0))

    return write_cell(runs_root, inp.task_id, arm, run, cell_nodes)


def run_matrix(task_folders: list[str], arms: list[str], runs: int,
               runs_root: Path, counter=None) -> None:
    """Resumable: skip any cell already persisted. Real runs use the model-aware
    count_tokens counter, so each node's split is counted with its own tokenizer."""
    if counter is None:
        import anthropic
        from agenty.tokensplit import anthropic_counter
        counter = anthropic_counter(anthropic.Anthropic())
    for folder in task_folders:
        task_id = Path(folder).name
        for arm in arms:
            for r in range(1, runs + 1):
                if cell_done(runs_root, task_id, arm, r):
                    print(f"skip {task_id}/{arm}/run{r} (done)")
                    continue
                print(f"run  {task_id}/{arm}/run{r} ...")
                run_cell(folder, arm, r, runs_root, counter=counter)
