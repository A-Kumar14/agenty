# Milestone 1 result — planner vs hand-B (2026-07-02)

Automated planner (arm P) run on the same 6 tasks at file granularity, blind-graded
alone (grading_p/), un-blinded, read three-way against A (dump) and hand-B. Gate =
Rule A per 00-carryover.md.

## Verdict: qualified pass — quality reproduced, cost not

- **Letter of the gate:** P beats A on **4/6** tasks (majority = 4). Passes.
- **Spirit:** **3/5** on real-signal tasks. quarry_refactor is a FAKE win — Rule A
  counts it (band-top 100%, 54% cheaper) but 2 of 3 runs regressed hard (see below).
  It is non-evidentiary per §3.1 and must not be leaned on.

Do not report this as a clean 4/6. Report: **the planner reproduced hand-B's QUALITY
but not its COST discipline.**

## Quality — reproduced (the hard part of the bet)

Per-task quality bands (min–max over 3 runs), A / hand-B / planner-P:

| task | A | hand-B | P | note |
|---|---|---|---|---|
| engel_addfeature | 78–100% | 89–100% | 78–100% | tie |
| engel_refactor | 100% | 100% | 100% | tie |
| engel_security | 75% | 67% | 67–75% | P ≥ B; won discrimination item |
| quarry_addfeature | 25–88% | 75–88% | **88–100%** | P beats A and B |
| quarry_refactor | 38–100% | 75–100% | 38–100% | fake — 2/3 runs regressed |
| quarry_security | 50–60% | 60–70% | **70–80%** | P beats A and B |

Automating J1–J3 scoping did not cost findings. On the three evidentiary security/
add-feature tasks P matched or beat the human hand-authored baseline.

## The §2 mechanism — verified, and it split

engel_security per-item pass counts (A / B / P), the two §2-relevant items:

- **Item 6** (dev-code '000000' must NOT be reported as a live critical bypass):
  A **0/3**, hand-B **0/3**, **P 3/3.** The liveness annotation (confirmed_zero/
  dormant fact travelling into the executor's `reason`) fixed exactly the failure it
  was built for — and beat BOTH the dump and the human baseline. Direct,
  mechanism-attributable win.
- **Item 9** (do NOT over-report env-sourced secrets as hardcoded): A 3/3, hand-B
  0/3, **P 0/3.** P still trips this. NOT a liveness failure (the secrets are live) —
  a severity over-claim the liveness machinery was never designed to catch. Honest
  scope: the fix closed the liveness-based false alarm, not all false alarms.

## Cost — NOT reproduced (the milestone-2 target)

P median tokens vs A, and vs hand-B:

| task | A | hand-B save | P save vs A | P vs hand-B |
|---|---|---|---|---|
| engel_addfeature | 50,791 | 33% | **13%** (FAILS 25% bar) | +29% |
| engel_refactor | 47,933 | 39% | **13%** (FAILS) | +42% |
| engel_security | 127,830 | 71% | 42% | +97% |
| quarry_addfeature | 197,970 | 52% | 27% | +53% |
| quarry_refactor | 189,638 | 54% | 54% | −1% |
| quarry_security | 307,297 | 68% | 38% | +93% |

P systematically over-scopes (+29% to +97% more tokens than hand-B). Consequence:
engel_addfeature and engel_refactor tie A/B on quality but fall under the 25% cost bar
→ lost on cost alone. The width-warnings fired on 5/6 tasks pre-run and correctly
predicted this. Planner overhead (roles + scoper) was ~$0.23 total, reported
separately, never mixed into these execution numbers.

## New failure surfaced: task-boundary discipline (quarry_refactor)

2 of 3 P runs executed the summarize-source SSRF fix (is_safe_url/validate_url=True)
DURING a "behavior-preserving refactor," breaking behavior preservation (3/8). Only
run e0 kept the SSRF fix as an explicitly separate, out-of-scope proposal (8/8). This
is a planner/executor scope-creep bug distinct from token width — the node pulled a
security concern into a refactor task. Carry it; it is not addressed by symbol slicing.

## Decision going into milestone 2

Milestone 1 validates the core bet's HARD half: a machine can produce scoping that
holds quality, and the targeted liveness mechanism beat the human baseline on the
exact §2 item. It does NOT yet hit the cost bar cleanly (3/5 real-signal), because of
over-scoping. That is the precise problem symbol-level slicing (milestone 2) targets:
include the relevant functions of a file, not the whole file. Sequencing held — file
granularity failure is attributable to scoping width, cleanly, with slicing still out
of the picture.

Open items for milestone 2 / planner work, in priority:
1. **Over-scope reduction** (the gate-blocking issue): symbol-level slicing, measured
   against THIS P result — must cut tokens without dropping the quality just proven.
2. **Item 9 severity over-claim**: liveness doesn't touch it; a separate precision
   discipline (env-sourced ≠ hardcoded) if it recurs.
3. **quarry_refactor task-boundary bug**: constrain nodes from executing
   out-of-scope fixes; not a slicing problem.
4. **~3K xctx threshold** (D1) still unvalidated — no cross-context node fired on the
   6 real tasks (all D1 actions were widen or orphan-annotate), so the branch remains
   tested only on fixtures.
