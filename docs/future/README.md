# Future integrations & recommendations

Running list of deferred improvements. Rule: nothing here gets built until the current
phase's gate is settled — deferral is deliberate (confound isolation, sequencing), not
neglect. Add entries as they come up; date them; link the doc that deferred them.

| # | item | deferred by | why deferred |
|---|---|---|---|
| 1 | Slicing integrated into a fresh planner run (roles + scoper + slicer as one pipeline, single pass emitting files+symbols) | M2 design (2026-07-02) | M2 measures granularity in isolation on frozen M1 file sets; integration would confound attribution |
| 2 | Validate/tune the ~3K `XCTX_THRESHOLD_TOKENS` (D1 cross-context split) — still fixture-only, never fired on a real task | 08-open-items | Needs a real trigger case |
| 3 | engel_security item-9 severity over-claim (env-sourced secrets reported as hardcoded, P 0/3) | 08-open-items | Separate precision discipline, not a liveness failure; act only if it recurs |
| 4 | Tune `SLICE_MIN_FILE_TOKENS` (~1500) and `SLICE_KEEP_FRACTION` (~0.7) from M2 run data | M2 design (2026-07-02) | Guesses at design time; need P2 cells to measure against |
| 5 | Tree topology generation (planner currently fills a fixed hand-authored topology) | M1 design | Later milestone; scoping was the variable under test |
| 6 | LLM second layer on behavior_gate (structural matcher can false-negative on novel phrasings) | behavior_gate freeze (2026-07-02) | If added, prompt+rubric must be frozen before results are seen |
