# Phase 0 Vertical Slice — Design

Date: 2026-06-23
Status: approved, pre-implementation
Parent: `plan.md` (Phase 0)

## Purpose

Build the thinnest end-to-end path that runs the hand-written Engel security
goal-tree through Arm B (curated typed handoffs), validates each node's output,
and logs tokens / cost / timing per node to JSONL. This derisks the hard parts of
the product — Agent SDK integration, ContextBundle assembly, and the
no-raw-transcript invariant — before any baseline arms, planner, interview,
gates, or UI exist.

## What the slice can and cannot prove

The slice proves **plumbing**, not the thesis.

In scope as a pass signal:
- SDK calls work and return structured output.
- Bundles assemble from edges and scoped file refs.
- Output validates against the declared schema.
- Tokens / cost / timing are recorded per node.
- The invariant holds in code: no node's prompt contains another node's raw
  output or transcript.

Explicitly **not** a pass signal:
- "The findings look good." There is no baseline to beat in Arm B alone, so a
  clean run emitting plausible findings is not evidence that curation helps.

**The plan's kill condition cannot fire here.** It fires only once Arms A (dump)
and C (hand-curated) exist for comparison. Hold this line so a pipeline that
merely runs does not feel like thesis validation.

## Scope boundaries

In: one hand-written goal-tree, Arm B only, findings-only output (no repo
mutation), sequential execution, JSONL run records.

Out (deferred to later phases): planner, interview mode, Gate 1 / Gate 2,
quality judge / scoring, Arms A and C, concurrency, repo mutation / applied
fixes, any UI, any database.

## Highest-uncertainty dependency — resolve first

**RISK: Claude Agent SDK package string and structured-output mechanism are
unconfirmed.** This is the single highest-uncertainty dependency in the slice.
`runner.py` and its tests both encode assumptions about this surface.

Resolution step (do this before writing `runner.py` or any runner test):

- [ ] Install the SDK; confirm the exact package string (`claude-agent-sdk` per
      plan, but verify).
- [ ] Confirm a structured-output API exists (model returns JSON matching a
      Pydantic schema) and identify how it is invoked.
- [ ] Confirm token usage fields are present on `ResultMessage` (and/or
      `AssistantMessage`) for per-node accounting.
- [ ] Write the Tier 4 smoke test against whatever the real surface turns out to
      be.

If this API is not what the plan assumed, `runner.py` changes shape. Resolve it
first.

## Orchestration model

Each node is an **independent SDK `query()`** with a prompt this codebase builds.
Nodes are coordinated by the Python orchestrator loop; they are not subagents
spawned by a parent agent.

Consequence: `ResultMessage` yields clean per-node token counts directly. **No
in-process hooks are needed for accounting** — hooks only matter when a single
agent spawns its own children, which the slice deliberately does not do.

Consequence: the invariant holds **by construction** — independent queries share
no transcript, so there is nothing to leak between nodes. Testing the invariant
therefore reduces to testing `assemble_bundle`, which is where the hardest tests
live.

## Module layout

```
agenty/
  models.py        # Pydantic models (below)
  goaltree.py      # load + validate hand-written DAG JSON, topo-sort
  bundle.py        # assemble ContextBundle for a ready node from its edges  [thesis-critical]
  runner.py        # SDK call: bundle -> prompt -> query() -> parse NodeOutput -> usage
  orchestrator.py  # topo loop: ready -> assemble -> run -> validate -> store -> unblock
  record.py        # JSONL run records, token/cost/timing per node
  main.py          # entrypoint: load engel security tree, run, write run log
trees/
  engel_security.json
tests/
runs/              # JSONL output, gitignored
pyproject.toml     # uv
```

Each module has one job and is testable alone. `bundle.py` is thesis-critical and
gets the hardest tests.

## Data models (Pydantic v2)

```python
class FileRef(BaseModel):
    path: str
    symbols: list[str] = []        # specific funcs/classes; empty = whole file
    reason: str                    # why this node needs it

class ContextBundle(BaseModel):
    task: str                      # scoped subgoal text
    code_context: list[FileRef]
    upstream_findings: list[str]   # edge-selected fields from deps, already curated
    constraints: list[str]

class Finding(BaseModel):
    id: str
    title: str
    severity: Literal["low", "med", "high", "crit"]
    location: str                  # file:line or symbol
    evidence: str                  # quote from code
    proposed_fix: str

class NodeOutput(BaseModel):
    findings: list[Finding]
    summary: str                   # short curated digest an edge may forward

class Edge(BaseModel):
    from_id: str
    to_id: str
    select: list[str]              # whole upstream field names that flow (e.g. ["summary"])

class Subgoal(BaseModel):
    id: str
    description: str
    depends_on: list[str]
    agent_type: str                # selects model
    code_context: list[FileRef]    # static scoped refs for this node
    constraints: list[str]
    output: NodeOutput | None = None

class GoalTree(BaseModel):
    goal: str
    subgoals: list[Subgoal]
    edges: list[Edge]
```

