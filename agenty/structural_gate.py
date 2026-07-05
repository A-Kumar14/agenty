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


def check_structural(task_id: str, proposals: list[dict], repo_root,
                     rule: "StructuralRule | None" = None) -> StructuralResult:
    raise NotImplementedError("built in Task 8; stub exists so the frozen "
                              "calibration set can import and xfail-strict")
