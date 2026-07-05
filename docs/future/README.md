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
| 6 | behavior_gate regex → AST-structural detection. **DONE 2026-07-05** — `structural_gate.py`; regex demoted to advisory escalator; calibration 6/6 by verdict-and-reason | behavior_gate freeze (2026-07-02); M2 gate red (2026-07-04) | Shipped |
| 9 | Structural-gate routing is name-substring over proposal text; a proposal renaming the preserved symbol out of all fields escapes the gate (E_SYMBOL-shaped gap). Fix = diff proposals against the whole preserved file | structural-gate build (2026-07-05) | Take up only if a real proposal exhibits the shape |
| 10 | External-helper guard defaults invisible to the structural gate: preserved path delegating to an out-of-sketch helper passes clean even if the hidden default is truthy. Mitigation NOW: list guard-wrapping helpers as additional preserved_paths. Proper fix: rule-declared helper signatures resolved from the frozen repo | checkpoint review (2026-07-05) | Scoped follow-up; touches rule schema, must not be interleaved with frozen fixtures |
| 7 | Skeleton slice mode (`mode: skeleton` — elide all bodies) for scope-boundary-check files; bypassing the size floor would add ~1.2K surface on engel_refactor's sub-floor files | M2 review (2026-07-02) | Not needed for the M2 arithmetic to close; adds a mode mid-experiment |
| 8 | File-DEselection — **PARKED by decision 2026-07-04** (see project-log 08 item 2): gap is 2.1 points on one task; deselection lacks slicing's signature-visible safety floor; thesis proven without it. Un-park trigger: a REAL task where file-over-selection blows the cost budget materially. Do not build speculatively | M2 result + post-M2 decision (2026-07-04) | Behind explicit real-task trigger, not sequencing |
