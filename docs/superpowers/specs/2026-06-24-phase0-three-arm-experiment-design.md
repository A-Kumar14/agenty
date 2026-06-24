# Phase 0 Three-Arm Experiment — Design

Date: 2026-06-24
Status: approved, pre-implementation
Parent: `plan.md` (Phase 0, the experiment) · builds on the vertical slice (`docs/superpowers/specs/2026-06-23-phase0-vertical-slice-design.md`)

## Purpose

Run the experiment that decides whether the product is real. The slice proved the
plumbing (Arm B runs end-to-end, the no-raw-transcript invariant holds in code).
This experiment tests the **thesis**: a subagent given scoped, curated context
produces better output for fewer tokens than the same subagent handed the raw
upstream output plus whole relevant files.

The deliverable is a **go/no-go verdict** read against a decision rule written
before any run, so the experiment can actually fail.

## The thesis claim and the decision rule (Rule A: cost at equal quality)

Curation's bet is that it **net-saves tokens at no quality loss**. So the rule
compares cost at held quality.

### Quality axis (per task)
Quality = fraction of an 8–12 item binary checklist passed, **hand-graded by the
author, blind** (arm labels stripped, outputs shuffled). Per task, take the
**min–max band** of quality across the 3 runs of each arm:
- If two arms' bands **overlap**, quality is equal for that task — cost decides.
- If one arm's **entire band** sits more than **one checklist item** below
  another's entire band, that is a real quality gap.

No t-test — 3 runs does not earn one; bands are the honest read.

### Cost axis (per task)
Compare the **median** of 3 runs (cost variance is low). Log input tokens as
**two separate columns — file-input-tokens and upstream-input-tokens** — plus
output tokens. Never collapse to total input.

**Why the split is mandatory:** B's curation overhead is ~0 (edge field-selection,
no model call), so the upstream axis is a near-guaranteed B win that proves only
"field-selection is cheaper than passthrough" — already known. The thesis lives
on the **files axis**, where B's scoping risks recall. A headline "B used 40%
fewer tokens" carried entirely by upstream savings, with the files axis even, is
weak support. The verdict must be able to read the files axis on its own.

### Verdict at the portfolio, not per task
A single task is one sample of one task-shape and swings on luck. Aggregate across
the 6 tasks:
- **Go** if B is equal-quality-and-≥40%-cheaper on a **majority (≥4 of 6)** tasks,
  with **no task where B is both worse-quality and not cheaper**.
- Kill thresholds: B saving **<25%** at equal quality, or B's band **>1 item**
  below A, counts as a per-task miss.

## The three arms

All arms share the **same goal tree per task** — same nodes, same models, same
prompts. **Only the context each node receives differs.** That isolates the one
variable.