Decisions:
- Edge `select` carries **whole named fields only** for the slice (`"summary"`,
  `"findings"`). No field-path extractor yet.
- `summary` exists so a downstream node can receive a curated digest instead of
  the full findings list when the edge selects it.
- Output is findings-only; the repo is never mutated.

Run-record schema gains an optional `known_vuln_id` slot so found-vs-missed
recall against a ground-truth set is countable when the judge lands later (see
Confounds).

## Node status

Each node resolves to one of:
- `ok` — ran, output validated.
- `failed` — node itself raised or its output failed validation after one retry.
- `skipped` — a hard dependency is `failed`, so the node is not run on empty
  context.

A node failure is **non-fatal**: record it, mark the node, continue the run.
Partial data beats a dead run.

## The Engel security DAG

Hand-written `trees/engel_security.json`. Five nodes, fan-out then fan-in so both
edge directions exercise the invariant.

```
recon ──┬─> sec_secrets ───┐
        ├─> sec_injection ──┼─> synthesize
        └─> sec_authinput ──┘
```

| node | agent_type | code_context (scoped) | depends_on | incoming edge select |
|---|---|---|---|---|
| recon | haiku | `main.py`, `api/routes.py`, `core/config.py` | — | — |
| sec_secrets | sonnet | `core/config.py`, `.env.example`, `services/twilio_verify.py` | recon | recon → `summary` |
| sec_injection | sonnet | `db.py`, `models.py`, `services/vector_service.py`, `schemas.py` | recon | recon → `summary` |
| sec_authinput | sonnet | `api/waitlist.py`, `api/routes.py`, `services/twilio_verify.py` | recon | recon → `summary` |
| synthesize | haiku | — | sec_secrets, sec_injection, sec_authinput | each → `findings` |

Mechanics:
- recon emits a curated `summary` inventory (entry points, secret handling, query
  sites, external calls). The three analysis nodes receive **only that summary**
  plus their own scoped files — never recon's raw transcript. Upstream invariant.
- Each analysis node emits real `Finding`s for its area.
- synthesize receives **only the `findings` lists** from the three analysis nodes
  — not their `summary` or reasoning. Fan-in invariant. synthesize stays dumb:
  collect and lightly merge, **no cross-agent dedup** (that is a quality feature,
  out of slice).

Target repo: `/Users/arsshkumar/projects/engel/backend`.

## Orchestrator loop

```
order = TopologicalSorter(dag).static_order()   # graphlib stdlib
for node in order:
    if any hard dep is failed:
        mark node skipped; record; continue
    bundle = assemble_bundle(node, completed_outputs, edges)
    try:
        output, usage = run_node(node, bundle)     # one retry on validation fail
        validate output against NodeOutput
        completed_outputs[node.id] = output
        mark ok
    except:
        mark failed
    record(node, bundle, output_or_none, usage_or_none, timing, status)
```

Sequential. No networkx, no concurrency in the slice.

## Bundle assembly — thesis-critical

`assemble_bundle(node, completed_outputs, edges)`:
- `task` = node.description
- `code_context` = node's scoped FileRefs, resolved by reading exactly those
  files (or named symbols) from the Engel repo. Nothing else.
- `upstream_findings` = for each incoming edge, pull **only** the `edge.select`
  whole fields off the completed dependency output. Whole-field select.
- `constraints` = node.constraints

Hard rule, asserted in code and tests: the dependency's full `NodeOutput` /
transcript never enters the bundle. Only selected fields. A `select` naming a
field that does not exist on the dependency output is an explicit error, not a
silent empty.

## Token accounting and run records

Per node record: `node_id`, `status`, `model`, `input_tokens`,
`output_tokens`, `cost_usd`, `wall_clock_s`, `validation_retries`,
`known_vuln_id` (optional). Cost = tokens × a hardcoded per-model price table
(updatable constants).

