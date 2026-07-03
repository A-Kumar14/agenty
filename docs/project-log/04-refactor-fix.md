# 04 — The refactor task-boundary bug: diagnosis and fix

Full engineering record: `docs/superpowers/phase1/03-refactor-boundary-fix.md`. This is
the consolidated summary.

## The bug (and its inverted framing)

Milestone 1 flagged that `quarry_refactor` regressed on 2/3 runs. The initial framing was
"the planner broke a security fix." **The evidence inverted that:** these are
proposal-only tasks (nothing executed), and the ground truth is that summarize-source is
*pre-existingly unguarded* (a real SSRF hole) while search_service *is* guarded — a
behavior-preserving refactor must preserve that asymmetry. What 2/3 runs actually did:
**ADDED an SSRF guard that never existed**, folded into the refactor (run2:
`validate_url=True` "closes SSRF"; run3: "retrofit is_safe_url() guard"). run1 correctly
kept summarize unguarded and quarantined the guard as a *separate, labeled* proposal.

The general defect (same class as "dropped a guard," opposite direction): **an unrequested
runtime behavior change smuggled into a behavior-preserving refactor.**

## Root cause (both halves)

- **Why it got in (not scoping):** the nodes had whole files, so both the guarded and
  unguarded paths were visible — that visibility *tempts* a "helpful fix." The instruction
  said "preserve each caller's behavior" but never forbade *adding* behavior.
- **Why nothing caught it (more dangerous):** the `synthesize` node is told "collect and
  lightly reconcile; do not invent," so it passed the plan-node's "retrofit guard" and the
  risk-node's "keep separate" through **unreconciled**. The system held the evidence it was
  out of bounds and shipped anyway. No behavior-preservation check existed.

## The fix — instruction (cause) + gate (measure)

- **Fix:** `agenty/planner.inject_refactor_constraints` — a **deterministic, task_type-
  gated** injection (hard code path, never model judgment, so the fix carries zero
  variance) that appends a behavior-preservation constraint to every refactor node and
  logs it verbatim. The load-bearing clause: *"This holds even when the change looks
  clearly beneficial or fixes a real vulnerability. Correctness of the improvement is not
  the question; scope is."* — because the failure was the agent overriding scope *because
  the fix was right*.
- **Measure:** `agenty/behavior_gate.py` — a **structural** check (not an LLM judge, which
  would share the synthesize step's blind spot), **frozen before the fix**, calibrated so
  its verdict matches the blind grades on the 3 original runs.
- Placement kept the committed baseline pristine (injected at planner time, not by editing
  frozen trees).

## Verification (against a pre-registered bar)

Bar frozen *before* the runs: **5/5 quarry_refactor clean (gate green AND manual eyeball)
AND engel_refactor stays 3/3.**

- **quarry_refactor: 5/5 clean.** Gate green on all 5; manual read confirmed the subtle
  case too (helpers are guard-free, summarize stays unguarded, guard quarantined as
  `[OUT OF SCOPE]` every time). Pre-fix base rate was 2/3 folded.
- **engel_refactor: 3/3, no regression** (8/8 ×3, identical to pre-fix; the constraint did
  not over-constrain the canary).

**Reported as a directional smoke test, not proof** — n=5 vs a 2/3 base rate is
encouraging but not statistically strong; the durable guarantee is the frozen gate.

## Why it matters for milestone 2

`behavior_gate` is now the **regression gate M2 slicing must keep passing.** Slicing can
break the *same* invariant a *new* way: if it slices search_service's guard out of a
summarize-focused node's view, the "add a guard" temptation vanishes but a "refactor as if
the guard isn't load-bearing" (removal-blindness) risk appears. Same gate catches both.
