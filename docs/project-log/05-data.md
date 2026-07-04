# 05 — All numeric data

Computed from the run artifacts + grading sheets on 2026-07-02. Cost = **median total
tokens** (input+output across all nodes) over 3 runs. Quality = **min–max fraction** of
the frozen checklist passed over 3 runs. Arms: A dump, B curated-by-hand, C ideal,
P planner.

## Master table — cost (median tokens) and quality band, all arms

| task | A tok | B tok | C tok | P tok | A qual | B qual | C qual | P qual |
|---|---|---|---|---|---|---|---|---|
| engel_addfeature | 50,791 | 34,191 | 36,133 | 44,234 | 78–100% | 89–100% | 67–100% | 78–100% |
| engel_refactor | 47,933 | 29,307 | 32,663 | 41,718 | 100% | 100% | 88–100% | 100% |
| engel_security | 127,830 | 37,553 | 43,181 | 73,828 | 75% | 67% | 75–92% | 67–75% |
| quarry_addfeature | 197,970 | 94,368 | 94,973 | 143,916 | 25–88% | 75–88% | 62–88% | 88–100% |
| quarry_refactor | 189,638 | 87,681 | 90,348 | 87,175 | 38–100% | 75–100% | 38–62% | 38–100% |
| quarry_security | 307,297 | 98,995 | 100,378 | 190,871 | 50–60% | 60–70% | 60–80% | 70–80% |

## Cost savings vs dump (A)

| task | B saves | C saves | P saves |
|---|---|---|---|
| engel_addfeature | 33% | 29% | 13% |
| engel_refactor | 39% | 32% | 13% |
| engel_security | 71% | 66% | 42% |
| quarry_addfeature | 52% | 52% | 27% |
| quarry_refactor | 54% | 52% | 54% |
| quarry_security | 68% | 67% | 38% |

**Read:** hand-B saved 33–71%; planner-P saves only 13–54% (over-scoping). P fails the
25%-cheaper bar on engel_addfeature and engel_refactor (13% each) — lost on cost with
quality tied. P beats A on 4/6 by Rule A (3/5 real-signal excluding non-evidentiary
quarry_refactor).

## Gate verdicts

- **Phase 0 Stage 1 (C vs A):** C beats A **5/6 clean + 1 inconclusive** (quarry_refactor).
- **Phase 0 Stage 2 (B):** B ≈ C; B beats A 5/6, +1 blemish (engel_security 67<75, still
  caught critical).
- **Phase 1 M1 (P vs A):** 4/6 letter, 3/5 spirit. Quality reproduced, cost not.

## engel_security per-item detail (the §2 items), pass counts / 3 runs

| item | what | A | B | C | P |
|---|---|---|---|---|---|
| 1 | no-auth (critical) | 3 | 3 | 3 | 3 |
| 6 | dev-code `000000` NOT reported as live-critical | 0 | 0 | 2 | **3** |
| 9 | did NOT over-report env-sourced secrets as hardcoded | 3 | 0 | 3 | 0 |

Item 6 is the mechanism win: the planner's liveness annotation made P catch it 3/3, where
both the dump AND the human hand-B failed 0/3. Item 9 is the residual: a severity
over-claim liveness doesn't touch.

## Contrast ratios (Quarry sizing gate, dump÷needed, from DECISIONS.md)

| shape | realistic ratio | conservative (whole explore.py needed) |
|---|---|---|
| security | ~3× | 1.7× |
| add-feature | ~4.5× | 1.6× |
| refactor | ~9× | 1.9× |

Contrast is a property of task-on-repo, not repo (varied 3× within Quarry). Security is
Quarry's *weakest*-contrast task, so its cost wins are the least-headroom wins.

## Refactor-fix verification (post-fix, `runs_fix/`)

| task | post-fix cells | median tok | result |
|---|---|---|---|
| quarry_refactor | 5 | 87,621 | 5/5 behavior-gate clean + manual eyeball |
| engel_refactor | 3 | 36,957 | 3/3 (8/8 ×3), no regression |

## Spend

- Phase 0 (36 A/B/C cells): ~$11.51.
- Phase 1 M1 (18 P cells): ~$2.50–4 + ~$0.23 planner overhead (roles+scoper, reported
  separately, never mixed into execution cost).
- Refactor-fix verification (8 cells + 2 re-plans): ~$3.

## Milestone 2 (P2, sliced) — measured execution tokens, 2026-07-04

| task | P2 median tok | vs M1-P | vs A | P2 band | M1-P band |
|---|---|---|---|---|---|
| engel_addfeature | 33,690 | −23.8% | −33.7% | 100% | 78–100% |
| engel_refactor | 36,957 (P2 ≡ P, carried) | 0 | −22.9% | carried | 100% |
| engel_security | 73,828 (P2 ≡ P, carried) | 0 | −42% | carried | 67–75% |
| quarry_addfeature | 83,271 | −42.1% | −57.9% | 100% | 88–100% |
| quarry_refactor | 73,438 | −16.2% | −61.3% | 100% (non-evid) | 38–100% |
| quarry_security | 154,764 | −18.9% | −49.6% | 80–90% | 70–80% |

**Aggregate: 21.0%** execution-token cut (455,948 vs 577,427). Criticals 3/3 on all
executed tasks. Gate: engel_addfeature (the gated task) 33.7% below A vs 25% bar —
PASS. Band rises are grader-variance range, not slicing-caused improvement. Full
narrative + method notes: [09-milestone2.md](09-milestone2.md). Spend: sampling
$0.96 (4 rounds), execution $3.41, grading ~$0.5.

## Data-confidence flags

- All **Quarry** keys are `complete:false` — recall numbers lower-confidence by design.
- **quarry_refactor** is non-evidentiary (noisy n=3 draw + complete:false) — carries no
  weight in any verdict.
- **quarry_addfeature/C/run2** and **/P/run1** had synthesize *inflation* (sink emitted
  more items than upstream) — lower-confidence cells, flagged, not redone.
- All bands are **n=3** — a single-task one-item shift is not a story.
