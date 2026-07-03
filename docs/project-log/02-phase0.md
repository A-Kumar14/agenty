# 02 — Phase 0: the three-arm go/no-go experiment

## Purpose

Answer, before building anything: **does curated context (a human scoping each agent)
match dumping's quality at lower cost?** Kill the premise cheaply if not.

## Setup

- 6 tasks (3 shapes × Engel/Quarry), 3 arms (A dump, B curated-by-hand, C ideal),
  3 runs each.
- Harness: Python + `uv`, plain `anthropic` SDK with `messages.parse` structured
  outputs. Models: haiku (cheap, for map/merge nodes), sonnet (for deep-analysis nodes).
- Each task is a small agent flowchart (a "goal tree"): a `recon` node maps the surface,
  parallel analysis nodes each dig into a sub-area, a `synthesize` sink merges. The sink's
  output is what gets graded.
- Cost ~$11.51 for the 36 Stage-1+2 cells. All cells clean (a batch of transient
  structured-output 400s was fixed with retry+backoff; all re-run clean).

## Stage 1 — A vs C (the cheapest kill)

**Result: C beats A on 5/6 clean, 1 inconclusive.** The premise survived — even better,
the *ideal* arm matched or beat the dump at 29–67% fewer tokens.

- The two **security** tasks (objective ground truth) were the cleanest wins: C matched
  or beat A's quality AND both caught the critical finding (Engel no-auth, Quarry SSRF) in
  3/3 runs, at 66–67% fewer tokens.
- `quarry_refactor` was **inconclusive** — a noisy 3-run draw (A hit 100% once), no
  weight either way. Ruled non-evidentiary and carried as such ever since.

## Stage 2 — add B (the actual product mechanism)

**Result: B ≈ C.** The hand-authored curation captured essentially all of the ideal
benefit — cost within ~2% of C, quality comparable or better; B beat A on 5/6 at 33–71%
less cost. One blemish: engel_security B 67% vs A 75% (a precision false-alarm, see §2
below), but B still caught the critical finding and was 71% cheaper.

Corrected prediction: B saved 52–68% on Quarry (predicted "barely"), because A dumps *all*
files to *every* node while B scopes per node — so big single files hurt less than feared.

## The §2 failure mode (engel_security) — the one quality loss, and why it matters

- On engel_security, B lost exactly one *precision* item (item 9: "did NOT report
  hardcoded secrets"): A 3/3, C 3/3, **B 0/3**.
- **Mechanism:** B's `sec_secrets` node was scoped to `twilio_verify.py` with **no wiring
  context**. From inside that scope the dev-code `'000000'` looks like a live critical
  bug; the evidence that 2FA is *never wired into any route* lives in `routes.py`, which
  the node couldn't see. C avoided this structurally (put the file next to its wiring).
- **The lesson that shaped Phase 1:** *an absence/severity judgment about a file requires
  the node to also see that file's usage context, not just its definition site.* Scoping
  that removes exculpatory context converts correct hedging into confident false alarms —
  it costs **precision**, not recall. This is why a curation mechanism can't be validated
  by "the output looks right."

## Verdict

**Both gates passed.** Honest headline: *curation matches ideal, and beats dump on cost
at equal-or-better quality on 5/6 tasks.* Caveats that always travel with it: n=3 is
noisy; Quarry recall is lower-confidence (`complete:false`); B was hand-authored, not
produced by a planner. → proceed to Phase 1 (automate the scoping).

Numbers: see [05-data.md](05-data.md).
