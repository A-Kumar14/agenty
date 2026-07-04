# 09 — Phase 1 Milestone 2: symbol-level slicing

Ran 2026-07-03/04. Spec: `docs/superpowers/specs/2026-07-02-m2-symbol-slicing-design.md`
(bar frozen pre-run, twice reviewed). Pre-registration of the execution round:
`docs/superpowers/phase1/05-m2-execution-preregistration.md` (committed before any cell).

## The finding (the headline — the conditional IS the result)

**Slicing is a selection-locality lever, not a general cost lever.** It cuts hard where
a task's relevant code is localized to a few symbols (addfeature ~24–42%, refactor
recon ~16%) and correctly *refuses* where reasoning needs whole files (security
entanglement, refactor edit sites). The refusal is a feature: the fallback triggers
declining to slice whole-file-reasoning tasks is the mechanism being honest about its
envelope — a variant that cut 25% on every task would be *more* suspect, because it
would be trading silent quality loss for cost on tasks that need full context.

Aggregate: **21.0% measured execution-token cut** vs M1-P (455,948 vs 577,427; the
27.2% file-token figure from sampling is the part that shrank, not the whole bill —
the execution number is the honest one). Quality **did not degrade** anywhere.

## Verdict vs the frozen bar — PASS, no clause moved

1. **Cost (targeted flip):** engel_addfeature median 33,690 = **33.7% below A**
   (bar 25%). No task regressed vs its baseline's worst run. engel_refactor
   (reported-directional per the amended bar): 0% cut = slicing contributed nothing —
   the pre-registered lever-mismatch reading, see below. Portfolio Rule A (reported,
   not gated): P2 beats A **5/6** (M1 was 4/6; engel_refactor still loses on cost).
2. **Quality hold:** bands held or rose — engel_addfeature 100% (M1-P 78–100%),
   quarry_addfeature 100% (88–100%), quarry_security 80–90% (70–80%). Criticals 3/3
   on all four executed tasks; carried tasks keep M1 grades by verified identity.
   **The band rises are NOT claimed as slicing-caused improvement** — slicing removes
   context, and removing context does not make an executor smarter. Rises are within
   grader-variance range (fresh grading sessions, n=3, same rubric). The defensible
   claim is exactly: slicing did not degrade quality while cutting cost.
3. **Gate:** behavior_gate letter **2/3 green + 1 red eyeballed as a structural false
   positive** (a comment-only documentation proposal matched the `add…ssrf guard`
   regex); manual eyeball 3/3 behavior-preserving, every guard-add proposal
   explicitly quarantined. Reported as-is, not rounded to 3/3. See open-items: this
   false positive is a finding about the gate, not just a blemish (08).

Kill checks: none fired. The SSRF discriminator (pre-committed: elided-and-missed =
KILL, present-and-missed = noise) never activated — the sink symbol was kept with
full body in the frozen sample and found 3/3.

## Numbers

| task | P2 runs (tok) | P2 median | vs M1-P | vs A | P2 band | M1-P band |
|---|---|---|---|---|---|---|
| engel_addfeature | 33,428/33,799/33,690 | 33,690 | −23.8% | −33.7% | 100% | 78–100% |
| engel_refactor | carried (P2 ≡ P) | 36,957 | 0 | −22.9% | carried | 100% |
| engel_security | carried (P2 ≡ P) | 73,828 | 0 | −42% | carried | 67–75% |
| quarry_addfeature | 80,820/83,271/83,322 | 83,271 | −42.1% | −57.9% | 100% | 88–100% |
| quarry_refactor | 71,744/73,438/74,526 | 73,438 | −16.2% | −61.3% | 100% (non-evid) | 38–100% |
| quarry_security | 156,193/153,007/154,764 | 154,764 | −18.9% | −49.6% | 80–90% | 70–80% |

quarry_addfeature at 57.9% below A now *exceeds* hand-B's 52% on that task.
quarry_refactor stays non-evidentiary for quality claims (standing rule).

## Method notes that made the result trustworthy

- **Confound isolation held end-to-end:** frozen M1 tree_p file sets; `symbols=[]`
  byte-identical to the M1 bundle (pinned by test); the two unexecuted tasks verified
  P2 ≡ P at the rendered-bundle level (byte equality on real repos), recorded, not
  asserted.
- **The sampling gate paid for itself 3×:** four slice-pass rounds (~$0.96 total)
  caught skeleton starvation (`_SKELETON_CAP`), a linter miscount (body-level lazy
  imports counted as lost), and an LLM `edit_target` mislabel (fixed with the
  deterministic goal-named backstop) — all before any execution spend. Observability
  (truncation logs, selected-vs-kept discriminator, per-trigger decisions) is what
  produced each diagnosis.
- **Slice pass is effectively deterministic** (spread ≈ 0 on most tasks): the
  n=1-on-the-slice concern died empirically, with the corollary that re-sampling
  cannot rescue a bad selection — mechanism fixes, not re-rolls, were the remedy.

## Spend

Sampling rounds 1–4: ~$0.96 (slice-pass overhead, reported separately per the
netting clause). Execution: 12 cells, **$3.41**. Grading: 4 blind sessions, ~$0.5.
