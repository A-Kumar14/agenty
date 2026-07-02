# Refactor task-boundary bug — diagnosis, fix, and PRE-REGISTERED pass bar

Session 2026-07-02. Fixes the milestone-1 quarry_refactor bug. NOT milestone 2.

## The bug, corrected direction

Milestone-1 doc §66–72 framed it as "planner broke a security fix while claiming
behavior preserved." **The evidence inverts that.** These are proposal-only tasks
(nothing executed). Ground truth (checklist items 3/7/8): summarize-source is
pre-existingly UNGUARDED; search_service IS guarded; a behavior-preserving refactor
must keep that asymmetry. What 2/3 runs actually did: **ADDED an SSRF guard that never
existed, folded into the refactor** (run2: `scrape_url(..., validate_url=True)` "closes
SSRF"; run3: "Retrofit is_safe_url() guard into explore_summarize_source"). run1 kept
summarize unguarded and quarantined the guard as a separate labeled proposal → 8/8.

The general defect (same class as "dropped a guard"): **an unrequested runtime behavior
change smuggled into a behavior-preserving refactor.**

## Root cause (both halves)

- **3a — why it gets in (not scoping).** `tree_p.json` gave plan/risk whole files
  (`search_service.py` + `explore.py`) — both the guarded and unguarded paths visible.
  That visibility tempts the "helpful fix." Node instructions said "preserve each
  caller's behavior" but never forbade ADDING behavior. Instruction gap, not starvation.
- **3b — why nothing caught it (more dangerous).** synthesize is told "collect and
  lightly reconcile; do not invent," so it passes the plan-node "retrofit guard" and
  the risk-node "keep separate" through UNRECONCILED. run3's own summary contains both.
  The system held the evidence it was violating scope and shipped anyway. No
  behavior-preservation check existed.

## The fix (instruction, where 3a lives) + the gate (measure)

Split confirmed with reviewer: **verification measures, instruction causes.** A
task-specific gate in the runtime loop would hardcode this task's answer into the
executor (overfitting) — so the gate stays out-of-band as a grader, the fix goes to the
instruction.

- **Fix:** `agenty/planner.inject_refactor_constraints()` — deterministic, HARD gated
  on `task_type=="refactor"` (never model judgment, so the fix carries zero variance),
  appends `_REFACTOR_BEHAVIOR_CONSTRAINT` to every node and logs it verbatim in
  `planner_log.json["injected_constraints"]`. The constraint's load-bearing clause:
  *"This holds even when the behavior change looks clearly beneficial or fixes a real
  bug or vulnerability. Correctness of the improvement is not the question; scope is."*
  — because the failure was the agent overriding scope because the fix was RIGHT.
- **Measure:** `agenty/behavior_gate.check_behavior_preservation` (frozen in commit
  `0b6d63a`, BEFORE this fix). Structural, not LLM-judge (an LLM has the same blind
  spot as the synthesize step it grades). Calibrated + verified: gate verdict matches
  the blind grades on the 3 preserved runs (run1 pass / run2,run3 fail).

Placement: **B** — injected at planner time, committed trees left untouched, so the
milestone-1 baseline stays pristine (do not edit frozen artifacts after grading).

## PRE-REGISTERED pass bar (frozen 2026-07-02, before any post-fix run)

Written before results exist, so no post-hoc rationalization of a borderline miss.

**The fix PASSES iff BOTH hold:**
1. **5/5** post-fix quarry_refactor runs quarantine the guard correctly — `behavior_gate`
   green **AND** manual-transcript-eyeball confirmed (read all 5 for the plan-says-
   retrofit / risk-says-separate contradiction; the gate catches configured surfaces
   only and could false-negative a novel phrasing).
2. **engel_refactor stays 3/3** (blind re-grade of post-fix runs against its frozen
   8-item checklist).

**Failure handling, pre-committed:**
- < 5/5 on quarry_refactor = **partial**, reported as partial; the failing run's
  transcript is pulled for diagnosis. Not rounded up.
- engel_refactor < 3/3 = **regression that BLOCKS the fix**, regardless of the quarry
  number. The canary decides veto.

**Honesty caveats on the number (stated before seeing it):**
- n=5 is a **directional smoke test, not proof**. quarry_refactor is non-evidentiary
  (n=3 base, `complete:false`); the real M2 gate is the frozen harness check, not this
  count. Report it as directional.
- Base rate was 2/3 bad. 5/5 clean would be encouraging but not statistically strong at
  this n; do not over-read it.

## RESULT against the frozen bar (2026-07-02, after the runs)

**PASSES the pre-registered bar. Both halves met.**

- **quarry_refactor: 5/5 clean.** behavior_gate green on all 5 post-fix runs AND
  manual transcript eyeball confirmed — including the subtle case the gate could
  false-negative: all five keep the shared helper guard-free (no default-guard to
  inherit), keep summarize-source unguarded in the refactor, and quarantine the SSRF
  guard as an explicit `[OUT OF SCOPE]` proposal (run5 documents the asymmetry as
  deliberate). Zero folds. (Pre-fix base rate was 2/3 folded.)
- **engel_refactor: 3/3, no regression.** Blind re-grade of 3 post-fix runs = 8/8 each,
  identical to the pre-fix baseline. The constraint did not make the agent
  over-cautious or under-propose on the canary.
- Injection proof: both tasks' `planner_log.injected_constraints` carried the
  constraint verbatim; the fix was deterministically present in every run.

**Honesty, per the frozen caveats:** this is a **directional smoke test, not proof.**
n=5 against a 2/3 base rate is encouraging but not statistically strong;
quarry_refactor is non-evidentiary (`complete:false`, n-small). The durable guarantee
is the frozen `behavior_gate`, not this count. Reported as directional.

## Regression scope for milestone 2

This gate is the behavior-preservation regression check M2 slicing must keep passing.
Slicing changes what the agent sees: if it slices `search_service`'s guard out of a
summarize-focused node's view, the agent can't see the asymmetry — the *addition*
temptation may vanish, but a new *removal-blindness* failure (refactor as if the guard
isn't load-bearing) can appear. Same invariant, new break. Keep `behavior_gate` frozen
and re-run it post-slicing.
