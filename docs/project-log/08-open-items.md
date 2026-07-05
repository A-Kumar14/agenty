# 08 — Open items (updated post-M2, 2026-07-04)

Milestone 2 is done and PASSED its frozen bar — see [09-milestone2.md](09-milestone2.md).
These are the items that survive it.

## 1. behavior_gate: regex → structural — DONE (2026-07-05)

The gate produced a **false positive** on M2's quarry_refactor run1: a comment-only
documentation proposal matched the `add…ssrf guard` regex. Manual eyeball caught it —
but that is the point: a regex over natural-language proposal text will keep failing
in both directions (false positives on comments/quotes mentioning the pattern, false
negatives on behavior changes phrased outside it). This is the same failure class as
the D1 substring match already fixed once in the slicer — prose matching where
structure is needed — resurfacing in the one component standing between "slicing
elided a guard" and "we noticed."

Built as `agenty/structural_gate.py` per the spec
(`docs/superpowers/specs/2026-07-04-structural-gate-design.md`): tri-state verdicts
(pass / fail / needs_eyeball / unconfigured — can't-tell never collapses to pass),
sketch-vs-frozen-repo AST detection, tri-state truthiness resolver, the old regex
demoted to an advisory escalator (may summon a human, may never convict).
Calibration: all six real ground-truth verdicts reproduced **by verdict AND reason
code**, frozen red before any detection code; the freeze caught one real
orchestrator bug (quarantine must excuse unconditionally). Frozen regex gate
byte-untouched. Remaining honesty: `needs_eyeball` is a STOP for unattended
callers — the gate is now honest, not omniscient. Two documented limits with
dispositions in docs/future: name-substring routing (rename escapes), and
external-helper guard defaults invisible (mitigation: list guard-wrapping helpers
as preserved_paths; proper fix = rule-declared helper signatures, queued).

## 2. File-deselection: DECIDED (2026-07-04) — not built, parked behind a real-task trigger

engel_refactor is the standing evidence that the residual over-scope is
**file-selection** (extra files in recon), not within-file bulk. Decision, made
deliberately: **do not build the deselection milestone.** Reasons of record:

- The gap is one task, one bar, 2.1 points (22.9% vs 25%) — a full milestone (new
  lever, new failure modes, new sampling gate) to move one directional number.
- Deselection lacks slicing's safety floor. Elide-form degrades a bad cut to
  "signature visible"; dropping a file is binary and invisible — the entire
  removal-blindness defense would need rebuilding for a *weaker* guarantee.
- The thesis is proven on all three legs (Phase 0 human, M1 machine-quality, M2
  machine-cost-where-local). Deselection closes a gap; it proves nothing new. And
  the write-up is *stronger* with the gap left in: a deliberately-scoped-out
  limitation is evidence of understanding the envelope, not a hole.

**Un-park trigger, pre-committed:** a *real* task (not the frozen test set) where
file-over-selection blows the cost budget materially — not by ~2 points. Until that
exists, the lever stays parked. Do not build it speculatively.

## Carried items (unchanged)

3. **engel_security item 9 / quarry_security item 10 over-claim class:** env-sourced
   secrets over-reported as exposed (P2's quarry_security e1 showed the same shape —
   1 run). A precision discipline, not a liveness/slicing failure. Act only if it
   recurs beyond single-run noise.
4. **~3K xctx threshold still fixture-only** — no cross-context node has fired on a
   real task through M2 (the frozen trees contain zero D1 files). Still a guess
   awaiting a real trigger.
5. **quarry_refactor stays non-evidentiary for quality** — M2's 100% band is
   corroborating color, not evidence; the standing rule holds.
6. **quarry_addfeature/C/run2 and /P/run1 inflation flags** — carried, not redone.

## Standing reminders

Frozen keys, blind grading, pre-registered bars: unchanged and load-bearing. Report
partials as partials — the M2 headline is the *conditional* finding (cuts where
selection is local, refuses where it isn't; quality not degraded), never a bare
"saves 21%". Band rises are grader-variance range, not slicing-caused improvement —
do not cite M2 as evidence that less context improves output. n is small everywhere;
numbers are directional; the durable guarantees are the frozen harness checks.
