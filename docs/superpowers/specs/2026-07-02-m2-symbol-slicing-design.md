# Milestone 2 design — symbol-level slicing

Approved 2026-07-02, pre-build. Companion to `docs/superpowers/phase1/00-carryover.md`
(baseline + discipline) and `01-design-decisions.md` (D1–D3). Numbers referenced are in
`docs/project-log/05-data.md`.

## Problem

Milestone-1 planner (arm P) reproduced hand-B's *quality* but over-scopes on *cost*:
saves 13–54% vs dump-A where hand-B saved 33–71%. engel_addfeature and engel_refactor
failed the 25%-cheaper bar outright (13% each) with quality tied — lost on cost alone.
The over-scope is whole files where the relevant functions would do. M2 gives a node
the relevant symbols of a file instead of the whole file, without dropping the quality
M1 proved.

## The one new variable, and how it stays the only one

M1 planned each task **once** (`tree_p.json`) and executed it 3×. Those files are
frozen artifacts on disk. M2 consumes them as-is:

- Slicer = a new stage `tree_p.json → tree_p2.json`. Same format; it only fills the
  existing `FileRef.symbols` field (`agenty/models.py`, "empty = whole file").
- File sets are byte-identical to what M1 measured. Node topology, descriptions,
  constraints, liveness annotations, D1 decisions: untouched.
- `symbols == []` reproduces the M1 bundle exactly (whole-file read path unchanged).

Any cost or quality delta between P2 and M1-P is therefore attributable to granularity
alone. "Slicing integrated into a fresh planner run" is deliberately out of scope —
first entry in `docs/future/README.md`.

## Architecture

New module `agenty/slicer.py`, three stages. New arm label **P2** in `experiment.py`
(`tree_name="tree_p2.json"`), identical run machinery, persisted like any arm.

### Stage 1 — symbol selection (LLM judges)

Per node, one LLM pass. Input: node description + constraints + each scoped file's
skeleton (`file_skeleton`: signatures, docstrings, decorators — no bodies). Output per
file:

```
{ path, mode: "whole" | "slice", symbols: [...], edit_target: bool, reason }
```

Blindness rules unchanged: reads only tree_p.json / meta.json / repo. Never ground
truth, checklists, grades. Token cost accumulates into `planner_usage` — reported
separately, never mixed into the execution cost Rule A compares.

### Stage 2 — code enforcement (`enforce_slices`: pure, deterministic, LLM-free)

**Dependency closure — correctness of the cut.** Within-file AST reference graph:
a selected symbol's body references sibling top-level names → those symbols' bodies are
kept too, transitively. `self.method()` calls resolve to sibling methods (selection
granularity: top-level functions, classes, and class methods; class header/docstring
always kept). Module-level imports, constants, and assigns are **always kept whole** —
cheap and load-bearing. References the AST can't resolve (getattr, dynamic dispatch)
degrade gracefully under the elide rendering: the target stays visible as a signature,
never a hole. Cross-file closure is unnecessary: the file set is frozen from M1, so a
missing file is an M1-baseline property, not a slicing regression.

**Whole-file fallback triggers** — each fires deterministically and is logged with
which trigger and why (same observability bar as D1: prove no silent degradation):

| # | trigger | constant |
|---|---|---|
| 1 | file below size floor | `SLICE_MIN_FILE_TOKENS = 1500` (guess; validate) |
| 2 | kept-fraction after closure too high — logic too entangled to cut | `SLICE_KEEP_FRACTION = 0.7` (guess; validate) |
| 3 | symbol pass returned empty / unparseable for the file | — |
| 4 | `edit_target=true` on a refactor task | task_type-gated, deterministic |
| 5 | file is D1 usage-context (reason carries the D1 marker) | — |
| 6 | AST parse failure anywhere | — |

Trigger 4 (approved fork): **edit-target whole, support sliced.** The agent never
refactors code whose body it can't fully see; savings still land because
engel_refactor's over-scope was extra support files (P 41.7K vs B 29.3K, both
whole-file), not the target file. When the symbol pass is unsure, code defaults to
whole — the fail-safe direction.

Trigger 5 is load-bearing for §2: D1 usage-context files were pulled in precisely so
exculpatory wiring (the commented-out twilio import) is visible. Slicing one could
elide that evidence and silently reopen the engel_security false-alarm mechanism. They
stay whole; they are <3K by the widen-branch construction anyway.

Liveness annotations in `reason` fields pass through verbatim.

### Stage 3 — rendering (elide-bodies; approved fork)

