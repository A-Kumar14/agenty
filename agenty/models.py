from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

Severity = Literal["low", "med", "high", "crit"]
Status = Literal["ok", "failed", "skipped"]


class FileRef(BaseModel):
    path: str
    symbols: list[str] = []      # specific funcs/classes; empty = whole file
    reason: str                  # why this node needs it


class CodeFile(BaseModel):
    path: str
    reason: str
    content: str                 # resolved file content; bundle is self-contained


class ContextBundle(BaseModel):
    task: str
    code_context: list[CodeFile]   # resolved content, NOT bare refs — what the model sees
    upstream_findings: list[str]
    constraints: list[str]


class Finding(BaseModel):
    id: str
    title: str
    severity: Severity
    location: str
    evidence: str
    proposed_fix: str


class NodeOutput(BaseModel):
    findings: list[Finding]
    summary: str


class Edge(BaseModel):
    from_id: str
    to_id: str
    select: list[str]            # whole upstream field names that flow


class Subgoal(BaseModel):
    id: str
    description: str
    depends_on: list[str]
    agent_type: str              # selects model
    code_context: list[FileRef]
    constraints: list[str]
    output: NodeOutput | None = None


class GoalTree(BaseModel):
    goal: str
    subgoals: list[Subgoal]
    edges: list[Edge]


class Proposal(BaseModel):
    id: str
    title: str
    target: str           # file or symbol the change touches
    rationale: str
    sketch: str           # short description of the change; NOT applied to the repo


class ProposalOutput(BaseModel):
    proposals: list[Proposal]
    summary: str


# task_type -> the NodeOutput-shaped schema all three arms of that task use
OUTPUT_SCHEMAS: dict[str, type[BaseModel]] = {
    "security": NodeOutput,
    "add-feature": ProposalOutput,
    "refactor": ProposalOutput,
}
