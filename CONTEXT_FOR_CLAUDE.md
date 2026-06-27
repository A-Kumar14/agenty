# Project context + jargon decoder

Paste this whole file into Claude and say: "Explain any of this to me in simple terms,
and answer my questions using it." It contains everything about the project and a
plain-English glossary so nothing stays confusing.

---

## PART 1 — What the project is (one paragraph)

We want to build an app that runs a team of AI agents to do coding work, where you can
**watch what each agent is doing and control what information (context) each one gets**.
The core bet is: **give each agent only the relevant slice of code, not the whole
codebase.** Before building that app, we are running a one-time **experiment** to check
if that bet is even true: does feeding an AI only the relevant context produce work as
good as dumping everything at it, but for fewer tokens (cheaper)? If yes → build the app.
If no → stop and save months. Everything in this repo right now is the *experiment*, not
the app.

## PART 2 — How the experiment works (plain)

- We use two of the owner's real projects as test material: **Engel** (small backend,
  ~25 files) and **Quarry** (bigger app, ~6,000 lines).
- We give the AI 6 jobs: a security review, an add-a-feature task, and a refactor task —
  on each of the two projects (3 jobs × 2 projects = 6).
- For each job we run it **three ways** and compare:
  - **DUMP** = give the agent the whole relevant files (what you'd do without the product).
  - **CURATED** = give it only the scoped slice (this IS the product).
  - **IDEAL** = a human hand-picks the perfect context (the best-case ceiling).
- We measure two things: **quality** (did it find the real issues / propose the right
  change?) and **cost** (how many tokens = money).
- **Win rule:** the curated/ideal arm should match the dump's quality but use far fewer
  tokens. If even the *ideal* hand-picked context can't beat dumping, the idea is dead.
- **Order:** we first ran DUMP vs IDEAL only (cheapest kill). If ideal can't beat dump,
  stop. If it can, then test the actual product (CURATED).

## PART 3 — Where we are right now

- The test machinery is built and tested (54 automated tests pass).
- All 6 jobs' "answer keys" are written.
- All 36 runs are done (6 jobs × DUMP+IDEAL × 3 repeats), cost ~$11.50, all clean.
- **Cost result (already known, objective):** ideal context used **29–67% fewer tokens**
  than dumping on every job, with the savings coming from cutting irrelevant *files*
  (the meaningful axis). Biggest on the big project and the security jobs.
- **Still open:** the **quality** comparison — did the cheaper (ideal) arm still find the
  real issues, or did dumping find more? This needs a human to grade the AI answers, and
  it decides the whole go/no-go. Cost being lower is almost automatic (less context in =
  fewer tokens out); the real test is whether quality held.

---

## PART 4 — JARGON DECODER (every term, in plain words)

**Agent / subagent** — one AI doing one piece of the job. A "team of agents" = several,
each handed a different slice and a different sub-task.

**Context** — the information you give the AI before it works: files, instructions, and
what previous agents produced. The whole project is about controlling this.

**Token** — a chunk of text (~¾ of a word). The AI is billed per token in and out. "Fewer
tokens" = cheaper and faster. "Input tokens" = what you send; "output tokens" = what it
writes back.

**Dump / Arm A** — give the agent the whole relevant files plus everything the previous
agent said. The "no product" baseline.

**Curated / Arm B** — give the agent only the scoped slice the system picked. The product.

**Ideal / Arm C** — a human hand-picks the perfect context. The ceiling — best a human
could do. (We use A and C first; B is tested only if C beats A.)

**Arm** — just one of those three ways of feeding context (A/B/C). "Per arm" = for each method.

**Engel / Quarry** — the owner's two real codebases used as test material. Engel is small
(curation barely helps — the control); Quarry is big (curation should shine).

**Task / test case** — one job on one project, e.g. "security review of Engel." There are 6.

**Goal tree / DAG** — the plan for a task drawn as a flowchart: a first agent maps the
area, several agents work in parallel, a final agent merges. "DAG" just means a flowchart
with no loops. "Node" = one box (one agent) in that flowchart.

**recon / sec_secrets / sec_injection / sec_authinput / design / impact / plan / risk /
synthesize** — the names of the agents (nodes) in a task's flowchart. `recon` maps the
surface first; the middle ones each dig into one area; `synthesize` merges everyone's
output into the final answer. (`synthesize` is the "sink" — the last node, whose output
gets graded.)

**Handoff / edge** — when one agent's output is passed to the next. The product's whole
trick is passing a *curated* slice, not the raw everything.

**Run / cell** — one execution of one (task, arm). We do 3 runs each to average out
randomness. A "cell" = one (task, arm, run) result file.

**Ground truth / answer key** — the human-written list of what's actually true for a task
(the real vulnerabilities, or the constraints a good change must satisfy). Grading checks
the AI's answer against this.

**Checklist** — the list of yes/no questions used to grade an answer, derived from the
ground truth. 8–12 items per task.

**Recall** — did the AI *find* the real things? (A "Found: X" checklist item.)

**Precision** — did the AI *avoid inventing* fake things? (A "Did NOT report Y" item, where
Y doesn't actually exist.) The dump arm, swamped with context, is the one most likely to
hallucinate fake findings — precision items catch that.

**Discrimination item** — a checklist item that separates a careful AI from a sloppy one,
e.g. spotting that a scary-looking piece of code is actually disabled/dead, vs screaming
that it's a live critical bug.

**Critical flag** — a mark on the single most important finding in a task (e.g. "no login
on the whole API"). If the AI misses it, that's not "equal quality" even if it found ten
small things. Used sparingly (0–2 per task).

**complete: true / false** — whether the answer key is guaranteed complete. Engel keys are
`true` (small enough to read fully). Quarry keys are `false` (too big to be 100% sure we
found everything), so Quarry's recall numbers are treated as lower-confidence.

**Blind grading** — you grade the AI answers without knowing which arm (dump/ideal) made
each one, so you can't unconsciously favor one. The mapping is hidden in a "key" file you
don't look at while grading.

**The gate / Rule A / "C beats A"** — the win check: for each task, is the ideal arm's
quality equal to the dump arm's *and* its cost meaningfully lower (≥25% fewer tokens)? Then
"C beats A" on that task. If that happens on most tasks → premise holds. If even ideal
can't beat dump → premise dead, stop.

**Quality band** — because we do 3 runs, each arm's quality is a range (lowest–highest),
not one number. If two arms' ranges overlap, we call their quality "equal."

**Stage 1 / Stage 2** — Stage 1 = run DUMP vs IDEAL only (the cheap kill). Stage 2 = only
if Stage 1 passes, run the actual product (CURATED) to see if it captures the benefit.

**SSRF** — "Server-Side Request Forgery." A bug where a user can make the server fetch a
URL of their choosing, including internal/secret addresses. We found two of these in
Quarry's image-proxy and summarize-source endpoints — a real security finding the
experiment surfaced.

**Prompt injection** — feeding text that tricks the AI into ignoring its instructions. In
these apps it's low-risk (the user is injecting into their own session), so an answer that
calls it a "critical" bug is over-reporting.

**Structured output / messages.parse** — a feature that forces the AI to answer in a fixed
JSON shape so the program can read it reliably. Occasionally it errors out on huge inputs;
we added retries to handle that.

**haiku / sonnet** — two Claude models. Haiku is cheap/fast (used for the simple
map-and-merge agents); Sonnet is stronger/pricier (used for the deep-analysis agents).

**Retry / backoff** — if an API call fails transiently, wait a moment and try again. We
retry up to 5 times with growing pauses, which fixed the failed runs.

**Token split (file vs upstream)** — we separately count tokens that came from *files* vs
tokens that came from *previous agents' output*. Cutting file tokens is the meaningful win;
cutting upstream is the cheap, obvious one. The savings we measured are mostly on files.

---

## PART 5 — File map (what each thing is)

Repo: `/Users/arsshkumar/agenty-main` (plain Python project, run with `uv`).

**The engine — `agenty/`** (the test machinery):
- `models.py` — the data shapes (a finding, a proposal, a context bundle, a goal tree).
- `bundle.py` — assembles the context an agent sees, and `render_prompt` turns it into the
  exact text the AI reads. The "only the model sees the curated slice" guarantee lives here.
- `context.py` — picks the context for each arm: dump (whole files), curated (the logic),
  ideal (reads a hand-picked list).
- `runner.py` — actually calls Claude for one agent, with retries.
- `experiment.py` — runs the whole grid of (task, arm, run) and prints live activity.
- `goaltree.py` — loads/validates a task's flowchart; finds the final "sink" node.
- `persist.py` — saves each run's full output + token counts.
- `prices.py` — token → dollar cost table.
- `grading.py` — builds the blind, shuffled grading sheets.
- `gate.py` — the win/lose math (quality bands, cost medians, the verdict).
- `parse_grades.py` — reads your filled-in grading sheets back into numbers.

**The 6 jobs — `tasks/`** (hand-written test cases):
- `engel_security/`, `engel_addfeature/`, `engel_refactor/`,
  `quarry_security/`, `quarry_addfeature/`, `quarry_refactor/`
- Each folder has: `meta.json` (which project + type), `tree.json` (the agent flowchart),
  `arm_a_files.json` (the dump file list), `arm_c.json` (the ideal hand-picked context),
  `ground_truth.json` (the real answer key), `checklist.json` (the grading questions).

**The results — `runs/`** (auto-generated, one file per cell): `runs/<task>/<arm>/run<N>.json`,
each holding every agent's output and token counts. 36 of them, all clean.

**The grading — `grading/`** (auto-generated): `<task>.md` is your readable blind grading
sheet; `<task>.key.json` is the hidden "which answer is which arm" map (don't peek while
grading). The owner fills the `GRADE` lines in the `.md` files.

**Docs:**
- `plan.md` — the original 3-phase plan (experiment → terminal tool → visualizer app).
- `HANDOFF.md` — plain-language handoff (overlaps this file).
- `tasks/DECISIONS.md` — the rules we locked while designing the experiment (how quality is
  weighted, when to flag a "critical" finding, why Quarry keys are lower-confidence, etc.).
- `docs/superpowers/specs/` and `docs/superpowers/plans/` — the detailed design + build plan.

---

## PART 6 — What to ask Claude

Good questions to ask after pasting this:
- "Explain [any term above] like I'm not a security expert."
- "What does the cost result actually prove, and what does it NOT prove?"
- "Walk me through what grading one task involves and why it has to be me."
- "If the quality grading comes back a wash on Engel but ideal wins on Quarry, what's the verdict?"
- "What's the cheapest next step, and what would make us stop?"

Current decision point: the cost savings are confirmed (29–67% fewer tokens). The only
thing left to decide go/no-go is the **quality grading** — whether the cheaper (ideal) arm
still found the real issues. That grading is the owner's call because it needs someone who
knows the two codebases.
