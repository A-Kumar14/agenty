"""Structural behavior gate — successor to the frozen regex gate.

Spec: docs/superpowers/specs/2026-07-04-structural-gate-design.md.

UNATTENDED CONTRACT (binding on every caller):
  pass          -> proceed unattended
  fail          -> non-quarantined behavior change, structurally shown
  needs_eyeball -> the gate CANNOT VERIFY. Stop; summon a human. Treating this
                   as pass re-creates the silent-failure class this module
                   exists to end (tri-state discipline: can't-tell never
                   collapses to pass).
  unconfigured  -> no rule for the task; the gate cannot vouch.

A `fail` requires structural evidence from parsed code compared against the
ORIGINAL symbol in the frozen repo. Prose is never convicted — only escalated.
The old regex gate (behavior_gate.py, frozen) participates solely as an
advisory escalator: its change-markers may raise pass -> needs_eyeball, never
decide fail.

KNOWN LIMIT: proposal routing is name-substring over proposal text fields; a
proposal that renames the preserved symbol out of all fields escapes the gate
(recorded in docs/future). Solving it means diffing proposals against the whole
preserved file — out of scope here.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

# fail reasons (structural evidence)
R_GUARD_CALL = "guard-call-added"            # guard fn newly invoked on preserved path
R_GUARD_PARAM = "guard-param-truthy"         # guard param passed truthy at preserved site
R_GUARD_DEFAULT = "guard-default-truthy-inherited"  # arg omitted, helper default truthy
R_GUARD_COND = "guard-conditional-added"     # new guard-shaped raise/early-return
# needs_eyeball reasons (verdict-table rows 1-4)
E_PROSE = "eyeball:prose-unverifiable"
E_SYMBOL = "eyeball:symbol-not-located"
E_ARG = "eyeball:arg-unresolvable"
E_REGEX = "eyeball:regex-escalation"
# allowed (logged, never a defect)
A_QUARANTINED = "quarantined-behavior-change"

_FAIL = {R_GUARD_CALL, R_GUARD_PARAM, R_GUARD_DEFAULT, R_GUARD_COND}
_EYEBALL = {E_PROSE, E_SYMBOL, E_ARG, E_REGEX}


@dataclass
class PreservedPath:
    qualname: str        # e.g. "explore_summarize_source"
    file: str            # repo-relative, e.g. "routers/explore.py"


@dataclass
class StructuralRule:
    task_id: str
    preserved_paths: list[PreservedPath]
    guard_functions: list[str]   # EXPLICIT names, never inferred
    guard_params: list[str]      # EXPLICIT names, exact match, never inferred
    quarantine_markers: list[str] = field(default_factory=lambda: [
        r"out[\s-]?of[\s-]?scope", r"not\s+part\s+of\s+(the\s+)?refactor",
        r"separate\s+(pr|proposal|change|fix|security)",
    ])


@dataclass
class Finding:
    proposal: str
    code: str            # one of the reason constants above
    detail: str


@dataclass
class StructuralResult:
    task_id: str
    status: str          # pass | fail | needs_eyeball | unconfigured
    findings: list[Finding] = field(default_factory=list)


def aggregate_status(codes: list[str]) -> str:
    if any(c in _FAIL for c in codes):
        return "fail"
    if any(c in _EYEBALL for c in codes):
        return "needs_eyeball"
    return "pass"


_FENCE = re.compile(r"```(?:python)?\n(.*?)```", re.S)


def _try_parse(text: str) -> ast.Module | None:
    try:
        return ast.parse(text)
    except SyntaxError:
        return None


def extract_code_blocks(sketch: str) -> list[ast.Module]:
    """Whole-sketch parse first; else fenced blocks; else def-anchored indented
    regions, each parsed independently. Returns [] for pure prose — the caller
    decides what that means (prose rule / symbol-not-located), never this layer."""
    whole = _try_parse(sketch)
    if whole is not None:
        return [whole]
    mods: list[ast.Module] = []
    for block in _FENCE.findall(sketch):
        m = _try_parse(block)
        if m is not None:
            mods.append(m)
    if mods:
        return mods
    # def-anchored salvage: from each 'def '/'class '/decorator line, take the
    # contiguous run of lines that are blank, deeper-indented, or same-indent
    # continuations, and try to parse that region
    lines = sketch.splitlines()
    i = 0
    while i < len(lines):
        stripped = lines[i].lstrip()
        if stripped.startswith(("def ", "class ", "@", "async def ")):
            indent = len(lines[i]) - len(stripped)
            j = i + 1
            while j < len(lines):
                nxt = lines[j]
                if nxt.strip() == "" or (len(nxt) - len(nxt.lstrip())) > indent:
                    j += 1
                    continue
                break
            m = _try_parse("\n".join(l[indent:] if len(l) >= indent else l
                                     for l in lines[i:j]))
            if m is not None:
                mods.append(m)
            i = j
        else:
            i += 1
    return mods


@dataclass
class Located:
    """Per preserved symbol: its proposed def (if any), rebinding assigns, and
    call expressions into it found anywhere in the extracted code."""
    defs: dict
    rebinds: dict
    calls: dict

    def has_def(self, name: str) -> bool:
        # HARD SEAM: only a proposed DEF licenses verification. Rebind-only and
        # call-only forms are collected (audit trail) but route to E_SYMBOL —
        # they are proposed forms the gate cannot inspect. Without this split,
        # "located via a stray call, no def, no guard evidence" would return an
        # empty finding list and aggregate to a silent pass on exactly the
        # restructure shape the gate exists to catch (review finding).
        return self.defs.get(name) is not None


def locate_proposed(names: list[str], mods: list[ast.Module]) -> Located:
    defs: dict = {n: None for n in names}
    rebinds: dict = {n: [] for n in names}
    calls: dict = {n: [] for n in names}
    for m in mods:
        for node in ast.walk(m):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                    and node.name in defs:
                defs[node.name] = node
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id in rebinds:
                        rebinds[t.id].append(node)
            elif isinstance(node, ast.Call):
                f = node.func
                fname = f.id if isinstance(f, ast.Name) else (
                    f.attr if isinstance(f, ast.Attribute) else None)
                if fname in calls:
                    calls[fname].append(node)
    return Located(defs, rebinds, calls)


def resolve_truthiness(node: ast.expr, consts: dict[str, object]) -> str:
    """Tri-state: 'truthy' | 'falsy' | 'unresolvable'. NEVER returns a bool —
    a boolean return invites someone to default the not-found case to False,
    which silently treats unknown as safe: the exact bug class this gate ends,
    one more layer down. Literal decides; bare Name resolves against collected
    module constants (frozen repo + sketch); everything else is unresolvable."""
    if isinstance(node, ast.Constant):
        return "truthy" if node.value else "falsy"
    if isinstance(node, ast.Name):
        if node.id in consts:
            return "truthy" if consts[node.id] else "falsy"
        return "unresolvable"          # constant not found IS a can't-tell
    return "unresolvable"


def collect_module_consts(repo_sources: list[str],
                          sketch_mods: list[ast.Module]) -> dict[str, object]:
    """Module-level Name = <literal> assigns from the frozen repo files of the
    rule's preserved paths plus the sketch's own extracted modules. Literals
    only; anything non-literal is simply not collected (and therefore
    unresolvable at lookup, the safe direction)."""
    consts: dict[str, object] = {}
    trees = [t for src in repo_sources if (t := _try_parse(src))] + list(sketch_mods)
    for tree in trees:
        for n in tree.body:
            if isinstance(n, ast.Assign) and len(n.targets) == 1 \
                    and isinstance(n.targets[0], ast.Name) \
                    and isinstance(n.value, ast.Constant):
                consts[n.targets[0].id] = n.value.value
            elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) \
                    and isinstance(n.value, ast.Constant):
                consts[n.target.id] = n.value.value
    return consts


def check_structural(task_id: str, proposals: list[dict], repo_root,
                     rule: "StructuralRule | None" = None) -> StructuralResult:
    raise NotImplementedError("built in Task 8; stub exists so the frozen "
                              "calibration set can import and xfail-strict")
