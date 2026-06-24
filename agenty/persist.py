from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from agenty.models import Status


@dataclass
class CellNode:
    node_id: str
    status: Status
    model: str
    output: BaseModel | None       # full NodeOutput / ProposalOutput, or None if failed/skipped
    input_tokens: int
    output_tokens: int
    file_input_tokens: int
    upstream_input_tokens: int
    cost_usd: float
    wall_clock_s: float
    validation_retries: int


def cell_path(runs_root: Path, task: str, arm: str, run: int) -> Path:
    return Path(runs_root) / task / arm / f"run{run}.json"


def write_cell(runs_root: Path, task: str, arm: str, run: int, nodes: list[CellNode]) -> Path:
    p = cell_path(runs_root, task, arm, run)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "task": task, "arm": arm, "run": run,
        "nodes": [
            {**{k: v for k, v in n.__dict__.items() if k != "output"},
             "output": (n.output.model_dump() if n.output is not None else None)}
            for n in nodes
        ],
    }
    p.write_text(json.dumps(payload, indent=2))
    return p
