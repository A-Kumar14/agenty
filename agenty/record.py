from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from agenty.models import Status


class NodeRecord(BaseModel):
    node_id: str
    status: Status
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    wall_clock_s: float
    validation_retries: int
    known_vuln_id: str | None = None


class RunSummary(BaseModel):
    run_id: str
    total_input_tokens: int
    total_output_tokens: int
    total_cost_usd: float
    total_wall_clock_s: float


def write_records(path: Path, records: list[NodeRecord], summary: RunSummary) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({"kind": "node", **r.model_dump()}) for r in records]
    lines.append(json.dumps({"kind": "run_summary", **summary.model_dump()}))
    path.write_text("\n".join(lines) + "\n")
