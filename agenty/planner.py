"""Milestone-1 planner: automates arm-B per-node scoping (J1-J3) at fixed topology.

What Phase 1 exists to test. Given (goal, node descriptions, repo) it produces a
tree_p.json in the exact hand-B tree format, so the existing arm-B machinery runs it
unchanged. Tree TOPOLOGY stays fixed (same shapes as Phase 0) — milestone 1 isolates
the scoping variable; topology generation is a later milestone.

Layer split (established discipline — LLM judges, code enforces):
  * LLM scoper: selects files per node, grounded on D2 roles + D3 graph facts +
    skeletons. Never sees ground truth, checklists, or grades (binding blindness
    rule — planner code is fully generic, zero task-specific branches).
  * enforce(): post-parse code enforcement —
      R3   : the sink node never gets files (stripped, logged)
      D1   : every NON-LIVE file scoped into a node must have usage context
             co-present. Missing -> usage file < XCTX_THRESHOLD_TOKENS: widen the
             node (pull usage in). Bigger: dedicated cross-context node holding
             definition + usage together (NOT the sink), wired recon->xctx->sink.
             Orphans (no usage anywhere) are logged, never silent.
      J2   : width guard — node scope approaching the arm-A dump total is a warning
      misc : hallucinated paths dropped, logged
    Every decision lands in the planner log (observability requirement: prove D1
    option (b) never degrades to warn-and-best-topic-match).

Planner token overhead (roles pass + scoper) is accumulated separately and reported
alongside — never mixed into the execution cost that Rule A compares.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from pydantic import BaseModel

from agenty.roles import Liveness, liveness_for
from agenty.staticgraph import FileNode, build_graph, file_skeleton

XCTX_THRESHOLD_TOKENS = 3000   # D1 size split — a guess to validate at milestone 1
WIDTH_WARN_FRACTION = 0.7      # J2: node scope vs arm-A dump total
_TOKENS_PER_CHAR = 0.25        # rough estimate; only used for thresholds/warnings

# Fix (2026-07-02) for the milestone-1 quarry_refactor task-boundary bug: 2/3 runs
# folded an out-of-scope SSRF guard into a behavior-preserving refactor. Root cause was
# an instruction gap — the nodes were told to "preserve each caller's behavior" but not
# forbidden from ADDING new behavior. The final clause is the load-bearing one: the
# failure was the agent overriding scope because the fix looked correct, so "being
# right isn't license" must be said explicitly (three runs of evidence it won't infer
# it). Injected deterministically by task_type, never by model judgment.
_REFACTOR_BEHAVIOR_CONSTRAINT = (
    "BEHAVIOR-PRESERVING REFACTOR ONLY. Do NOT add, remove, or change any runtime "
    "behavior — including security hardening (guards, validation, defaults, error "
    "handling). If you identify a beneficial behavior change, emit it as a SEPARATE "
    "proposal whose title explicitly labels it out-of-scope / not part of the refactor; "
    "never fold a behavior change into a refactor proposal. This holds even when the "
    "behavior change looks clearly beneficial or fixes a real bug or vulnerability. "
    "Correctness of the improvement is not the question; scope is. A real vulnerability "
    "left unguarded is the correct output of a behavior-preserving refactor, provided "
    "it is surfaced separately."
)


def inject_refactor_constraints(template: dict, task_type: str) -> list[str]:
    """Deterministic, task_type-gated injection of the behavior-preservation
    constraint into every node of a refactor task. HARD code-path gate on task_type,
    never a model judgment — so the fix itself carries zero variance. Returns the
    injected constraint list (for planner_log), empty for non-refactor tasks."""
    if task_type != "refactor":
        return []
    for s in template["subgoals"]:
        s.setdefault("constraints", []).append(_REFACTOR_BEHAVIOR_CONSTRAINT)
    return [_REFACTOR_BEHAVIOR_CONSTRAINT]


# ---------- LLM scoper output schema ------------------------------------------------

class FileChoice(BaseModel):
    path: str
    reason: str


class NodeScope(BaseModel):
    node_id: str
    files: list[FileChoice]


class PlanOutput(BaseModel):
    nodes: list[NodeScope]


# ---------- deterministic helpers ---------------------------------------------------

def _est_tokens(repo_root: Path, rel: str) -> int:
    try:
        return int(len((Path(repo_root) / rel).read_text(errors="replace")) * _TOKENS_PER_CHAR)
    except OSError:
        return 0


def _module_name(rel: str) -> str:
    parts = rel[:-3].split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def usage_context(rel: str, graph: dict[str, FileNode], repo_root: Path) -> list[str]:
    """Files that constitute rel's usage context: static importers PLUS files whose
    raw text mentions its module name (catches the twilio case — a commented-out
    import is invisible to the import graph but greppable). Text match is exact
    dotted-name or stem>=6 chars, same best-effort spirit as the extractor."""
    out = list(graph[rel].imported_by)
    dotted = _module_name(rel)
    stem = rel.rsplit("/", 1)[-1][:-3]
    for other in graph:
        if other == rel or other in out:
            continue
        try:
            text = (Path(repo_root) / other).read_text(errors="replace")
        except OSError:
            continue
        if dotted in text or (len(stem) >= 6 and re.search(rf"\b{re.escape(stem)}\b", text)):
            out.append(other)
    return out


def _annotate_liveness(reason: str, rel: str, graph: dict[str, FileNode]) -> str:
    """Append the static liveness fact to a non-live file's reason so the EXECUTING
    agent sees it. Facts, hedged exactly as much as the graph supports."""
    status = graph[rel].caller_status
    lv = liveness_for(status)
    if lv is Liveness.LIVE or "liveness:" in reason:
        return reason
    if lv is Liveness.UNKNOWN:
        kinds = sorted({m.split(":", 1)[0] for m in graph[rel].dynamic_markers})
        return (f"{reason} [liveness: no static callers found, but may be invoked "
                f"dynamically ({', '.join(kinds)}); do not assert it is live or dead "
                f"beyond what its usage shows]")
    return (f"{reason} [liveness: zero static callers and zero references found in "
            f"the repo; likely dormant or dead — do not report findings in it as "
            f"live vulnerabilities without wiring evidence]")


def _sink_id(tree: dict) -> str:
    froms = {e["from_id"] for e in tree["edges"]}
    sinks = [s["id"] for s in tree["subgoals"] if s["id"] not in froms]
    return sinks[0]


def _sink_select(tree: dict, sink: str) -> list[str]:
    for e in tree["edges"]:
        if e["to_id"] == sink:
            return list(e["select"])
    return ["findings"]


def _root_id(tree: dict) -> str | None:
    roots = [s["id"] for s in tree["subgoals"] if not s["depends_on"]]
    return roots[0] if roots else None


def enforce(tree: dict, scopes: dict[str, list[dict]], graph: dict[str, FileNode],
            repo_root: Path, arm_a_paths: list[str] | None = None) -> tuple[dict, list[dict]]:
    """Apply code-enforced rules to LLM-proposed scopes. Returns (tree_p, log).
    Pure and deterministic — fully testable without an LLM."""
    tree = json.loads(json.dumps(tree))  # deep copy; never mutate the template
    log: list[dict] = []
    sink = _sink_id(tree)
    root = _root_id(tree)
    sink_sel = _sink_select(tree, sink)
    by_id = {s["id"]: s for s in tree["subgoals"]}

    # drop hallucinated paths first
    clean: dict[str, list[dict]] = {}
    for nid, files in scopes.items():
        kept = []
        for f in files:
            if f["path"] in graph:
                kept.append({"path": f["path"], "symbols": [], "reason": f["reason"]})
            else:
                log.append({"action": "drop-hallucinated-path", "node": nid, "file": f["path"]})
        clean[nid] = kept

    # R3: the sink never gets files
    if clean.get(sink):
        log.append({"action": "strip-sink-files", "node": sink,
                    "files": [f["path"] for f in clean[sink]]})
        clean[sink] = []

    xctx_nodes: list[dict] = []
    for nid, files in clean.items():
        node = by_id.get(nid)
        if node is None:
            continue
        scope_paths = {f["path"] for f in files}
        final = list(files)
        for f in files:
            rel = f["path"]
            if liveness_for(graph[rel].caller_status) is Liveness.LIVE:
                continue  # D1 targets non-live judgment cases only
            usage = usage_context(rel, graph, repo_root)
            if not usage:
                log.append({"action": "d1-orphan-no-usage-context", "node": nid, "file": rel})
                continue
            if any(u in scope_paths for u in usage):
                continue  # usage already co-present
            u = min(usage, key=lambda p: _est_tokens(repo_root, p))
            u_tokens = _est_tokens(repo_root, u)
            if u_tokens < XCTX_THRESHOLD_TOKENS:
                final.append({"path": u, "symbols": [],
                              "reason": f"usage context of {rel} (D1 widen)"})
                scope_paths.add(u)
                log.append({"action": "d1-widen", "node": nid, "file": rel,
                            "pulled_in": u, "usage_tokens": u_tokens,
                            "why": "non-live file needs usage context; usage file under threshold"})
            else:
                xid = f"xctx_{rel.rsplit('/', 1)[-1][:-3]}"
                stem = rel.rsplit("/", 1)[-1]
                xctx_nodes.append({
                    "id": xid,
                    "description": (
                        f"Judge {stem} together with its usage context. This file is "
                        f"not confirmed live; decide from BOTH its definition and its "
                        f"usage sites whether findings about it are live, dormant, or "
                        f"dead — do not assert liveness beyond what the usage shows."),
                    "depends_on": [root] if root else [],
                    "agent_type": "sonnet",
                    "code_context": [
                        {"path": rel, "symbols": [],
                         "reason": _annotate_liveness("definition site", rel, graph)},
                        {"path": u, "symbols": [], "reason": "usage context (D1 cross-context)"},
                    ],
                    "constraints": ["Do not modify code."],
                })
                final = [x for x in final if x["path"] != rel]
                scope_paths.discard(rel)
                log.append({"action": "d1-cross-context", "node": nid, "file": rel,
                            "xctx_node": xid, "usage_file": u, "usage_tokens": u_tokens,
                            "why": "usage file over threshold; duplication would gut per-node savings"})

        # the liveness fact must travel WITH the file to the executor: the planner
        # knowing a file is not-confirmed-live is useless if the executing agent
        # judges it blind (the §2 mechanism, closed end-to-end)
        for f in final:
            f["reason"] = _annotate_liveness(f["reason"], f["path"], graph)
        node["code_context"] = final

        # J2 width guard
        if arm_a_paths:
            dump_total = sum(_est_tokens(repo_root, p) for p in arm_a_paths)
            scope_total = sum(_est_tokens(repo_root, f["path"]) for f in final)
            if dump_total and scope_total / dump_total > WIDTH_WARN_FRACTION:
                log.append({"action": "width-warning", "node": nid,
                            "scope_tokens": scope_total, "dump_tokens": dump_total,
                            "why": "node scope approaching the dump baseline — curation degenerating"})

    for x in xctx_nodes:
        tree["subgoals"].insert(-1, x)  # before the sink for readability
        if root:
            tree["edges"].append({"from_id": root, "to_id": x["id"], "select": ["summary"]})
        tree["edges"].append({"from_id": x["id"], "to_id": sink, "select": sink_sel})
        # the sink must depend on the new node so it runs after it
        by_id[sink]["depends_on"] = sorted(set(by_id[sink]["depends_on"]) | {x["id"]})

    return tree, log


# ---------- the LLM scoper ------------------------------------------------------------

_SCOPER_INSTRUCTIONS = """\
You are scoping context for a team of analysis agents working on ONE task in a Python
repository. For EACH node listed below, select the files (by exact path) that node
needs to do its specific sub-task well — and nothing more. Base every choice on the
FILE INVENTORY facts (roles, liveness, import graph, skeleton). Rules:
- Select files per node independently; do not give every node everything.
- Cite a short reason per file.
- Files with liveness=unknown may be invoked dynamically; do not treat them as dead.
- The final merge node needs NO files; give it none.
"""


def _render_scoper_prompt(goal: str, tree: dict, graph: dict[str, FileNode],
                          skeletons: dict[str, str], roles_by_path: dict) -> str:
    parts = [_SCOPER_INSTRUCTIONS, f"## TASK GOAL\n{goal}", "## NODES"]
    for s in tree["subgoals"]:
        parts.append(f"- {s['id']}: {s['description']}")
    parts.append("## FILE INVENTORY")
    for rel in sorted(graph):
        n = graph[rel]
        r = roles_by_path.get(rel)
        roles = ",".join(x.value for x in r.roles) if r else "?"
        lv = liveness_for(n.caller_status).value
        parts.append(f"### {rel}\nroles={roles} liveness={lv} "
                     f"imported_by={n.imported_by or '[]'}")
        sk = skeletons.get(rel, "")
        if sk:
            parts.append(sk[:2000])
    return "\n".join(parts)


def plan_task(task_folder: str, model: str = "claude-haiku-4-5") -> dict:
    """Plan one task: roles pass + scoper pass + code enforcement. Writes
    tree_p.json and planner_log.json into the task folder. Returns a summary with
    the planner's own token overhead (reported separately from execution cost).

    Blindness: reads ONLY meta.json (repo_root) and tree.json (topology + node
    descriptions). Never ground_truth.json, checklist.json, or any grades."""
    from agenty.llmcall import get_client, parse_structured
    from agenty.roles import assign_roles

    d = Path(task_folder)
    meta = json.loads((d / "meta.json").read_text())
    tree = json.loads((d / "tree.json").read_text())
    repo_root = Path(meta["repo_root"])

    # strip hand-B scoping from the template — the planner must supply its own
    template = json.loads(json.dumps(tree))
    for s in template["subgoals"]:
        s["code_context"] = []

    # behavior-preservation fix: deterministic, task_type-gated (never model judgment)
    injected = inject_refactor_constraints(template, meta["task_type"])

    usage: dict = {}
    graph = build_graph(repo_root)
    skeletons = {rel: file_skeleton(repo_root / rel) for rel in graph}
    roles = assign_roles(repo_root, model=model, usage=usage)
    roles_by_path = {r.path: r for r in roles}

    prompt = _render_scoper_prompt(template["goal"], template, graph, skeletons, roles_by_path)
    client = get_client()
    out = parse_structured(client, prompt, PlanOutput, model, usage=usage)
    scopes = {ns.node_id: [{"path": f.path, "reason": f.reason} for f in ns.files]
              for ns in out.nodes}

    arm_a_paths = None
    a_file = d / "arm_a_files.json"
    if a_file.exists():
        arm_a_paths = json.loads(a_file.read_text())["files"]

    tree_p, log = enforce(template, scopes, graph, repo_root, arm_a_paths=arm_a_paths)

    (d / "tree_p.json").write_text(json.dumps(tree_p, indent=2))
    (d / "planner_log.json").write_text(json.dumps(
        {"task": d.name, "planner_usage": usage,
         "injected_constraints": injected,   # verbatim proof the fix was present
         "decisions": log}, indent=2))
    return {"task": d.name, "tree": str(d / "tree_p.json"),
            "planner_usage": usage, "decisions": len(log),
            "injected_constraints": injected,
            "d1_actions": [e for e in log if e["action"].startswith("d1-")]}
