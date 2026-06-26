# Handoff — what this project is and where we are

Plain-language summary. No jargon. If you're a fresh Claude session, read this whole
file; the technical state is at the bottom.

---

## 1. The product idea (what we're actually building, eventually)

An app that runs a team of AI agents to do coding work for you — break a goal into
subgoals, spin up an agent per piece, and let you **watch and steer** what each agent
is doing and what information (context) each one is given. The whole pitch is:
**give each agent only the context it needs, not the whole codebase.**

That app is not built yet. It's the end goal.

## 2. The one question we're answering first (the experiment)

Before building the app, we're testing whether the core idea is even true:

> **Does giving an AI agent only the *relevant slice* of code produce work that's as
> good as dumping the *whole codebase* at it — but for far fewer tokens (cheaper)?**

- If **yes** → the idea works, build the app.
- If **no** → stop now, save months of building the wrong thing.

That's it. The experiment is a one-time test, not the product. It gets thrown away
after it gives its answer.

### Why this isn't obvious

You might think "more context = safer, less hallucination." Sometimes true. But dumping
a whole codebase also *buries* the few lines that matter in noise, which can make the AI
**worse and more likely to invent things**. So it's a real, open question — which is
exactly why we test instead of guess.

## 3. How the test works

We take two of your real projects and give the AI security/feature/refactor jobs on them.

**Two projects (on purpose):**
- **Engel** — your small backend (~25 files). Dumping everything is cheap here, so
  curation barely helps. This is the "control."
- **Quarry** — your bigger app (~6,000 lines). Dumping is expensive here, so curation
  *should* shine. This is where the idea has to prove itself.

**Three jobs × two projects = 6 test cases:** a security pass, an add-a-feature task,
and a refactor task, on each project.

