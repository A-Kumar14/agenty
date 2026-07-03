# 06 — Artifacts and code map

Where everything lives. Repo root: `/Users/arsshkumar/agenty-main`, branch
`phase0-slice`. Python + `uv`; `uv run pytest -q` → **103 passed** (1 skipped live-smoke,
1 deselected) as of 2026-07-02. No git remote; nothing pushed.

## Code — `agenty/` (the harness + planner)

| module | responsibility |
|---|---|
| `models.py` | data shapes: FileRef, CodeFile, ContextBundle, Finding/Proposal, NodeOutput/ProposalOutput, Subgoal, GoalTree, Edge |
| `goaltree.py` | load/validate a task's flowchart (DAG, single sink), topological order |
| `taskinputs.py` | `load_task` — reads a task folder for the requested arms; `tree_name` selects tree.json vs tree_p.json (arm P) |
| `bundle.py` | `assemble_bundle` (arm-B/P scoping) + `render_prompt` (the single path the model reads) |
| `context.py` | arm dispatcher: A=dump loader, C=ideal loader, B/P=curated logic |
| `runner.py` | one node → Claude via `messages.parse`, retries+backoff, non-ASCII-key preflight |
| `experiment.py` | `run_cell` / `run_matrix` — resumable grid runner, live per-node logging |
| `persist.py` | write each cell to `runs/<task>/<arm>/run<N>.json` |
| `prices.py` | token → USD |
| `tokensplit.py` | file-input vs upstream-input token split (model-aware) |
| `grading.py` | blind, shuffled grading-sheet export + `rejoin_grades` |
| `parse_grades.py` | parse filled GRADE lines (bracket `1:[x]` AND bare `1:x` forms) |
| `gate.py` | Rule A: quality bands, cost medians, per-task + portfolio verdict |
| `llmcall.py` | shared structured-output call + usage accumulator (roles + planner) |
| `staticgraph.py` | **D3 extractor** — import/call graph, tri-state caller status, `file_skeleton` |
| `roles.py` | **D2 role assignment** — LLM roles grounded on graph+skeleton; liveness code-derived |
| `planner.py` | **the planner** — LLM scoper + code-enforced R3/D1/J2 + liveness annotation + refactor-constraint injection |
| `behavior_gate.py` | frozen behavior-preservation gate (structural; the M2 regression check) |
| `orchestrator.py`, `record.py`, `main.py` | earlier Phase-0-slice plumbing |

Tests mirror modules in `tests/` (20 test files). Guardrail tests to know:
`test_staticgraph::test_decorator_registration_is_unknown_dynamic` (tri-state),
`test_roles::test_llm_schema_cannot_express_liveness`, `test_behavior_gate` (the frozen
refactor gate), `test_planner` D1 + injection tests.

## Task definitions — `tasks/<task>/` (6 folders, committed)

Each has: `meta.json` (type + repo_root), `tree.json` (agent flowchart), `arm_a_files.json`
(dump set), `arm_c.json` (ideal per-node context), `ground_truth.json` (frozen answer
key), `checklist.json` (frozen grading items). Planner runs add `tree_p.json` +
`planner_log.json` (gitignored, stochastic). `tasks/DECISIONS.md` = frozen authoring rules.

## Run artifacts (gitignored — regenerable, but the grades are the record)

| path | what |
|---|---|
| `runs/<task>/{A,B,C,P}/run<N>.json` | every node's output + token counts, per cell |
| `runs_fix/<task>/P/run<N>.json` | post-refactor-fix verification runs |
| `grading/<task>.md` + `.key.json` | Stage-1 A+C blind sheets + hidden arm map |
| `grading_b/`, `grading_p/`, `grading_pfix/` | Stage-2 B, Phase-1 P, and post-fix blind sheets |

## Documentation

| path | audience / purpose |
|---|---|
| `docs/project-log/` | **this consolidated archive** (canonical) |
| `docs/superpowers/specs/`, `plans/` | original Phase 0 design + build plan |
| `docs/superpowers/phase1/00–03` | Phase 1 engineering records (carryover, design decisions, M1 result, refactor fix) |
| `tasks/DECISIONS.md` | frozen methodology rules |
| `HANDOFF.md`, `CONTEXT_FOR_CLAUDE.md` | plain-English intros (non-technical audience) |
| `plan.md` | the original 3-phase plan |

## Scripts — `scripts/`

- `plan_all.py` — run the planner over all 6 tasks (writes tree_p.json + logs).
- `verify_refactor_fix.py` — the refactor-fix step-5 verification run.

(Inline `python -c` snippets kept hitting zsh comment/paren parse errors — prefer scripts.)
