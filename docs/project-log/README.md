# Project log — consolidated archive

One place for everything this project has produced: purpose, method, every experiment,
every number, where the raw data lives. Written so that when the experimentation is
done, the data is understandable and workable without re-reading the whole git history.

Computed from the real artifacts (run JSONs + grading sheets), not from memory.
Last updated: 2026-07-02.

## Read in this order

| file | what it is |
|---|---|
| [00-purpose.md](00-purpose.md) | What we're building, the bet being tested, why we run an experiment before building |
| [01-methodology.md](01-methodology.md) | The experimental design and the discipline rules that make the results trustworthy |
| [02-phase0.md](02-phase0.md) | Phase 0 — the three-arm go/no-go experiment: purpose, setup, results, verdict |
| [03-phase1.md](03-phase1.md) | Phase 1 — automating the scoping (the planner): purpose, components, milestone-1 results |
| [04-refactor-fix.md](04-refactor-fix.md) | The refactor task-boundary bug: diagnosis, fix, verification |
| [05-data.md](05-data.md) | ALL numeric results in one place (cost + quality, every arm, every task) |
| [06-artifacts-map.md](06-artifacts-map.md) | Where every file, run artifact, and code module lives |
| [07-timeline.md](07-timeline.md) | Chronological log of what happened when |
| [08-open-items.md](08-open-items.md) | Carried-forward items post-M2 (gate upgrade, file-deselection question) |
| [09-milestone2.md](09-milestone2.md) | Phase 1 Milestone 2 — symbol slicing: mechanism finding, PASS verdict, all numbers |

## The one-paragraph version

We are building an app that runs a team of AI agents to do coding work, where the bet is
**give each agent only the relevant slice of code, not the whole codebase.** Before
building it, we ran an experiment to test whether that bet is true: does curated context
match "dump everything" quality at lower cost? **Phase 0** proved it does, using a human
to curate (5/6 clean wins). **Phase 1** is automating the curation with a planner;
milestone 1 showed the planner reproduces the *quality* but over-scopes on *cost* (a
qualified pass), and along the way surfaced and fixed a task-boundary bug. **Milestone 2**
(symbol-level slicing) PASSED its frozen bar: 21% aggregate execution-token cut with
quality not degraded — by cutting hard where a task's relevant code is localized and
honestly refusing where whole-file reasoning is needed. The conditional is the finding.

## Relationship to other docs

This folder **consolidates** and is the canonical reference. Source docs it draws from,
kept for provenance:
- `docs/superpowers/specs/` + `plans/` — original Phase 0 design + build plan
- `docs/superpowers/phase1/00-04*.md` — Phase 1 carryover, design decisions, milestone-1
  result, refactor fix (the detailed engineering records)
- `tasks/DECISIONS.md` — the frozen authoring rules (quoted in 01-methodology)
- `HANDOFF.md`, `CONTEXT_FOR_CLAUDE.md` — plain-English intros (audience: non-technical)
