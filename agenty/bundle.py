from __future__ import annotations

import json
from pathlib import Path

from agenty.models import CodeFile, ContextBundle, Edge, NodeOutput, Subgoal


class BundleError(Exception):
    """Raised when an edge selects a field that does not exist on the dependency."""


def _select_field(dep_id: str, output, field: str) -> str:
    """Forward one whole field of a dependency output, or the entire output
    when field == '*'. Schema-agnostic: works for NodeOutput, ProposalOutput, etc."""
    if field == "*":
        return output.model_dump_json()
    if not hasattr(output, field):
        raise BundleError(
            f"edge from {dep_id} selects '{field}', not a field of {type(output).__name__}"
        )
    value = getattr(output, field)
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        # list of pydantic items (findings/proposals) -> lossless JSON
        return json.dumps([v.model_dump() for v in value])
    return str(value)


def assemble_bundle(
    node: Subgoal,
    completed_outputs: dict[str, NodeOutput],
    edges: list[Edge],
    repo_root: str | Path,
) -> ContextBundle:
    """Build a node's ContextBundle from ONLY its scoped files and edge-selected
    upstream fields. The dependency's full NodeOutput never enters the bundle, and
    file content is embedded here so the bundle is the single source for the model."""
    repo_root = Path(repo_root)
    upstream: list[str] = []
    for edge in edges:
        if edge.to_id != node.id:
            continue
        dep_out = completed_outputs.get(edge.from_id)
        if dep_out is None:
            continue
        for field in edge.select:
            upstream.append(_select_field(edge.from_id, dep_out, field))

    code: list[CodeFile] = []
    for ref in node.code_context:
        # strict read is load-bearing: enforce_slices linted the errors='replace'
        # text; strict-success text is byte-identical to that, and strict-failure
        # raises BEFORE rendering (same as the M1 whole-file path). Switching this
        # to errors='replace' would need the lint-vs-render equivalence re-checked.
        content = (repo_root / ref.path).read_text()
        if ref.symbols:
            # M2: symbols is the FINAL keep-set (selected ∪ closure), computed by
            # enforce_slices; render deterministically from it. Empty = whole file,
            # byte-identical to the M1 path.
            from agenty.slicer import render_slice
            content = render_slice(content, set(ref.symbols))
        code.append(CodeFile(path=ref.path, reason=ref.reason, content=content))

    return ContextBundle(
        task=node.description,
        code_context=code,
        upstream_findings=upstream,
        constraints=list(node.constraints),
    )


def render_prompt(bundle: ContextBundle) -> str:
    """The SINGLE assembly path: turn a bundle into the exact string the model
    sees. Reads ONLY from the bundle — never the disk, never an agent output.
    The leakage tests run against this output."""
    parts = [f"TASK:\n{bundle.task}"]
    if bundle.constraints:
        parts.append("CONSTRAINTS:\n" + "\n".join(f"- {c}" for c in bundle.constraints))
    if bundle.upstream_findings:
        parts.append(
            "UPSTREAM (curated — assume nothing beyond this):\n"
            + "\n".join(bundle.upstream_findings)
        )
    for cf in bundle.code_context:
        parts.append(f"FILE {cf.path} (reason: {cf.reason}):\n```\n{cf.content}\n```")
    return "\n\n".join(parts)
