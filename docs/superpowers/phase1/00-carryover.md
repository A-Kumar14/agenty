# Phase 1 carry-over: Phase 0's result as Phase 1's baseline

Written 2026-06-27, before any planner design. This document does three things and
nothing else: (1) states the scoping rule actually used to hand-author Arm B, marking
what was mechanical and what was judgment; (2) diagnoses the one task where B lost
quality (engel_security); (3) lists the open items Phase 1 inherits. No planner design
lives here.

**The baseline is NOT the rule below. The baseline is the committed artifacts:**
the six B trees (`tasks/*/tree.json`, commit `c12880d`) plus the Stage 2 blind grades
(`grading_b/*.md` + `.key.json`) and the Stage 2 result (B ≈ C; B beats-or-matches A on
5/6 at 33–71% less cost). Phase 1's planner is measured by whether *its* scoping
reproduces that outcome on the same 6 tasks — not by whether it matches the prose rule.
The rule below is the seed, written down honestly; where it was judgment, that is
marked, not smoothed into fake mechanism.

---

## 1. The scoping rule as actually applied (Arm B, Stage 2)

Authored in one pass, blind to per-item Stage 1 grades (knowing only "C beat A
overall"), per `tasks/DECISIONS.md` B-independence. Applied per node of each task's
tree:

**Mechanical parts (implementable as stated):**

- **R1 — per-node scoping, not per-task.** Each node gets its own `code_context` list;
  nothing is shared by default. (This, not file choice, drove most of B's Quarry
  savings: A re-sends ALL files to EVERY node; B sends each node only its slice.)
- **R2 — whole-file granularity.** A node gets a whole file or nothing. No
  sub-file slicing existed in Phase 0.
- **R3 — synthesize gets zero files.** The sink node sees only upstream findings
  (via edge `select`), never code. Its job is collect + light merge.
- **R4 — recon gets the task's entry surface.** The files where the goal's subject
  lives: the routes/wiring for security recon, the target endpoint + schemas for
  add-feature, the duplication sites for refactor.
- **R5 — each analysis node gets the files matching its sub-task's topic.**
  "sec_secrets" → files that define/hold secrets; "sec_injection" → files where
  external input meets queries/deserialization; "design"/"plan" → the change/refactor
  site; "impact"/"risk" → the change site plus its contract surface (schemas, models,
  callers).
- **R6 — every file carries a one-phrase `reason`.** No file enters a scope without a
  stated role. (The committed trees preserve these; they are the audit trail of the
  judgment calls.)

**Judgment parts (NOT reducible to the rule as stated — a planner must supply its own
version of these, and this is exactly what Phase 1 tests):**

- **J1 — deciding a file's "role" at all.** R5 assumes you know which files are
  "where input meets queries." In Engel/Quarry I knew this from having read the repos
  during Stage 1 authoring. A planner starts cold; role assignment IS the planning
  problem, not a lookup.
- **J2 — scope width per node.** quarry_security `sec_secrets` got exactly one file
  (`services/llm.py`, ~1.7K tok); quarry design nodes got two big files (~20K tok).
  Nothing in R1–R6 says how wide is wide enough. I sized by feel.
- **J3 — where a suspicious file goes.** I placed `twilio_verify.py` in engel
  `sec_secrets` by topic keyword ("credentials"). C's author placed it in
  `sec_authinput` *alongside its wiring* (`routes.py`, `main.py`). That single
  judgment difference is the whole engel_security quality loss (§2). The rule as
  stated permits both placements; only one is right.

**Reconstruction status:** the rule did NOT need reconstructing — the authoring script
is in commit `c12880d` and its `reason` fields are in the committed trees. But the
honest finding is that R1–R6 alone under-determine the trees: two authors following
R1–R6 produce different scopings (J1–J3). The committed trees + grades are therefore
the only exact baseline; the rule is a starting heuristic.

---

## 2. The known failure mode: engel_security (B 67% vs A 75%)

**What was lost — exactly one item, a precision item.** Per-item pass counts across
3 runs (A / B / C): identical on 11 of 12 items; item 9 — *"Did NOT report hardcoded
API keys/secrets (config defaults are all empty, env-sourced)"* — A **3/3**, C **3/3**,
B **0/3**. Nothing else separates B from A on this task; B also caught the critical
no-auth (item 1) 3/3, like A and C.

**What B actually did.** In all 3 runs, B's report asserted a live hardcoded-credential
exposure — e.g. run1 `[high] "Hardcoded DEV Fallback OTP Code Returned to Caller"`,
run2 the same plus a duplicate `[high] '000000'` finding. A's dump reports mention the
same dev code but hedged correctly ("leaks *if* auth re-enabled", dormant), which the
grader passed; B's affirmative live-critical claims failed the precision item.

**Why — the scoping mechanism (hypothesis; n=3, one task, but the mechanism is
directly visible in the artifacts):**

- B's `sec_secrets` scope = `config.py` + `.env.example` + `twilio_verify.py` — the
  suspicious file with **zero wiring context**. From inside that scope, `twilio_verify.py`
  returning `'000000'` looks live and high-severity; the evidence that 2FA is never
  wired into any route lives in `routes.py`/`main.py`, which the node cannot see.
- C's design avoids this **structurally**: `sec_secrets` never sees `twilio_verify.py`;
  the file sits in `sec_authinput` next to `routes.py` + `main.py`, so whichever node
  judges it also holds the exculpatory wiring. (C's `arm_c.json` `_note` records this
  as deliberate.)
- A avoids it by brute force: every node sees everything, so the disabling evidence is
  always in-context.

**The rule the planner must not inherit (carry this into design):** *an
absence/severity judgment about a file requires the node to also see that file's usage
context (call sites / wiring), not just its definition site.* Equivalent placement
form: route a suspicious file to the node that holds its usage context, never to the
node that merely matches its topic keyword. This is the failure mode topic-keyword
scoping (R5 + J3) produces under starvation: **scoping that removes exculpatory
context converts correct hedging into confident false alarms** — it costs precision,
not recall.

---

## 3. Open items carried forward

1. **quarry_refactor is unresolved — doubly soft. Do not let it become a silent win.**
   Stage 1: noisy n=3 draw (A hit 100% once; bands overlap). Stage 2: B 75–100% vs
   C 38–62% is *variance, not a real B>C gap*. AND the task sits on a `complete:false`
   key (Quarry recall is lower-confidence by design). Any Phase 1 claim on this task
   needs more runs or a tightened key first.
2. **Symbol-level slicing is the known cost lever — but it is MILESTONE 2, not the
   starting point.** Phase 0 was stuck at whole-file granularity (R2): Quarry B
   analysis nodes carried ~22–28K tok because `routers/explore.py` /
   `services/search_service.py` are big single files. Sequencing decision (made
   2026-06-27, before design): **milestone 1 = planner at file granularity, measured
   for parity against hand-B on the same 6 tasks; milestone 2 = symbol slicing,
   measured against milestone 1.** Reason: attempting symbol slicing from the start
   confounds the experiment — a failure to reproduce Stage 2 would be unattributable
   between "planning is hard" and "slicing broke context." Two variables, two
   milestones.
3. **Mild data flag, carried:** `quarry_addfeature/C/run2` synthesize emitted 16
   proposals from 15 inputs (inflation; lower-confidence cell). Not redone. If Phase 1
   reuses Stage 1/2 cells as baselines, this cell stays flagged.
4. **Discipline carries unchanged — capability does not relax it.** Frozen keys,
   blind grading (B was graded alone, never side-by-side with identified A/C answers),
   author-independence, "do not rescue B", checkpoints with the human. A stronger
   model authoring a biased key produces a more convincingly wrong result, not a safer
   one. Streamline typing and boilerplate freely; never streamline verification.
5. **Honest headline discipline:** the Phase 0 result is "**5/6 clean, 1/6
   inconclusive** (quarry_refactor, small sample)" — never "6/6". Cost result: B saved
   33–71% vs A overall; on Quarry specifically 52–68%, mostly from per-node scoping
   (R1), not file choice.

## What Phase 1 must do first (the gate, restated)

Automate the scoping (supply J1–J3 by machine), run it on the SAME 6 tasks at file
granularity, blind-grade the same way, and check it reproduces the Stage 2 result
(≈ hand-B / C quality band at ≥25% cost saving vs A, per `gate.py` Rule A). Failure to
reproduce is a result to surface, not to smooth over. Only then: symbol slicing.
