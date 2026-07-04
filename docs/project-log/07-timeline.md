# 07 — Timeline

Chronological log of what happened, keyed to the work (dates from the sessions; git
history on branch `phase0-slice` is the fine-grained record).

## Phase 0 — the experiment (through 2026-06-27)

1. **Vertical slice + harness.** Built the goal-tree runner, models, structured-output
   node runner, persistence, token split, gate math. 54 deterministic tests.
2. **Task authoring.** 6 task folders, each an exhaustive-read frozen answer key +
   checklist. Quarry sizing gate certified 3 scraper-scoped tasks (`complete:false`).
   `tasks/DECISIONS.md` froze the weighting / critical-flag / precision-conservatism /
   B-independence rules.
3. **Stage 1 run (A + C).** 36 cells, ~$11.51. A batch of transient structured-output
   400s diagnosed and fixed with retry+backoff (`9c7ad97`); all re-run clean.
4. **Blind grading + parser.** Human graded the 6 A+C sheets; grade parser hardened to
   read both `1:[x]` and `1:x` forms and a token-swallow bug fixed (`f9606fb`).
5. **Stage 1 gate:** C beats A **5/6 clean + 1 inconclusive**. Premise alive.
6. **Stage 2 (arm B).** Hand-authored B scoping by file-role rule, blind to per-item
   grades (`c12880d`). 18 B cells. Blind-graded. **B ≈ C**; beats A 5/6. §2 blemish on
   engel_security diagnosed (starved scope → false alarm).
7. **Verdict:** both gates passed → proceed to Phase 1.

## Phase 1 — the planner (2026-06-27 → 2026-07-02)

8. **Carryover spec** (`1612bfd`→`e0ecac0`): hand-B rule written down (mechanical R1–R6
   vs judgment J1–J3), §2 diagnosis, inline numeric gate + hand-B target table, honest
   "4 usable tasks not 6" caveat.
9. **Design decisions D1–D3** (`2da2f56`→`d849ba6`): J3 size-split escape hatch; hybrid
   static-graph-then-LLM role assignment; tri-state caller-status enum required in the
   type; extractor-first build order.
10. **D3 extractor** (`8444a64`) + truth fixes from first live coverage run (`e0dd3ed`:
    ancestor-init edges, pytest-convention as dynamic).
11. **D2 role pass** (`ba92327`): LLM roles grounded on graph+skeleton, liveness
    code-derived, PACKAGE_INIT + OTHER escape valve. Live smoke 10/10 on both repos.
12. **The planner** (`13391f1`, `ff28d80`): LLM scoper + code-enforced R3/D1/J2 +
    liveness-to-executor annotation. Shared `llmcall.py` extracted (`f956500`).
13. **Milestone-1 run.** 18 P cells, blind-graded. **Qualified pass**: quality reproduced
    (P matches/beats hand-B), cost over-scoped (fails 25% bar on 2 tasks). §2 mechanism
    verified split (item 6 P 3/3 beats human; item 9 still fails). Result doc `2a9718c`.
14. **Refactor task-boundary bug** (2026-07-02): reproduced (mirror-image — ADDS a guard,
    not drops), root cause both halves. Froze `behavior_gate` BEFORE fixing (`0b6d63a`),
    deterministic task_type-gated fix + pre-registered bar (`9fdadb5`). Verification
    **passes**: quarry 5/5, engel 3/3 (`f50f06a`).

15. **Milestone 2 design + build** (2026-07-02/03): spec with pre-registered bar, twice
    reviewed (`46e2ef2`→`521dc32`); TDD build with two hard gates — closure took 3 review
    rounds (inheritance/self-call/diamond, `aca1bca`→`a251a2a`), final review caught the
    P2 arm dispatch blocker (`3d7c867`).
16. **M2 sampling gate** (2026-07-03/04): four slice-pass rounds (~$0.96) caught skeleton
    starvation (`9acb608`), lint body-import miscount (`05de4cc`), edit_target mislabel →
    goal-named backstop (`999d039`). Round 4 frozen (`484416b`).
17. **M2 execution + verdict** (2026-07-04): pre-registration committed before spend
    (`4efe789`); 12 cells ($3.41); blind grades (`dbabec6`). **PASS**: gated task 33.7%
    below A, aggregate 21.0% execution-token cut, quality not degraded, criticals 3/3,
    gate 2/3 + 1 eyeballed false positive. Finding: slicing is a selection-locality
    lever. See [09-milestone2.md](09-milestone2.md).

## Next

18. **Open**: behavior_gate regex→structural upgrade (prereq for unattended use);
    file-deselection question — decide whether the residual gap is worth another
    milestone or the thesis is proven and done. See [08-open-items.md](08-open-items.md).
