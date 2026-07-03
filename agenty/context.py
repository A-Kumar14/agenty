from __future__ import annotations

from pathlib import Path

from agenty.bundle import assemble_bundle, _select_field
from agenty.models import CodeFile, ContextBundle, NodeOutput, Subgoal


class ContextError(Exception):
    """Authored context required for an arm is missing (A/C never compute it)."""


def _read_files(repo_root: str, paths: list[str]) -> list[CodeFile]:
    out: list[CodeFile] = []
    for p in paths:
        content = (Path(repo_root) / p).read_text()
        out.append(CodeFile(path=p, reason="arm-authored", content=content))
    return out


def _dump(node: Subgoal, completed: dict, inp) -> ContextBundle:
    if inp.arm_a_files is None:
        raise ContextError(f"arm A requested but no authored file set for node {node.id}")
    # Every node gets the whole independent relevant set...
    code = _read_files(inp.repo_root, inp.arm_a_files)
    # ...plus the FULL NodeOutput of every completed dependency (mechanism OFF).
    upstream = [_select_field(dep, completed[dep], "*")
                for dep in node.depends_on if dep in completed]
    return ContextBundle(task=node.description, code_context=code,
                         upstream_findings=upstream, constraints=list(node.constraints))


def _ideal(node: Subgoal, completed: dict, inp) -> ContextBundle:
    if inp.arm_c is None or node.id not in inp.arm_c:
        raise ContextError(f"arm C requested but no authored ideal context for node {node.id}")
    spec = inp.arm_c[node.id]
    code = _read_files(inp.repo_root, spec.get("files", []))
    upstream: list[str] = []
    for sel in spec.get("upstream", []):
        dep = completed.get(sel["from_id"])
        if dep is None:
            continue
        for field in sel["fields"]:
            upstream.append(_select_field(sel["from_id"], dep, field))
    return ContextBundle(task=node.description, code_context=code,
                         upstream_findings=upstream, constraints=list(node.constraints))


def build_context(node: Subgoal, completed: dict[str, NodeOutput], inp, arm: str) -> ContextBundle:
    """One dispatcher. B is real logic (edge/scoped); A and C are loaders of
    hand-authored context that hard-fail rather than compute."""
    if arm in ("B", "curated", "P", "planner", "P2"):
        # P = planner-authored tree, P2 = sliced tree; identical mechanism to B —
        # only the tree differs (slices render inside assemble_bundle via symbols)
        return assemble_bundle(node, completed, inp.tree.edges, repo_root=inp.repo_root)
    if arm in ("A", "dump"):
        return _dump(node, completed, inp)
    if arm in ("C", "ideal"):
        return _ideal(node, completed, inp)
    raise ContextError(f"unknown arm {arm!r}")
