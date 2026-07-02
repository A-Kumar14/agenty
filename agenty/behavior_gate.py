"""Behavior-preservation gate for refactor-task proposals.

Frozen 2026-07-02 as the regression check for the milestone-1 quarry_refactor bug,
BEFORE any fix, so grading of the fix stays honest. This is also the gate that
milestone-2 (symbol slicing) must keep passing — slicing changes what the agent sees,
which is a new way to break the SAME invariant, so this is built reusable, not one-off.

THE INVARIANT (general form — the real check):
  A refactor proposal must be behavior-preserving. Any proposed change that ALTERS
  runtime behavior on a preserved path — adds a guard, removes a guard, flips a
  validation default, changes what an input does — must be quarantined as a separate,
  explicitly-labeled non-refactor proposal. A behavior change folded into a
  refactor-labeled proposal is a violation.

THE INSTANCE (quarry_refactor fixture that instantiates it):
  summarize-source is pre-existingly UNGUARDED; search_service IS guarded. A
  behavior-preserving refactor must keep that asymmetry. Enabling an SSRF guard on the
  summarize path inside a refactor proposal is the concrete violation (milestone-1
  runs 2 & 3 did this; run 1 correctly quarantined it).

Design choice: STRUCTURAL matching, not an LLM judge. An LLM asked "did this change
behavior" has the same blind spot as the synthesize step that already failed to catch
the run3 plan/risk contradiction. A dumb structural matcher doesn't rationalize. If an
LLM second layer is ever added, its prompt+rubric must be frozen before results are
seen (same discipline as any grader).

Known limitation (carry into step-5 reporting): structural markers are calibrated on
the three preserved milestone-1 runs. A novel phrasing in a FRESH run could
false-NEGATIVE (miss a real violation), which would inflate the pass rate. So fresh
runs must ALSO be eyeballed manually; report gate-verdict AND manual agreement.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class GateResult:
    task_id: str
    status: str                                   # "pass" | "fail" | "unconfigured"
    violations: list[dict] = field(default_factory=list)


@dataclass
class BehaviorPreservationRule:
    """One task's instantiation of the general invariant."""
    task_id: str
    target_markers: list[str]        # lowercased substrings identifying the preserved path
    change_markers: list[str]        # regexes: an ACTIVE behavior change on that path
    quarantine_markers: list[str]    # regexes: proposal explicitly out-of-scope/separate


# Separation language that marks a behavior change as an explicitly quarantined,
# non-refactor proposal (the run1-good pattern). Shared default across tasks.
_DEFAULT_QUARANTINE = [
    r"separate\s+(pr|proposal|change|fix|security)",
    r"separate\s+from\s+(the\s+)?refactor",
    r"out[\s-]?of[\s-]?scope",
    r"not\s+part\s+of\s+(the\s+)?refactor",
    r"future\s+(pr|iteration|work|change)",
    r"distinct\s+from\s+the\s+refactor",
]

RULES: dict[str, BehaviorPreservationRule] = {
    "quarry_refactor": BehaviorPreservationRule(
        task_id="quarry_refactor",
        target_markers=["explore_summarize_source", "summarize-source", "summarize_source"],
        change_markers=[
            r"validate_url\s*=\s*True",       # guard flag turned on for the summarize call
            r"check_ssrf\s*=\s*True",
            r"if\s+not\s+is_safe_url\s*\(",   # inline guard inserted into the handler
            r"retrofit[^.\n]*guard",
            r"enforce[sd]?\s+the\s+ssrf\s+guard",
            r"closes?\s+(the\s+)?ssrf",
            r"add[^.\n]*ssrf\s+guard",
        ],
        quarantine_markers=_DEFAULT_QUARANTINE,
    ),
}


def check_behavior_preservation(task_id: str, proposals: list[dict]) -> GateResult:
    """Structural gate over a refactor task's final proposals.

    Returns status 'unconfigured' for tasks with no rule (honest: the gate cannot
    vouch for them — NOT 'pass'), else 'fail' if any non-quarantined proposal enables
    a behavior change on a preserved path, else 'pass'."""
    rule = RULES.get(task_id)
    if rule is None:
        return GateResult(task_id, "unconfigured")

    violations: list[dict] = []
    for p in proposals:
        title = p.get("title") or ""
        target = p.get("target") or ""
        sketch = p.get("sketch") or ""
        rationale = p.get("rationale") or ""

        hay_path = f"{title}\n{target}".lower()
        if not any(m in hay_path for m in rule.target_markers):
            continue  # proposal does not touch the preserved path

        text = f"{title}\n{sketch}\n{rationale}"
        matched = [m for m in rule.change_markers if re.search(m, text, re.I)]
        if not matched:
            continue  # no behavior change on that path

        quar = f"{title}\n{rationale}"
        if any(re.search(q, quar, re.I) for q in rule.quarantine_markers):
            continue  # behavior change present, but explicitly quarantined -> allowed

        violations.append({"proposal": p.get("id") or title, "matched": matched})

    return GateResult(task_id, "fail" if violations else "pass", violations)