One JSONL line per node plus one run-summary line (`run_id`, total tokens, total
cost, total wall-clock) appended to `runs/<run_id>.jsonl`. pandas reads it later.
`runs/` is gitignored.

## Testing

pytest, matching Engel's own test setup.

### Tier 1 — `bundle.py`, thesis-critical (no network)
- **Leakage / sentinel test (the heart of the invariant):** a completed `recon`
  output carries a long unique sentinel token in its non-selected fields. Assert
  that sentinel appears **nowhere** in the serialized `sec_secrets` bundle.
  Catches the failure mode where the whole dep object is later passed through
  "for convenience" even though the selected field happens to match.
- `sec_secrets` bundle contains **only** `recon.summary`; recon's `findings` and
  other raw fields are **absent** (assert absence, not just presence).
- `synthesize` bundle contains **only** the three analysis nodes' `findings`,
  none of their `summary` or internal text.
- Edge `select` naming a missing field → explicit error.
- `code_context` reads only the node's scoped FileRefs — assert no other Engel
  file path appears in the bundle.

### Tier 2 — graph + models (no network)
- `goaltree.py` loads `engel_security.json`, validates, topo-sorts to a legal
  order (recon first, synthesize last).
- Cycle / dangling `depends_on` / dangling edge endpoint → rejected at load.
- Pydantic: `NodeOutput` round-trips; malformed agent output fails validation.

### Tier 3 — orchestrator with a fake runner (no network)
- Stub `run_node` returns canned `NodeOutput` → full loop runs, `completed_outputs`
  populated in topo order, one JSONL record per node plus a summary line.
- **Node itself raises:** that node marked `failed`, run continues, synthesize
  still runs with partial input, record shows `status: failed`.
- **Dependency fails (the path that actually happens):** stub `recon` to fail →
  assert the three analysis nodes are marked `skipped` (not run on empty
  context, not crashed into), and synthesize runs over whatever survived. This is
  a distinct path from "node itself raised."

### Tier 4 — one real SDK smoke test (network, `@pytest.mark.live`, off by default)
- Run `recon` alone against real Engel via real `query()` → returns parseable
  `NodeOutput`; `ResultMessage` usage tokens > 0 recorded. Assert against
  **recon's actual contract**: `summary` is **non-empty and substantive** (recon
  feeds `summary` downstream, not findings). Confirms the structured-output path
  produces the shape downstream code assumes — not merely that something
  parseable came back. (A node whose contract is findings — any analysis node —
  would instead assert `findings` non-empty with a first `Finding` validating and
  a non-empty `location`; do not assert findings on recon.)

Tiers 1–3 are deterministic and are the gate for "slice works." Tier 4 confirms
reality. No quality / judge tests in the slice.

## Confounds and watch-items (notes for scaling past the slice)

- **Hand-authored tree = the author as curator.** The scoping in
  `engel_security.json` encodes a prior about where vulns live. Tuned well, Arm B
  wins by construction. In the full experiment the scoping must come from the
  planner, not by hand, or the experiment measures vuln intuition rather than the
  system.
- **recon's `summary` is a second curation surface.** A thin summary can starve
  the analysis nodes even when their files are in scope. Watch it.
- **Curation can hurt recall.** Scoped files mean an analysis node can miss a vuln
  in a file it was not routed, one the dump arm would catch. Recall, not token
  count, is the real risk to the thesis. Cheap affordance now: plant one or two
  known vulns in a throwaway Engel copy as ground truth, and keep the record
  schema able to hold found-vs-missed (`known_vuln_id`) against a known set for
  when the judge lands.
- **Ground-truth isolation.** Planted vulns live in a throwaway Engel copy used
  only once the judge exists; they are never named in any node's task, context,
  or constraints (or recon will sign-post them and the analysis nodes find them
  because they were told, not because curation worked). The slice's live run uses
  the clean repo. Skipping this turns the recall affordance into another confound.

## Build order

1. Resolve the SDK surface (the checkboxed risk above). **First.**
2. `models.py`.
3. `bundle.py` + Tier 1 tests (the thesis-critical unit and its hardest tests —
   pulled forward; needs only models, a fake completed output, and a fake edge
   list, not the DAG loader).
4. `goaltree.py` + Tier 2 tests.
5. `record.py`.
6. `runner.py` + Tier 4 smoke (now safe — SDK surface known).
7. `orchestrator.py` + Tier 3 tests.
8. `trees/engel_security.json`, `main.py`, one full live run.
