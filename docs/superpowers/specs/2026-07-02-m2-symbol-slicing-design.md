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

**Baseline pinned (was ambiguous):** the M1-P baseline is the *current* tree_p
artifacts' measured medians — for the two refactor tasks that is the post-fix re-plan
(`runs_fix/`: engel_refactor **36,957**, quarry_refactor 87,621), for the other four
the M1 master table (05-data.md). The pre-fix engel_refactor 41,718 is superseded; the
current tree_p.json IS the post-fix one.

**Slice-freeze protocol (n=1-on-the-slice risk, named before running):** tree_p2.json
is generated once per task and executed 3×, mirroring M1 — so the 3 runs measure
executor variance, not symbol-selection variance, and symbol selection is what drives
the cost delta. Before freezing: run Stage 1 **3× per task** (5× on engel_refactor,
the thin-margin task), record per-task total sliced file tokens and per-file kept
fractions. **Freeze the sample with the median total sliced tokens; the others exist
to measure spread only** (pre-registered now so the choice can't cherry-pick after
seeing costs). If the spread on a named task is wide enough to flip its 25% bar, the
cost result is reported as fragile regardless of which way it lands. Either way the
M2 cost number is directional on a single frozen slice sample — same caveat class as
M1's single plan sample.

The engel_refactor samples additionally log the one load-bearing symbol decision by
name: whether `build_weekly_insight` (insight_engine.py, 226 lines, zero openai refs
— the whole margin) was elided, per sample. 5/5 elided kills fragile-case (a)
empirically; 3/5 quantifies exactly how fragile the flip is. That single symbol's
behavior is more informative than the task-level token spread.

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

**Per-file logging:** every sliced file logs kept-tokens vs whole-tokens (and which
symbols survived closure). This makes the per-file overhead floor (imports + constants
+ headers + note) visible — the number that decides whether slicing an over-included
file was worth it vs deselecting it in a later milestone — and lets the pre-run
arithmetic (appendix) be checked against what actually shipped.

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

1. **Cost (targeted flip, amended in review 2026-07-02):** **engel_addfeature** reaches
   ≥25% below A (median tokens) — the one hard cost gate; the appendix shows its
   surface (7–9.4K plausible cut vs 6.1K needed) can actually carry it when the
   mechanism works. **engel_refactor is demoted to reported-directional, not gated:**
   its own pre-run arithmetic predicts frequent misses for mechanism-irrelevant
   reasons — the ~1K margin sits inside its ~2.2K run-noise span, and two of three
   fragile cases collapse the cut entirely. A gate should be hittable by a working
   mechanism; this one isn't. Its number is reported with the fragile-case analysis,
   read against pre-registered thresholds: ≥25% below A = flip achieved (upside
   surprise); 10–25% = partial, diagnostic for constant tuning; <10% cut vs its own
   baseline = slicing contributed ~nothing on this task (consistent with
   lever-mismatch: the residual over-scope is file-selection). No-regression clause:
   a task flags regression only if its P2 median exceeds that task's **worst observed
   baseline run total** (per-task empirical band — a flat 5% sits inside
   engel_refactor's own ~6% natural spread and would generate fake regression flags).
   Portfolio Rule A (P2 vs A) is recomputed and *reported*, not gated.
2. **Quality hold:** per task, P2's band sits no more than 1 checklist item below
   M1-P's band. Criticals (engel_security item 1, quarry_security item 1) caught 3/3.
   engel_security **item 6 ≥ 2/3** — the liveness-mechanism win must survive slicing.
   Reporting language pinned now: item 6 at exactly 2/3 is reported as **"degraded,
   watch"**, never rounded to "survived" — it is the evidence class (comment-borne,
   body-adjacent) slicing is most likely to quietly erode.
3. **Gate:** behavior_gate green on all refactor cells, with manual-eyeball agreement.

**Partial zone (explicit):** the gated task (engel_addfeature) landing between the
10% kill floor and the 25% pass bar (e.g. 19% below A) is a **partial** — reported as
"cut meaningfully, missed the target", diagnostic for tuning `SLICE_MIN_FILE_TOKENS` /
`SLICE_KEEP_FRACTION` in a follow-up, since those pre-committed guesses materially set
the cost outcome. It is not a kill and not smoothed into a pass. (engel_refactor's
directional thresholds are in clause 1.)

