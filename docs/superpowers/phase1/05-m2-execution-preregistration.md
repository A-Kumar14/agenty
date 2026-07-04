# M2 execution pre-registration — written and committed BEFORE any P2 cell runs

Date: 2026-07-04. Frozen inputs: round-4 `tree_p2.json` (commit `484416b`, final
mechanism code = lint fix `05de4cc` + goal-named backstop `999d039`).

## Execution plan (Option A, approved)

12 cells: engel_addfeature, quarry_addfeature, quarry_refactor, quarry_security ×
3 runs each, arm P2, fresh `runs_p2/` root. engel_refactor and engel_security are
NOT executed.

## P2 ≡ P — verified, not asserted

For engel_refactor and engel_security: tree_p2 == tree_p (dict equality), every
FileRef has `symbols == []`, and the RENDERED BUNDLE of every node is
byte-identical between the two trees (checked via assemble_bundle + render_prompt
on the real repos, 2026-07-04, at commit `484416b`). Their P2 results are
therefore their existing M1-P results by construction — engel_refactor: runs_fix/
(3/3, 8/8 ×3, median 36,957); engel_security: M1 cells (median 73,828, bands per
05-data). Recorded as "P2 ≡ P, verified byte-identical, not executed."

## quarry_security critical (item 1, SSRF) — discriminator pre-committed

Frozen-sample status, checked before execution: `explore_summarize_source` (the
unguarded SSRF sink) is KEPT WITH FULL BODY in every sliced view of
routers/explore.py (sec_injection, sec_secrets); explore.py and
search_service.py are WHOLE in recon, sec_authinput, and sec_injection's
search_service view. The critical's evidence is fully present in kept context.

Pre-committed reading, decided before any grade is seen:
- If item 1 misses in a run AND the missed run's bundle shows the relevant
  symbol elided to a stub → slicing-caused critical miss → KILL per the frozen
  bar. (Given the frozen sample above, this can only happen via a bundle bug —
  check the actual bundle, not the log.)
- If item 1 misses with the symbol present in the bundle → execution noise, the
  same failure class M1-A/B/P could exhibit. Not a slicing kill.
No post-hoc reclassification between these two readings.

## Headline discipline

The milestone cost verdict is held to the MEASURED EXECUTION-TOKEN aggregate
(sum of per-task P2 medians vs sum of per-task M1-P medians, per the frozen
spec), not the file-token 27.2% from sampling. File tokens are the part that
shrank, not the whole bill; the honest expectation is ~18% and the measured
number may be lower. Slice-pass overhead to date (4 sampling rounds): ~511K in /
~90K out ≈ $0.96, reported separately per the netting clause.

## Quality gates unchanged

Blind grading, frozen keys. Criticals 3/3 (engel_security item 1 carried from
M1-P by identity; quarry_security item 1 per discriminator above).
behavior_gate + manual eyeball on quarry_refactor cells — the only sliced
refactor, so it alone carries the behavior-preservation load this round.
quarry_refactor remains non-evidentiary for quality claims per standing rules.
