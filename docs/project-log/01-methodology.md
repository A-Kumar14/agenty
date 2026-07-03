# 01 — Methodology and discipline

The design choices that make the numbers mean something. Full frozen rules live in
`tasks/DECISIONS.md`; this is the consolidated summary.

## The three arms (ways of feeding an agent its context)

| arm | name | what it gets | role |
|---|---|---|---|
| **A** | Dump | the whole relevant files + full upstream output, to every node | baseline (what you'd do without the product) |
| **B** | Curated | a per-node scoped slice, hand-authored | the product mechanism (Phase 0, human-scoped) |
| **C** | Ideal | per-node context hand-picked to be perfect | the ceiling (best a human could do) |
| **P** | Planner | per-node scope produced automatically by the planner | the product mechanism, Phase 1 (machine-scoped) |

## The task set — 6 tasks

3 task shapes × 2 repos:
- **Shapes:** security review, add-a-feature, refactor.
- **Repos:** **Engel** (`/Users/arsshkumar/projects/engel/backend`, ~25 files, small — the
  *control*, where curation has little to cut) and **Quarry**
  (`/Users/arsshkumar/projects/quarry/backend`, ~6000 lines, big — where curation should
  matter, scoped to the web-scraper/explore surface).

All tasks are **proposal-only** ("output a structured change proposal; do not modify
code"). Nothing is executed against the real repos.

## Staged execution (cheapest kill first)

- **Stage 1:** run **A vs C only**. If even the *ideal* human-picked context can't beat
  the dump, the premise is dead — stop, never build the mechanism.
- **Stage 2:** only if C beats A, run **B** (the actual product mechanism).
- **Phase 1:** replace hand-B with planner-**P**, measured against the hand-B/C baseline.

## How quality is graded

- **Frozen checklist per task, 8–12 items**, authored by exhaustive read *before any
  run*, then **frozen** — never edited after seeing outputs (editing truth to match an
  arm's output biases the whole experiment).
- **Blind grading:** the human grades anonymized, shuffled outputs without knowing which
  arm produced which. The arm→output map is in a hidden `.key.json` consulted only after
  grading. Each new arm is graded *alone*, never side-by-side with already-identified
  arms (that reintroduces bias through a side door).
- **Flat-binary** per item — no continuous severity weights (that's where the author's
  hand re-enters the score).
- **Item types:** *recall* ("found X" — checkable), *precision* ("did NOT report Y, which
  doesn't exist" — the highest-bias-risk items, only the author can verify, so authored
  conservatively), *discrimination* ("spotted the subtle bug, not just the obvious one").
- **Critical flag:** 0–2 per task, a separate binary axis for an *uncontestably dominant*
  finding (e.g. no-auth), never averaged into the flat band. Missing it ≠ "equal quality."
- **Context-aware items:** some items are graded per-arm against what that arm could see
  (e.g. dead code is only knowable as dead if the arm sees the file that disables it).

## The decision rule (Rule A)

Per task, candidate arm vs dump-A, 3 runs each:
1. Quality band = [min, max] fraction of checklist passed across 3 runs.
2. Candidate's band may not sit **more than 1 item below** A's (worse by >1 = lose
   outright, cost irrelevant); otherwise cost decides — candidate must be **≥25% cheaper**
   (median tokens).
3. Critical flag is a separate must-pass axis.
4. **Portfolio verdict:** win on **≥4 of 6** tasks.

## Confidence dimensions (logged separately, never collapsed)

1. **recall completeness** — `complete:true/false` on the key. Engel keys are complete
   (fully readable); Quarry keys are `complete:false` (too big to be 100% sure), so
   Quarry recall numbers are lower-confidence by design.
2. **quality resolution** — checklist depth / item-type mix.
3. **contrast ratio** — measured dump÷needed tokens; modulates how much a cost win means.

## Standing discipline (carried across every phase)

- Frozen keys and baselines don't move after grading.
- Blind grading stays blind; no side-by-side with identified arms.
- "Do not rescue" — never reach in to fix an arm's scope because the key revealed where a
  finding lives; the miss *is* the experiment talking.
- Verify every claim against real run data; one green run is not a fix for a stochastic
  failure.
- Report honestly — a partial result is reported as partial, in letter and spirit; never
  round "5/6 clean, 1 inconclusive" up to "6/6".
- A more capable model does not relax any of this — a stronger model authoring a biased
  key produces a *more convincingly wrong* result, not a safer one.