**Three ways we feed the AI its context (we compare these):**
- **DUMP** — hand the agent the whole relevant files. (What you'd do without the product.)
- **CURATED** — hand it only the scoped slice. (This *is* the product.)
- **IDEAL** — a human hand-picks the perfect context. (The best-case ceiling.)

**Two things we measure per run:**
- **Quality** — did it find the real things / propose the right change? (You grade this.)
- **Cost** — how many tokens it used (= money).

**The win/lose rule:** the curated/ideal context should match the dump's quality but
use way fewer tokens. If even the *ideal* hand-picked context can't beat dumping, the
idea is dead — stop.

**Smart order (cheapest kill first):** we first ran only DUMP vs IDEAL (skipping the
product itself). If ideal can't beat dump, we stop without ever testing the product.
If ideal *does* beat dump, *then* we test the actual product (CURATED).

## 4. Where we are right now

- The test machinery: **built and working** (54 automated tests pass).
- All 6 test cases (the "answer keys" of what's true in each project): **written.**
- The runs: **done.** 36 runs total (6 tasks × DUMP+IDEAL × 3 repeats), cost **~$11.50**.
  A few runs hit a transient API error mid-batch; that's **fixed** and they were re-run,
  so all 36 are clean.
- We can already *see* the cost gap: on Quarry-security, DUMP used **290,000 tokens**,
  IDEAL did the same job for **85,000** — about **3.4× cheaper.** Whether IDEAL's quality
  holds is what grading decides.

## 5. THE THING WAITING ON YOU: grading (~1 hour)

This is the only part the machine can't do, because it needs someone who knows the code.

There are **6 files in the `grading/` folder** (one per test case), e.g.
`grading/engel_security.md`. Each has:
- a **checklist** of things that are true (real issues to find, plus false alarms to avoid),
- **6 anonymized AI answers** (you don't know which used DUMP vs IDEAL — on purpose, so
  you can't be biased),
- a `GRADE` line under each answer.

**To grade:** for each answer, mark `x` between the brackets for each checklist item:
- Item starts **"Found: …"** → `x` if the answer found it.
- Item starts **"Did NOT report …"** → `x` if the answer correctly *avoided* that false
  alarm (the item tells you what's actually true).
- Blank = no / wrong / missing.

Example line you'd fill in:
```
GRADE (item#: x/blank):  1:[x]  2:[x]  3:[ ]  4:[x]  5:[ ] ...
```

**Suggested:** grade `engel_security.md` first (the project you know best), then tell
Claude "done with engel_security." Claude will check the whole pipeline works on that one
file before you grind through the other five.

## 6. What happens after you grade

Claude reads your grades, un-blinds them, and computes the result:
- **IDEAL beats DUMP** (same quality, much cheaper) on most tasks → the idea holds; next
  step is testing the actual product (CURATED), then building the app.
- **IDEAL can't beat DUMP** → the premise is wrong; stop, and you saved yourself months.

Either answer is a win — you either build with confidence or dodge a bad bet.

---

## 7. Technical state (for a fresh Claude session)

- **Repo:** `/Users/arsshkumar/agenty-main`, branch `phase0-slice`, plain Python + `uv`,
  54 pytest tests passing (`uv run pytest -q`). Not pushed to any remote.
- **Engine:** `agenty/` — `models`, `bundle` (context assembly + `render_prompt`),
  `context` (arm dispatcher: A=dump loader, B=curated logic, C=ideal loader),
  `runner` (anthropic SDK `messages.parse`, 5 retries w/ backoff, max_tokens 16384),
  `experiment` (resumable `run_matrix`/`run_cell`, live per-node logging),
  `persist`, `grading` (blind export), `gate` (Rule-A reader), `parse_grades`.
- **Two design docs + plan + decisions:** `docs/superpowers/specs/`,
  `docs/superpowers/plans/2026-06-24-phase0-three-arm-experiment.md`,
  and **`tasks/DECISIONS.md`** (the authoring rules — read this; it has the quality-axis
  weighting rule, the critical-flag cap, the precision-conservatism + B-independence
  disciplines, and the Quarry sizing-gate decision).
- **6 task folders:** `tasks/{engel,quarry}_{security,addfeature,refactor}/` — each has
  `meta/tree/arm_a_files/arm_c/ground_truth/checklist.json`. Engel keys are
  `complete:true`; Quarry keys are `complete:false` (scraper-scoped; recall is
  lower-confidence by design). Arm B's per-node scoping is **NOT authored yet** — that's
  Stage 2, and there's a "do not rescue B" rule in DECISIONS.md.
- **Runs:** `runs/<task>/<arm>/run<N>.json` (gitignored), 36 cells, all nodes `ok`.
  One mild flag: `quarry_addfeature/C/run2` synthesize merged 16 from 15 (lower-confidence).
- **Grading:** `grading/<task>.md` (blind sheets, gitignored), `.key.json` (the hidden
  arm map — do NOT consult while grading), parser at `agenty/parse_grades.py`.
- **NEXT STEP after grades land:** parse each filled `grading/<task>.md` with
  `parse_grades.parse_graded_md`, rejoin to arms via `grading.rejoin_grades` against the
  `.key.json`, then per task compute `gate.quality_band` (per arm) + cost medians (from the
  run JSONs, split file vs upstream tokens) and `gate.c_beats_a_on_task`, then
  `gate.gate_verdict` across the 6 tasks. Read the three confidence dimensions per task
  (recall completeness, quality resolution, contrast ratio — all in DECISIONS.md).
  Honor the staged outcomes: C fails to beat A on the majority → STOP (premise dead, never
  run B). C beats A → author Arm B (one pass, before re-reading A/C grades) and run Stage 2.
- **Re-run command** (resumable, key in `~/.anthropic_key`, ASCII-clean):
  ```
  export ANTHROPIC_API_KEY=$(tr -d '\n\r' < ~/.anthropic_key)
  uv run python -c "from pathlib import Path; import glob; from agenty.experiment import run_matrix; run_matrix(sorted(p for p in glob.glob('tasks/*') if Path(p).is_dir()), arms=['A','C'], runs=3, runs_root=Path('runs'))"
  ```
