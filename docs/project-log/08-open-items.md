# 08 — Open items and next step

## Next step: Milestone 2 — symbol-level slicing

**The one gate-blocking problem from milestone 1: the planner over-scopes.** It saves
13–54% vs dump where hand-B saved 33–71%, because it includes *whole files* where the
relevant *functions* would do. Two tasks lost the cost bar on this alone. Symbol-level
slicing — giving a node the relevant symbols of a file, not the whole file — is the lever.

**Sequencing rationale (why this is milestone 2, not milestone 1):** doing slicing from
the start would have confounded the experiment — a failure to reproduce hand-B would be
unattributable between "planning is hard" and "slicing broke context." Milestone 1 ran at
whole-file granularity and cleanly attributed the gap to scoping *width*. Now slicing is
isolated as the single new variable.

**The correctness risk to design against:** slicing a file mid-function, or slicing out a
symbol that another symbol depends on, destroys context that was fine at whole-file
granularity. This needs real code understanding and is brainstorm-worthy, not a quick add.

**Hard constraint:** milestone 2 must keep `behavior_gate` (04) green. Slicing introduces
a *new* way to break the behavior-preservation invariant — **removal-blindness**: if it
slices a guard out of a node's view, the node may refactor as if the guard isn't
load-bearing. Same invariant, new failure direction; the frozen gate catches both.

**The measurement target:** milestone-1 P is the baseline. Milestone 2 must **cut tokens
without dropping the quality milestone 1 proved** — measured the same way (Rule A, same 6
tasks, blind grades, same frozen keys).

## Carried-forward items (lower priority)

1. **Item 9 severity over-claim** (engel_security): P still over-reports env-sourced
   secrets as hardcoded (0/3). Not a liveness failure — a separate precision discipline,
   only if it recurs.
2. **~3K xctx threshold** (D1 cross-context split) is still **fixture-only** — no
   cross-context node fired on the 6 real tasks (all D1 actions were widen or
   orphan-annotate). The threshold is a guess awaiting a real trigger to validate/tune.
3. **quarry_addfeature/P/run1 and /C/run2 inflation flags** — synthesize emitted more
   items than upstream. Lower-confidence cells; carried, not redone.
4. **quarry_refactor stays non-evidentiary** — noisy n=3 + `complete:false`. Never let it
   become a silent win; any claim on it needs more runs or a tightened key.

## Standing reminders for whoever picks this up

- The frozen keys, blind grading, and pre-registered bars are load-bearing. Do not edit a
  frozen key or baseline after seeing results.
- "The output looks right" is never evidence — only the blind grade against the frozen key
  is (a scoping failure and a reasoning failure are indistinguishable from outside).
- Report partials as partials. The Phase 0 headline is "5/6 clean, 1 inconclusive," never
  "6/6"; the milestone-1 headline is "quality reproduced, cost not," never "4/6 pass."
- n is small everywhere (3, occasionally 5). Numbers are directional, not proof; the
  durable guarantees are the frozen harness checks, not any single count.
