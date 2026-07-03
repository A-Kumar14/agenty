# 03 — Phase 1: automating the scoping (the planner)

## Purpose

Phase 0 proved a *human* curating context wins. Phase 1 tests whether a **machine** can
produce that scoping automatically — the actual product mechanism. Measured against the
frozen hand-B/C baseline on the same 6 tasks (arm **P**).

## The baseline discipline

The planner is measured against the **committed hand-B trees + Stage 2 grades**, not
against a prose rule. The hand-B scoping rule was written down honestly (`00-carryover.md`)
and marked where it was *mechanical* (R1–R6: per-node scoping, whole-file granularity,
sink-gets-no-files, recon-gets-entry-surface, topic-match, stated-reason) vs *judgment*
(J1 role assignment, J2 scope width, J3 where a suspicious file goes) — because J1–J3 are
exactly what the planner has to supply by machine.

## Components built

1. **Static extractor** (`agenty/staticgraph.py`) — cheap, no-LLM AST pass: import graph,
   call sites, and a **tri-state caller status** `{confirmed_zero, unknown_dynamic,
   has_callers}`. The tri-state is the core safety mechanism: "no callers found" and
   "can't tell (dynamic dispatch)" must never collapse — a false "dead code" fact with a
   graph attached is *more* convincing and *more* dangerous than no fact. Also detects
   ancestor-package `__init__` execution and pytest-discovery convention as dynamic.
2. **Role assignment** (`agenty/roles.py`) — an LLM labels each file's topical role,
   grounded on the graph + a code *skeleton* (signatures/docstrings, no bodies). Crucially
   **liveness is derived in code from caller_status, never emitted by the LLM** — the model
   can't express an opinion that would need clamping. A `PACKAGE_INIT` role + `OTHER`
   escape valve (with mandatory rationale) round out a fixed vocabulary confirmed
   sufficient on both repos.
3. **Planner** (`agenty/planner.py`) — an LLM scoper selects files per node (grounded on
   roles + graph + skeletons), then **code enforces** the rules the LLM can't be trusted
   with: sink gets no files (R3); every non-live file scoped into a node must have its
   **usage context co-present** (the §2 fix, "D1") — widen if the usage file is small,
   else a dedicated cross-context node; a width guard vs the dump (J2); hallucinated paths
   dropped. Every decision is logged. The liveness fact is also written into the file's
   `reason` so the *executing* agent sees it (closing §2 end-to-end).

## Milestone-1 result — qualified pass

Ran arm P on all 6 tasks, blind-graded alone, read three-way vs A and hand-B.

- **Quality: reproduced.** P matched or beat hand-B on every evidentiary task —
  quarry_addfeature and quarry_security P *beat both* A and hand-B; engel_security P ≥ B.
  **Automating the scoping did not cost findings** — the hard half of the bet.
- **The §2 mechanism verified, and it split:** on engel_security **item 6** (dev-code must
  NOT be reported as a live critical bypass) — A 0/3, hand-B 0/3, **P 3/3.** The liveness
  annotation fixed exactly the failure it targeted and **beat the human baseline.** But
  **item 9** (env-sourced secrets over-claimed as hardcoded) still fails P 0/3 — a
  severity over-claim liveness doesn't address. Honest scope: it closed the liveness-based
  false alarm, not all false alarms.
- **Cost: NOT reproduced.** P systematically **over-scopes** (+29% to +97% more tokens
  than hand-B), so it saves only 13–54% vs A instead of hand-B's 33–71%. Two tasks
  (engel_addfeature, engel_refactor) tie A on quality but fall under the 25% cost bar —
  lost on cost alone. Width-warnings fired on 5/6 tasks pre-run and predicted this.
- **Letter: P beats A 4/6 (majority met). Spirit: 3/5 real-signal** (quarry_refactor is a
  fake win — a variance draw, and it surfaced a separate bug, see below).

**Reading:** the planner can scope for *quality* automatically; it hasn't yet scoped
*tightly*. Over-scoping is including whole files where part would do — exactly what
milestone 2 (symbol slicing) targets.

## The bug milestone 1 surfaced

`quarry_refactor` 2/3 runs folded an out-of-scope SSRF guard into a behavior-preserving
refactor — diagnosed and fixed as its own episode: [04-refactor-fix.md](04-refactor-fix.md).

Numbers: see [05-data.md](05-data.md).