- **Arm A — dump (the baseline).** Each node receives the **whole** (non-sliced)
  files in the task's **independently-authored relevant set**, plus the **full
  `NodeOutput` of every completed dependency** (B's mechanism switched off).
  - **Independence rule (load-bearing):** A's file set is authored **before B is
    scoped**, as the honest answer to "what files would a competent engineer open
    to do this task on this repo." It is **never** derived from the union of B's
    scoped files. If A's honest set comes out smaller than B's union on a task,
    leave it — that is a real signal the task has little scoping headroom.
  - A maps to the real alternative (a reasonable engineer / a naive agent that
    dumps the plausibly-relevant set), not to "dump the entire repo" (which tests
    a claim nobody makes and rigs the result for B).

- **Arm B — mechanism, hand-filled (the product).** The author's judgment
  **confined to the typed-handoff mechanism**: per-node scoped `FileRef`s,
  whole-field edges, no cross-cutting. This is the existing slice machinery.

- **Arm C — ceiling (unconstrained ideal).** The author's **unconstrained** ideal
  context per node: any files, any upstream slice, no DAG/edge limits. C must be
  genuinely ideal context, **not a tidier B** — if C collapses into B, the ceiling
  is lost.

### Three gaps, three questions
- **A−C** — premise: can ideal curation beat dumping at all.
- **B−A** — mechanism: does the typed-handoff structure beat dumping even hand-filled.
- **C−B** — what the mechanism costs structurally vs the ideal.

### The confound, stated as a ceiling (not a caveat)
Both B and C are the **author's hand**. A B-win **cannot** separate "the mechanism
works" from "the author curates well" — the author's skill is in both arms.
Therefore:

> A green B result reads as **"the thesis survives its cheapest test, and the
> Phase-1 planner is now a *required* confirmation, not a free build."** The
> planner is the second half of the proof: the real product replaces hand-scoping
> with a machine, and there is zero evidence the machine scopes as well as the
> author until it does.

## Staged execution — premise before mechanism

1. **Stage 1 — run A + C on all 6 tasks (36 runs = 6 × 2 × 3).** Hand-grade blind.
   Read C-vs-A against Rule A.
2. **If C does not beat A on the majority → STOP. Premise dead. Never run B.**
   If ideal human context can't beat dumping, no curator ever will.
3. **If C beats A → Stage 2.** Scope all 6 B-trees **in one pass, before
   re-opening any per-task A/C result** (knowing "C generally beats A" is fine and
   realistic; tuning B against fresh per-task grades is contamination — the same
   independence discipline applied to A). Run B's 18 cells; read the full
   three-way.

### Outcomes (all able to fire)
- **O1** — C beats A, then B beats A on the majority → thesis survives its cheapest
  test; **planner confirmation required** to call it proven. Proceed to Phase 1.
- **O2** — C beats A, B does not → **mechanism dead, premise alive.** The
  typed-handoff structure's constraints are what's losing; the fix is engineering
  the curation (loosen the mechanism), not abandoning the thesis.
- **O3** — C fails to beat A → **premise dead, full stop.** B never runs.

## Task set — 3 shapes × 2 repos

Shapes (held constant across repos): **security pass, add-feature, refactor.**
Repos (the controlled variable is size/coupling):
- **Engel** — `/Users/arsshkumar/projects/engel/backend`, small (~25 files),
  ground truth cheap to author by hand.
- **Quarry** — `/Users/arsshkumar/projects/quarry`, React + FastAPI + ChromaDB,
  larger with real AI-layer↔rest coupling, frozen at v1, **known cold** by the
  author (required to author Arm C's ideal context and to hand-grade).

6 tasks = 3 shapes × 2 repos. Same shape on both repos so size is attributable,
not confounded with shape.

### Tree shape is a controlled variable, pinned per task-type

Every task's tree must have real **fan-out/fan-in (≥1 handoff edge)**. This is
load-bearing, not a nicety: an arm only differs from another arm where there is a
handoff to curate or a file-set to scope. A flat single-node task makes A, B, and
C nearly identical — it can't move any gap, and it would **pad the majority count
with a structurally non-discriminating task.** Every tree needs enough structure
that the three arms genuinely diverge.

But mandatory multi-node trees introduce a **third uncontrolled axis** if authored
freehand: the decomposition itself would vary across tasks, and a B−A gap could be
the tree shape rather than the curation. Repo size is controlled (held across the
pair) and shape is controlled (held across repos); tree structure must be pinned
the same way. So: **author one canonical tree shape per task-type, instantiate it
twice** (Engel + Quarry) with repo-specific files but **identical node/edge
structure.**
- security → the slice's shape (recon → parallel analysts → synthesize).
- add-feature → one canonical shape, authored once, reused on both repos.
- refactor → one canonical shape, authored once, reused on both repos.

Without this, "3 shapes × 2 repos" silently degrades into "6 bespoke trees" and
the factorial cleanliness leaks out through tree authoring.

**Quarry gate (first action of the task-authoring step):** size one real task on
Quarry and measure the dump arm's actual context. If a typical task pulls only
4–5 clean files, Quarry isn't buying the size contrast.

**Bounded fallback if the gate fails.** Quarry was chosen *because* it's the one
large repo the author knows cold, so a gate failure likely means no ready
alternative — and an open-ended repo hunt is exactly the timebox-blowing risk
avoided everywhere else. So the fallback is fixed in advance, not discovered
mid-experiment: **run the experiment Engel-only and explicitly downgrade the
verdict's external validity to "holds on small repos; size-generalization
untested."** A small-repo result is still a real go/no-go under the staged kill
structure, just with a stated ceiling on generality. Do **not** slip the timebox
to hunt for a repo. (A brief look for an obviously-coupled repo the author already
knows is fine; an open search is not.)

**Why size matters / why Engel-only would be invalid:** curation's benefit scales
with the context-to-relevant ratio. Engel at ~25 files barely handicaps the dump
arm, so Engel-only is biased toward a **false kill**. The size contrast is the
floor for a valid result.

## Per-task experiment inputs (authored data, one folder per task)

Each task folder holds **six** authored artifacts. Five existed implicitly in the
slice; the sixth (ground-truth key) is new and load-bearing.

1. **Shared goal tree** — the DAG for the task, an instance of its task-type's
   **canonical shape** (see "Tree shape is a controlled variable"): identical
   node/edge structure to the same shape on the other repo, repo-specific files.
   Real fan-out/fan-in required. (The slice's `engel_security.json` is the
   security shape's Engel instance.)
2. **Arm A relevant-file set** — authored independently, before B (see Arm A rule).
3. **Arm C ideal per-node context** — unconstrained ideal.
4. **Arm B scoped tree** — per-node `FileRef`s + whole-field edges (Stage 2 only;
   authored in one pass before re-reading A/C grades).
5. **Quality checklist** — 8–12 binary items, authored **before any run**.
6. **Ground-truth key** — the actual correct answer set for the task (e.g. the
   real vulnerabilities present), authored **before the checklist**.
   - Rule A's quality axis silently depends on this: grading "did the output find
     the hardcoded key in `config.py`" requires knowing the key is there. Without
     a ground-truth key the checklist scores all arms against the author's blind
     spots, not correctness — fatal on **recall**, the axis the thesis is most at
     risk on.
   - For Engel the key can be authored by hand (small, known). For Quarry, where
     completeness can't be guaranteed, **say so explicitly** and treat that task's
     recall numbers as **lower-confidence** rather than pretending completeness.

## Architecture — five units

The slice provides: orchestrator, goal-tree loader, Pydantic models, run records,
B's context assembly. The experiment adds five units, each one job.

### Unit 1 — arm-parameterized context: one strategy + two loaders
`build_context(node, completed, task_inputs, repo_root, arm) -> ContextBundle`,
behind one interface so the orchestrator is unchanged and "only context differs"
holds by construction. **Crucially, this is not three parallel algorithms:**
- **B (`curated`)** is the only real *logic* — the existing edge/scoped assembly.
- **A (`dump`)** and **C (`ideal`)** are **loaders** that read the author's
  hand-authored per-task context (A's relevant-file set; C's ideal per-node
  context). They do **not** compute the context.
- **Hard-fail contract:** if a task's authored A-set or C-context is missing, the
  loader **raises** — it must **never** fall back to computing the file set. A
  machine-derived A would silently void the independence rule.

### Unit 2 — output persistence (the slice's gap)
Per run, persist the node's **full `NodeOutput`** (findings/proposals + summary)
**and** the split-token accounting (file-input, upstream-input, output), keyed by
`(task, arm, run)`, under `runs/<task>/<arm>/run<N>.json`. The slice logged
accounting only; grading is impossible without the outputs.

### Unit 3 — per-task input loading + validation
Load a task folder's six artifacts; validate the tree, checklist (8–12 items),
and presence of A-set / C-context / ground-truth key for the arms being run.
Missing required input for a requested arm is a hard error (see Unit 1).

### Unit 4 — run harness
Iterate `(task × arm × run)`, call the orchestrator with the arm's strategy,
persist outputs + accounting. **Resumable** (skip completed cells) so staging is
just `--arms A,C` now and `--arms B` later. Units 1–4 are arm-agnostic; Stage 2
reuses them untouched.

### Unit 5 — grading export + Stage-1 gate reader (analysis deferred)
- **Grading export:** per task, emit the arm-anonymized, shuffled node outputs
  alongside the checklist, with a hidden arm key. Author fills pass/fail; a
  re-join restores arm labels.
- **Stage-1 gate reader only:** compute exactly the **C-vs-A gate** — per-task
  quality bands, cost medians (file/upstream split), and whether C clears A on the
  majority. That is the only number Stage 1 needs.
- **Deferred to Stage 2:** the full three-gap portfolio analysis and O1/O2/O3
  selection. Writing it now would encode assumptions about B's data that won't
  exist until Stage 2 and would likely be rewritten against real grade
  distributions. Build it then, against real data.

## Output schemas per task type

Each task **type** declares its `NodeOutput` schema; all three arms of a task use
the same schema, so the comparison holds.
- **security** — reuse the slice's `NodeOutput` (`findings: list[Finding]`,
  `summary`), `Finding` = id/title/severity/location/evidence/proposed_fix.
- **add-feature / refactor** — a proposal-shaped schema, e.g. `ProposalOutput`
  (`proposals: list[Proposal]`, `summary`), `Proposal` =
  id/title/target/rationale/sketch. Findings-only discipline holds: the repo is
  never mutated; the agent emits a structured proposal, kept re-runnable and
  gradeable.
The checklist for a task grades against the items its output schema produces.

## Scope of the first spec/plan

**Build units 1–4 fully** (arm-agnostic; B's assembler already exists, so all
three strategies are cheap), **and Unit 5's export + the C-vs-A gate reader only.**
Then **execute Stage 1**: author the six inputs for the 6 tasks (running the
Quarry gate first), run the 36 A+C cells, grade blind, read the C-vs-A gate
against Rule A. The first build ends at the cheapest kill point.

**Stage 2 — conditional continuation, fires only if the gate passes.** Known small
delta: author the 6 B-trees in one pass (before re-reading A/C grades), run the 18
B-cells, extend the gate reader to the three-gap portfolio verdict and O1/O2/O3
selection.

## Out of scope / non-goals

- The planner, interview mode, gates, UI, database, concurrency, repo mutation.
- An LLM judge for the deciding run — adds unvalidated variance and a length-bias
  toward the dump arm; hand-grading is the cleanest signal for ~6 tasks.
- The full three-gap analysis (Stage 2, against real data).
- A third repo (correct in principle, blows the one-week box).

## Confounds and watch-items

- **B and C are both the author** — a B-win is bounded by the author's curation
  skill; the planner is the required confirmation (see ceiling above).
- **Ground-truth completeness on Quarry** — flag low-confidence recall where the
  key can't be guaranteed complete.
- **Synthesize inflation — a quality-validity precondition, not a passive check.**
  Slice run f4db3303: synthesize (haiku) emitted 3928 output tokens vs 4365 input,
  for a "collect + light merge, no new findings" job. The hazard is **arm-correlated**:
  A passes full upstream `NodeOutput` while B/C pass less, so synthesize is fed
  different amounts per arm — if it invents findings, the inflation plausibly
  varies *with the arm*, turning a merge bug into a fake quality signal that
  correlates with the thing under test. Therefore, on any tree with a synthesize
  node, **`len(synthesize.findings) == sum(upstream nodes' findings)` is a
  precondition for trusting that task's quality grades.** If synthesize inflates on
  a task, **that task's quality axis is invalid until the merge is fixed** — do not
  grade or score it.
- **Quarry sizing gate** — if a typical Quarry task pulls only 4–5 clean files,
  the size contrast is absent and the second repo is wasted; look further.