**Symbol-pass overhead:** reported separately (correct for a mechanism study) but
kept as a running cumulative tally in the results. The product number nets it against
execution savings, and a future slice-per-run design would pay it every run instead of
amortizing over 3 — separate accounting must not hide a cost that becomes real in
production.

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

## Appendix — pre-run arithmetic for the two named tasks (checked 2026-07-02)

The targeted-flip bar was challenged pre-run: does the sliceable surface plausibly
carry each named task from its current save to 25%-below-A? Checked against the
on-disk artifacts, not estimated from memory. Char-based estimates (`chars × 0.25`)
undercount measured file_input_tokens by ~15–20%, so real cuts run slightly larger
than the figures below — the error direction favors closing.

**engel_refactor** — A median 47,933; bar ≤ 35,950; baseline (post-fix) 36,957 →
**needs ≥ ~1,007 median cut.** The over-scope is three extra service files in `recon`
only (`plan`/`risk` are file-identical to hand-B). Surface:

| file (node) | est tok | status |
|---|---|---|
| routes.py (recon) | 4,101 | sliceable — goal names the 3 target endpoints; recon is not an edit node; plausible cut 1,500–2,000 |
| insight_engine.py (recon) | 3,190 | sliceable — 2 functions, the 226-line one has zero openai refs; the stated reason (scope-boundary check) needs near-skeleton depth; plausible cut ≥ 1,900 |
| sort_engine.py / vector_service.py (recon) | 837 / 882 | below `SLICE_MIN_FILE_TOKENS` → whole, zero cut |
| routes.py (plan, risk) | 4,101 ×2 | edit-target on refactor → whole, zero cut |
| config.py (all) | 351 | below floor → whole |

Plausible cut 1,900–3,900 → median ~33,000–35,050 → **26.9–31.1% below A: closes,
thinly.** Fragile cases, named now: (a) the symbol pass keeps `build_weekly_insight`
(cut collapses to ~700 → miss); (b) `SLICE_KEEP_FRACTION` fires on insight_engine →
whole → miss at 22.9%; (c) the ~1K margin is inside run-to-run output noise (post-fix
run totals span 35,970–38,197). This is why the slice-freeze protocol samples
engel_refactor 5× and logs the `build_weekly_insight` decision per sample — the flip
hinges on essentially one file's slice decision. A miss here in the fragile cases is a
**lever-mismatch partial** (the residual over-scope is file-selection, which M2
deliberately does not touch), not evidence slicing fails. **This analysis is why the
task was demoted from the pass gate to reported-directional (measurement clause 1):
the noise band is wider than the required margin, so even a perfectly working
mechanism frequently misses 25% on sampling luck.** A further tied hand, noted: the
deferred skeleton mode is exactly what insight_engine's scope-boundary-check role
calls for — engel_refactor fights M2 without the mode that would most help it,
another reason it reports directionally rather than gates.

**engel_addfeature** — A median 50,791; bar ≤ 38,093; baseline 44,234 → **needs
≥ ~6,141 median cut.** Surface: routes.py (4,101) appears in all 3 analysis nodes and
add-feature has no trigger-4 exemption → ~12.3K sliceable, task touches one endpoint
area of a many-endpoint file (plausible kept 0.4–0.6 → cut 5–7.4K); plus
insight_engine in `impact` (~2K cut). models/schemas/config/vector sit below the
floor. **Plausible cut 7–9.4K: closes with real margin.**

## Out of scope (recorded in docs/future/README.md)

Fresh-plan integration of slicing; xctx ~3K threshold validation; item-9 severity
precision; tuning `SLICE_MIN_FILE_TOKENS` / `SLICE_KEEP_FRACTION`; skeleton slice
mode (`mode: skeleton` — elide ALL bodies for scope-boundary-check files; would add
~1.2K surface on sub-floor files); topology generation.