A sliced file is rendered as the **whole file with unselected function/method bodies
elided**, not as extracted fragments:

- Kept symbols: full bodies, **verbatim source text**. Implementation is text splicing
  by AST line ranges, NOT `ast.unparse` — unparse drops comments, and comment-borne
  evidence ("Auth disabled — kept on disk") is exactly the class we cannot lose.
- Elided bodies: `...  # [body elided — code exists and runs]`.
- Imports, module-level constants/assigns, class headers, signatures, decorators
  (verbatim, with args), docstrings: always present.
- File header note: this file is sliced; elided bodies exist and run; if an elided
  body seems load-bearing for your task, say so rather than assume its contents.
  (The removal-blindness analog of the liveness annotation: the fact travels WITH the
  file to the executor.)

Rendering happens at bundle time in `assemble_bundle` (`agenty/bundle.py` — the hook
the "symbol-level slicing deferred" comment reserves): `symbols` non-empty → render
slice; empty → whole-file read, byte-identical to M1.

**Slice-linter** (deterministic, pre-run): every rendered slice must `ast.parse`;
every selected+closure symbol's body must be present; imports/module-level intact.
Lint failure → whole-file fallback, logged. A broken slice can never ship.

## Removal-blindness — defense in depth

Slicing's new failure direction: eliding a guard/dependency from a node's view makes
it act as if that code isn't load-bearing. Defenses, in order of strength:

1. **Structural (elide form):** nothing becomes invisible. A guard keeps its
   signature, decorator, and docstring; its call sites sit inside kept bodies. A missed
   closure edge degrades to "signature visible", never "context hole".
2. **Deterministic exemptions:** refactor edit-targets whole (trigger 4); D1
   usage-context whole (trigger 5).
3. **Executor-facing header:** the elision fact is stated to the agent, not assumed.
4. **`behavior_gate` frozen and unchanged**, run on all refactor cells — plus manual
   eyeball per its own calibration caveat (markers calibrated on M1 runs; fresh
   phrasings can false-negative).

## Measurement — pre-registered P2 bar (FROZEN before the first run)

18 cells (6 tasks × 3 runs), same frozen keys, same blind-grading protocol, Rule A.
Baseline = M1-P medians/bands (05-data.md). Est. spend ~$3–4 execution + symbol-pass
overhead (reported separately).

**PASS requires all of:**

1. **Cost (targeted flip; approved fork):** engel_addfeature and engel_refactor reach
   ≥25% below A (median tokens). No task's P2 median exceeds its M1-P median by >5%
   (noise allowance). Portfolio Rule A (P2 vs A) is recomputed and *reported*, not
   gated.
2. **Quality hold:** per task, P2's band sits no more than 1 checklist item below
   M1-P's band. Criticals (engel_security item 1, quarry_security item 1) caught 3/3.
   engel_security **item 6 ≥ 2/3** — the liveness-mechanism win must survive slicing.
3. **Gate:** behavior_gate green on all refactor cells, with manual-eyeball agreement.

**KILL (any one):** an evidentiary task lands >1 item below its M1-P band; a critical
missed in ≥2/3 runs; a behavior_gate red traceable to slicing; aggregate token cut
(sum of per-task P2 medians vs sum of per-task M1-P medians) under 10% — mechanism not
worth its complexity; park it, report honestly.

Standing discipline, unrelaxed: frozen keys and baselines don't move after grading;
blind grading only — "the output looks right" is never evidence; quarry_refactor stays
non-evidentiary; n=3 numbers are directional, not proof; partials reported as partials.

## Tests (written before build; `enforce_slices` + renderer are LLM-free)

- Closure: transitive within-file references; `self.method` resolution; constants and
  module-level always kept.
- Every fallback trigger fires on a fixture and is logged (1–6).
- Renderer: output parses; kept bodies verbatim incl. comments; elision markers
  present; header note present.
- **Removal-blindness structural test:** a guard-shaped function elided ⇒ its
  signature + decorator still present in the render.
- D1 usage-context exemption honored end-to-end.
- Liveness `reason` annotations pass through verbatim.
- `symbols=[]` ⇒ bundle byte-identical to the M1 path (the confound-isolation
  invariant, as a test).

## Out of scope (recorded in docs/future/README.md)

Fresh-plan integration of slicing; xctx ~3K threshold validation; item-9 severity
precision; tuning `SLICE_MIN_FILE_TOKENS` / `SLICE_KEEP_FRACTION`; topology
generation.
