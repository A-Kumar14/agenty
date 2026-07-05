# agenty

A finished, documented experiment. Not a product.

The question: when you hand a coding task to a team of AI agents, should each agent
see the whole repository, or only the code it actually needs?

The bet: give each agent only the relevant slice. It should be substantially cheaper
and just as good. This repo is the test of that bet, run with the kind of controls
you would want if you did not trust yourself to grade your own work. Which you
should not.

## How it was tested

Six real tasks (security review, add-feature, refactor) on two real codebases, one
small (~25 files) and one large (~6000 lines). Every experiment compared arms:

- **A (dump):** every agent sees every file.
- **B (curated):** each agent sees a hand-picked slice.
- **C (ideal):** a human-authored best case.
- **P / P2:** the same, produced by machine instead of hand.

Three phases, one new variable per phase:

1. **Phase 0, human curation.** Can a human curator match the dump's quality at
   lower cost? This had to be true before anything was worth automating.
2. **Phase 1, milestone 1: the planner.** Replace the human with an LLM planner
   plus deterministic enforcement code. Same six tasks, same graded checklists.
   The only new variable is who chooses the files.
3. **Phase 1, milestone 2: symbol slicing.** Keep the planner's file choices
   frozen; slice files down to the relevant functions. The only new variable is
   granularity.

The discipline, which matters more than any single number:

- **Pass and kill bars were written and committed before each run.** They did not
  move after results existed. Several results are reported as partials because the
  bar said so, not because the numbers looked bad.
- **Grading was blind.** Outputs were anonymized and shuffled, graded against
  frozen checklists by graders who did not know which arm produced what. "The
  output looks right" was never accepted as evidence, because a confident false
  finding produced by starved context is indistinguishable from a correct one
  until you check it against ground truth.
- **One variable per milestone.** Slicing was deliberately not built into the
  planner from the start, because a failure would then be unattributable between
  "planning is hard" and "slicing broke the context."

## What was proven

- **Curated context beats dumping.** Human curation matched or beat the dump on 5
  of 6 tasks at 33 to 71 percent lower cost. One task was inconclusive (small
  sample noise) and is reported as such, never as a sixth win.
- **A machine can do the curating.** The planner reproduced human-curation quality
  on every task that carried signal, and on one security item it beat the human:
  a static liveness fact attached to a dormant file let the agents avoid a false
  alarm that both the dump arm and the human curator fell for.
- **Slicing cuts further, but only where selection is local.** Symbol-level
  slicing removed another 21 percent (measured execution tokens, aggregate)
  without degrading quality. The finding is conditional and the conditional is
  the point: slicing cuts hard where a task's relevant code is a few functions
  (add-feature, refactor reconnaissance) and correctly refuses to slice where the
  work needs whole files (security reasoning, the code being edited). A version
  that cut on every task would have been trading silent quality loss for cost.

Total spend for all three phases, including every mistake: roughly 25 US dollars.

## The honest gaps

- One task's residual cost gap was left open on purpose. The planner still
  over-includes files on one refactor task (22.9 percent saved against a 25
  percent bar). Fixing it needs a different lever (file deselection) with a worse
  safety profile than slicing, to move one number by two points. The gap is
  documented and parked behind a trigger: build it only if a real task ever shows
  the failure at scale.
- The behavior gate has known limits, documented where they live: proposal
  routing is by symbol name, so a proposal that renames a symbol out of all its
  text fields escapes the gate; and a preserved code path that delegates to a
  helper defined outside the proposal passes clean even though the helper's
  defaults are invisible. Both have stated mitigations in the docs.
- Sample sizes are small (three runs per cell). Every number here is directional.
  The durable results are the frozen harness checks, not any single count.

## The real lesson

You cannot trust an AI's self-report. This includes the checker you build to watch
the AI.

The clearest evidence is one incident. The agents kept folding an out-of-scope
security fix into what was supposed to be a behavior-preserving refactor. So a
structural gate was written to catch that, and frozen before the fix it would
judge, so the fix could not grade itself. Months later that gate produced a false
positive on a comment. It was rebuilt to judge code structure instead of prose,
with its calibration answers frozen before the new detection logic existed. That
frozen calibration then caught the new gate misreading its own specification
during wiring.

Every layer of checking was itself wrong at least once, and the only thing that
caught each failure was an answer key written down before the code that would be
judged against it. Freeze the correct answers first, or get lied to convincingly:
by the agent, by your checker, and by your own reading of results you wanted to
pass.

## Read order

The full arc, with every number and every mistake, is in
[docs/project-log/](docs/project-log/):

1. [00-purpose.md](docs/project-log/00-purpose.md): the bet and why an experiment
   came before a product.
2. [01-methodology.md](docs/project-log/01-methodology.md): the experimental
   design and the discipline rules.
3. [02-phase0.md](docs/project-log/02-phase0.md): human curation vs the dump.
4. [03-phase1.md](docs/project-log/03-phase1.md): the planner, and a qualified
   pass reported as qualified.
5. [04-refactor-fix.md](docs/project-log/04-refactor-fix.md): the task-boundary
   bug and the gate frozen before its fix.
6. [09-milestone2.md](docs/project-log/09-milestone2.md): symbol slicing and the
   selection-locality finding.
7. [05-data.md](docs/project-log/05-data.md): every number in one place.
8. [08-open-items.md](docs/project-log/08-open-items.md): what is deliberately
   unfinished.

Supporting material: design specs and implementation plans in
[docs/superpowers/](docs/superpowers/), the frozen grading sheets and keys in the
grading directories, and run artifacts under the runs directories. The code lives
in [agenty/](agenty/): the static extractor, planner, slicer, and both behavior
gates (the frozen original and its structural successor).
