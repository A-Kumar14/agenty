# Phase 0 Vertical Slice Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run a hand-written 5-node Engel security goal-tree end-to-end through Arm B (curated typed handoffs), validate each node's output, and log tokens/cost/timing per node to JSONL.

**Architecture:** Each node is an independent Claude Agent SDK `query()` whose prompt is built entirely from a `ContextBundle` assembled by the edges. Nodes are coordinated by a sequential topo-sort orchestrator. The no-raw-transcript invariant holds by construction (independent queries share no transcript) and is enforced/tested in `bundle.py`. Output is findings-only; the repo is never mutated.

**Tech Stack:** Python 3.12+, uv, Pydantic v2, Claude Agent SDK, pytest, graphlib (stdlib). JSONL run records (pandas reads later).

**Spec:** `docs/superpowers/specs/2026-06-23-phase0-vertical-slice-design.md`

**Target repo (read-only):** `/Users/arsshkumar/projects/engel/backend`

---

## File Structure

```
agenty/
  __init__.py
  models.py        # Pydantic: FileRef, ContextBundle, Finding, NodeOutput, Edge, Subgoal, GoalTree, RunRecord
  bundle.py        # assemble_bundle() — thesis-critical; only selected fields + scoped files
  goaltree.py      # load_tree(), topological_order(); validates cycles/dangling refs
  prices.py        # per-model USD price table + cost_usd()
  record.py        # NodeRecord/RunSummary + JSONL writer
  runner.py        # run_node(): bundle -> prompt -> query() -> NodeOutput + usage
  orchestrator.py  # run_tree(): topo loop, status (ok/failed/skipped), records
  main.py          # entrypoint: load engel tree, run, write run log
trees/
  engel_security.json
tests/
  test_models.py
  test_bundle.py
  test_goaltree.py
  test_record.py
  test_runner_live.py     # @pytest.mark.live
  test_orchestrator.py
runs/                     # gitignored
pyproject.toml
SDK_NOTES.md              # findings from Task 0
```

`bundle.py` is thesis-critical and gets the hardest tests. Files that change together live together; one responsibility each.

---

### Task 0: Scaffold + resolve the SDK surface (setup, not TDD)

This is the highest-uncertainty dependency. `runner.py` and its tests encode assumptions about the SDK, so resolve it before writing them. Not test-driven — it is discovery + a decision gate.

**Files:**
- Create: `pyproject.toml`, `agenty/__init__.py`, `SDK_NOTES.md`
- Modify: `.gitignore` (already has `runs/`, `__pycache__/`, `*.pyc`, `.venv/`, `.env`)

- [ ] **Step 1: Initialize uv project and dependencies**

```bash
cd /Users/arsshkumar/agenty-main
uv init --no-readme --python 3.12 .
uv add pydantic
uv add --dev pytest
uv add claude-agent-sdk          # verify this is the real package string in Step 3
```

If `claude-agent-sdk` does not resolve, search the alternatives and record which one worked in `SDK_NOTES.md`:

```bash
uv pip index versions claude-agent-sdk 2>&1 | head -5 || true
uv pip index versions claude_agent_sdk 2>&1 | head -5 || true
uv pip index versions anthropic 2>&1 | head -5 || true
```

- [ ] **Step 2: Make `agenty/` a package**

Create `agenty/__init__.py`:

```python
"""Phase 0 vertical slice: curated typed-handoff multi-agent runner."""
```

- [ ] **Step 3: Probe the SDK surface and record findings**

Write a throwaway probe at `scratch_probe.py` (delete after) that imports the SDK and prints the relevant surface. Adapt import names to whatever installed:

```python
import asyncio
import claude_agent_sdk as sdk   # adjust to the real module name

print("dir:", [x for x in dir(sdk) if not x.startswith("_")])
# Looking for: query(), an options/client type, message types with .usage

async def main():
    # Minimal call — adjust to the real API discovered above.
    async for msg in sdk.query(prompt="Reply with the single word: ok"):
        print(type(msg).__name__, getattr(msg, "usage", None))

asyncio.run(main())
```

```bash
uv run python scratch_probe.py
```

- [ ] **Step 4: Write `SDK_NOTES.md` and tick the spec checkboxes**

Record, with exact names, in `SDK_NOTES.md`:
1. The package string that installed (e.g. `claude-agent-sdk`) and the import module name.
2. How to get structured/JSON output matching a Pydantic schema — the exact API (e.g. a `system_prompt` forcing JSON + manual `model_validate_json`, or a native structured-output option). If no native structured output exists, the plan's approach is: instruct JSON-only in the system prompt and `NodeOutput.model_validate_json()` the text, retry once on failure.
3. Which message type carries token usage and the field names (e.g. `ResultMessage.usage["input_tokens"]` / `["output_tokens"]`). Record the exact path.
4. How the model is selected per call (the option name, e.g. `model=`).

Then tick the four checkboxes in the spec's "Highest-uncertainty dependency" section.

- [ ] **Step 5: Clean up and commit**

```bash
rm scratch_probe.py
git add pyproject.toml uv.lock agenty/__init__.py SDK_NOTES.md .gitignore
git commit -m "chore: scaffold uv project, resolve Agent SDK surface"
```

**Decision gate:** if no structured-output path and no usage fields exist on any message type, stop and report — `runner.py` cannot be built as designed. (Expected: both exist; proceed.)

---

### Task 1: Data models

**Files:**
- Create: `agenty/models.py`
- Test: `tests/test_models.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_models.py
import pytest
from pydantic import ValidationError

from agenty.models import (
    FileRef, CodeFile, ContextBundle, Finding, NodeOutput, Edge, Subgoal, GoalTree,
)


def test_context_bundle_carries_resolved_content():
    # The bundle is self-contained: code_context holds file CONTENT, not bare refs,
    # so render has a single source and the leakage tests cover what the model sees.
    b = ContextBundle(
        task="t",
        code_context=[CodeFile(path="a.py", reason="r", content="X=1")],
        upstream_findings=["summary text"],
        constraints=["c"],
    )
    assert b.code_context[0].content == "X=1"


def test_node_output_round_trips():
    out = NodeOutput(
        findings=[
            Finding(
                id="F1", title="Hardcoded key", severity="high",
                location="core/config.py:12", evidence="API_KEY = 'sk-...'",
                proposed_fix="Load from env.",
            )
        ],
        summary="One secret found in config.",
    )
    restored = NodeOutput.model_validate_json(out.model_dump_json())
    assert restored == out


def test_malformed_node_output_fails_validation():
    # Bad severity value should be rejected.
    with pytest.raises(ValidationError):
        NodeOutput.model_validate(
            {"findings": [{"id": "F1", "title": "x", "severity": "spicy",
                           "location": "a:1", "evidence": "e", "proposed_fix": "f"}],
             "summary": "s"}
        )


def test_subgoal_defaults_output_none():
    sg = Subgoal(id="recon", description="map surface", depends_on=[],
                 agent_type="haiku", code_context=[], constraints=[])
    assert sg.output is None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_models.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'agenty.models'`

- [ ] **Step 3: Write minimal implementation**

```python
# agenty/models.py
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

Severity = Literal["low", "med", "high", "crit"]
Status = Literal["ok", "failed", "skipped"]


class FileRef(BaseModel):
    path: str
    symbols: list[str] = []      # specific funcs/classes; empty = whole file
    reason: str                  # why this node needs it


class CodeFile(BaseModel):
    path: str
    reason: str
    content: str                 # resolved file content; bundle is self-contained


class ContextBundle(BaseModel):
    task: str
    code_context: list[CodeFile]   # resolved content, NOT bare refs — what the model sees
    upstream_findings: list[str]
    constraints: list[str]


class Finding(BaseModel):
    id: str
    title: str
    severity: Severity
    location: str
    evidence: str
    proposed_fix: str


class NodeOutput(BaseModel):
    findings: list[Finding]
    summary: str


class Edge(BaseModel):
    from_id: str
    to_id: str
    select: list[str]            # whole upstream field names that flow


class Subgoal(BaseModel):
    id: str
    description: str
    depends_on: list[str]
    agent_type: str              # selects model
    code_context: list[FileRef]
    constraints: list[str]
    output: NodeOutput | None = None


class GoalTree(BaseModel):
    goal: str
    subgoals: list[Subgoal]
    edges: list[Edge]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_models.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add agenty/models.py tests/test_models.py
git commit -m "feat: pydantic data models for goal tree and findings"
```

---

### Task 2: Bundle assembly (thesis-critical)

`assemble_bundle` needs only `models`, a fake completed-output dict, and a fake edge list — no DAG loader. This is the highest-information unit; its tests come early. Reads scoped files from the Engel repo via a `repo_root` argument (so tests can point at a fixture dir).

**Files:**
- Create: `agenty/bundle.py`
- Test: `tests/test_bundle.py`

- [ ] **Step 1: Write the failing tests (the hard ones)**

The leakage tests assert against `render_prompt(bundle)` — the single string the model actually receives — not just the bundle object, and they place the sentinel in a field that *could* be dragged along (the whole dep output), so a regression that forwards the raw object would fail them.

```python
# tests/test_bundle.py
import json
import pytest

from agenty.models import FileRef, Finding, NodeOutput, Edge, Subgoal
from agenty.bundle import assemble_bundle, render_prompt, BundleError


def _write_repo(tmp_path):
    (tmp_path / "core").mkdir()
    (tmp_path / "core" / "config.py").write_text("API_KEY = 'sk-LEAK'\n")
    (tmp_path / "db.py").write_text("QUERY = 'SELECT 1'\n")
    return tmp_path


def test_leakage_nonselected_fields_never_reach_what_model_sees(tmp_path):
    # Sentinel lives in dep fields that are NOT selected (findings + a summary
    # substring). The edge selects only `summary`. Assert the sentinel reaches
    # neither the bundle nor the rendered prompt the model is fed. This fails if
    # anyone later forwards the whole dep object "for convenience".
    sentinel = "ZZZ_RAW_TRANSCRIPT_SENTINEL_8f3a1c_NEVER_FORWARD"
    repo = _write_repo(tmp_path)
    node = Subgoal(id="sec_secrets", description="find secrets", depends_on=["recon"],
                   agent_type="sonnet",
                   code_context=[FileRef(path="core/config.py", reason="secrets")],
                   constraints=["do not edit code"])
    recon = NodeOutput(
        findings=[Finding(id="R1", title=sentinel, severity="low",
                          location="x:1", evidence=sentinel, proposed_fix=sentinel)],
        summary="Entry points: /waitlist. DB via sqlalchemy.",   # clean: no sentinel
    )
    edges = [Edge(from_id="recon", to_id="sec_secrets", select=["summary"])]

    bundle = assemble_bundle(node, {"recon": recon}, edges, repo_root=repo)

    assert sentinel not in bundle.model_dump_json()
    assert sentinel not in render_prompt(bundle)   # what the model actually sees


def test_only_the_literal_summary_string_flows_not_findings(tmp_path):
    repo = _write_repo(tmp_path)
    node = Subgoal(id="sec_secrets", description="find secrets", depends_on=["recon"],
                   agent_type="sonnet",
                   code_context=[FileRef(path="core/config.py", reason="secrets")],
                   constraints=[])
    recon = NodeOutput(findings=[Finding(id="R1", title="RAW-FINDING-TITLE",
                       severity="low", location="x:1", evidence="raw", proposed_fix="raw")],
                       summary="THE-SUMMARY")
    edges = [Edge(from_id="recon", to_id="sec_secrets", select=["summary"])]

    bundle = assemble_bundle(node, {"recon": recon}, edges, repo_root=repo)

    assert any("THE-SUMMARY" in f for f in bundle.upstream_findings)
    assert all("RAW-FINDING-TITLE" not in f for f in bundle.upstream_findings)
    assert "RAW-FINDING-TITLE" not in render_prompt(bundle)


def test_synthesize_gets_findings_as_lossless_json_not_summary(tmp_path):
    # findings-forwarding edges must keep findings as structured data, so a
    # downstream node can parse them — not flattened to lossy prose.
    repo = _write_repo(tmp_path)
    node = Subgoal(id="synthesize", description="merge", depends_on=["sec_secrets"],
                   agent_type="haiku", code_context=[], constraints=[])
    dep = NodeOutput(findings=[Finding(id="S1", title="real finding", severity="high",
                     location="core/config.py:1", evidence="API_KEY", proposed_fix="env")],
                     summary="INTERNAL-REASONING-DO-NOT-FORWARD")
    edges = [Edge(from_id="sec_secrets", to_id="synthesize", select=["findings"])]

    bundle = assemble_bundle(node, {"sec_secrets": dep}, edges, repo_root=repo)

    joined = "\n".join(bundle.upstream_findings)
    # the forwarded text parses back into Finding-shaped dicts (lossless)
    parsed = json.loads(joined)
    assert parsed[0]["location"] == "core/config.py:1"
    assert parsed[0]["severity"] == "high"
    # summary (non-selected) never flows
    assert "INTERNAL-REASONING-DO-NOT-FORWARD" not in render_prompt(bundle)


def test_missing_selected_field_is_explicit_error(tmp_path):
    repo = _write_repo(tmp_path)
    node = Subgoal(id="sec_secrets", description="x", depends_on=["recon"],
                   agent_type="sonnet", code_context=[], constraints=[])
    recon = NodeOutput(findings=[], summary="s")
    edges = [Edge(from_id="recon", to_id="sec_secrets", select=["nonexistent_field"])]

    with pytest.raises(BundleError):
        assemble_bundle(node, {"recon": recon}, edges, repo_root=repo)


def test_only_scoped_files_are_embedded(tmp_path):
    repo = _write_repo(tmp_path)   # contains core/config.py AND db.py
    node = Subgoal(id="sec_secrets", description="x", depends_on=[],
                   agent_type="sonnet",
                   code_context=[FileRef(path="core/config.py", reason="secrets")],
                   constraints=[])

    bundle = assemble_bundle(node, {}, [], repo_root=repo)

    paths = [cf.path for cf in bundle.code_context]
    assert paths == ["core/config.py"]
    assert "API_KEY = 'sk-LEAK'" in bundle.code_context[0].content   # scoped file IS embedded
    # db.py (not scoped) appears nowhere in what the model sees
    assert "SELECT 1" not in render_prompt(bundle)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_bundle.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'agenty.bundle'`

- [ ] **Step 3: Write minimal implementation**

```python
# agenty/bundle.py
from __future__ import annotations

import json
from pathlib import Path

from agenty.models import CodeFile, ContextBundle, Edge, NodeOutput, Subgoal


class BundleError(Exception):
    """Raised when an edge selects a field that does not exist on the dependency."""


def _select_field(dep_id: str, output: NodeOutput, field: str) -> str:
    if not hasattr(output, field):
        raise BundleError(
            f"edge from {dep_id} selects '{field}', not a field of NodeOutput"
        )
    value = getattr(output, field)
    if field == "summary":
        return value
    if field == "findings":
        # Forward findings as LOSSLESS JSON so a downstream node gets structured
        # data it can parse — not a lossy prose digest. Only the findings field
        # flows; the dep's summary/reasoning never does.
        return json.dumps([f.model_dump() for f in value])
    # Any other whole field: stringify defensively.
    return str(value)


def assemble_bundle(
    node: Subgoal,
    completed_outputs: dict[str, NodeOutput],
    edges: list[Edge],
    repo_root: str | Path,
) -> ContextBundle:
    """Build a node's ContextBundle from ONLY its scoped files and edge-selected
    upstream fields. The dependency's full NodeOutput never enters the bundle, and
    file content is embedded here so the bundle is the single source for the model."""
    repo_root = Path(repo_root)
    upstream: list[str] = []
    for edge in edges:
        if edge.to_id != node.id:
            continue
        dep_out = completed_outputs.get(edge.from_id)
        if dep_out is None:
            continue
        for field in edge.select:
            upstream.append(_select_field(edge.from_id, dep_out, field))

    code: list[CodeFile] = []
    for ref in node.code_context:
        # Whole-file read for the slice; symbol-level slicing deferred.
        content = (repo_root / ref.path).read_text()
        code.append(CodeFile(path=ref.path, reason=ref.reason, content=content))

    return ContextBundle(
        task=node.description,
        code_context=code,
        upstream_findings=upstream,
        constraints=list(node.constraints),
    )


def render_prompt(bundle: ContextBundle) -> str:
    """The SINGLE assembly path: turn a bundle into the exact string the model
    sees. Reads ONLY from the bundle — never the disk, never an agent output.
    The leakage tests run against this output."""
    parts = [f"TASK:\n{bundle.task}"]
    if bundle.constraints:
        parts.append("CONSTRAINTS:\n" + "\n".join(f"- {c}" for c in bundle.constraints))
    if bundle.upstream_findings:
        parts.append(
            "UPSTREAM (curated — assume nothing beyond this):\n"
            + "\n".join(bundle.upstream_findings)
        )
    for cf in bundle.code_context:
        parts.append(f"FILE {cf.path} (reason: {cf.reason}):\n```\n{cf.content}\n```")
    return "\n\n".join(parts)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_bundle.py -v`
Expected: PASS (5 passed)

- [ ] **Step 5: Commit**

```bash
git add agenty/bundle.py tests/test_bundle.py
git commit -m "feat: thesis-critical bundle assembly with leakage tests"
```

---

### Task 3: Goal tree loader + the Engel tree

**Files:**
- Create: `agenty/goaltree.py`, `trees/engel_security.json`
- Test: `tests/test_goaltree.py`

- [ ] **Step 1: Author the Engel security tree**

Create `trees/engel_security.json`:

```json
{
  "goal": "Security pass over the Engel waitlist backend.",
  "subgoals": [
    {
      "id": "recon",
      "description": "Map the attack surface of this FastAPI backend: list HTTP entry points, how secrets/config are loaded, where DB and vector queries are built, and which external services are called. Produce a concise inventory in `summary`. Do not enumerate full vulnerabilities yet.",
      "depends_on": [],
      "agent_type": "haiku",
      "code_context": [
        {"path": "app/main.py", "symbols": [], "reason": "app wiring and entry points"},
        {"path": "app/api/routes.py", "symbols": [], "reason": "route registration"},
        {"path": "app/core/config.py", "symbols": [], "reason": "secret/config loading"}
      ],
      "constraints": ["Findings-only; never modify code.", "Keep the inventory under 300 words."]
    },
    {
      "id": "sec_secrets",
      "description": "Find secret-handling and credential-exposure vulnerabilities (hardcoded keys, secrets in logs, insecure defaults, secrets returned to clients).",
      "depends_on": ["recon"],
      "agent_type": "sonnet",
      "code_context": [
        {"path": "app/core/config.py", "symbols": [], "reason": "where secrets are read"},
        {"path": ".env.example", "symbols": [], "reason": "expected secret names"},
        {"path": "app/services/twilio_verify.py", "symbols": [], "reason": "uses credentials"}
      ],
      "constraints": ["Findings-only; never modify code.", "Quote the exact offending line in evidence."]
    },
    {
      "id": "sec_injection",
      "description": "Find injection and unsafe-query vulnerabilities (SQL/ORM injection, unsanitized vector queries, unsafe deserialization).",
      "depends_on": ["recon"],
      "agent_type": "sonnet",
      "code_context": [
        {"path": "app/db.py", "symbols": [], "reason": "DB session/query construction"},
        {"path": "app/models.py", "symbols": [], "reason": "ORM models"},
        {"path": "app/services/vector_service.py", "symbols": [], "reason": "vector query building"},
        {"path": "app/schemas.py", "symbols": [], "reason": "input shapes"}
      ],
      "constraints": ["Findings-only; never modify code.", "Quote the exact offending line in evidence."]
    },
    {
      "id": "sec_authinput",
      "description": "Find auth, rate-limiting, and input-validation vulnerabilities (missing rate limits, weak verification, unvalidated input on public endpoints).",
      "depends_on": ["recon"],
      "agent_type": "sonnet",
      "code_context": [
        {"path": "app/api/waitlist.py", "symbols": [], "reason": "public waitlist endpoint"},
        {"path": "app/api/routes.py", "symbols": [], "reason": "router and dependencies"},
        {"path": "app/services/twilio_verify.py", "symbols": [], "reason": "verification flow"}
      ],
      "constraints": ["Findings-only; never modify code.", "Quote the exact offending line in evidence."]
    },
    {
      "id": "synthesize",
      "description": "Collect the findings from the three analysis nodes into one report. Do simple collection and light merging only — no clever cross-agent dedupe — and do not invent findings not present in the inputs. Put a one-paragraph overview in `summary` and the collected list in `findings`.",
      "depends_on": ["sec_secrets", "sec_injection", "sec_authinput"],
      "agent_type": "haiku",
      "code_context": [],
      "constraints": ["Findings-only.", "Do not add findings not present in the inputs."]
    }
  ],
  "edges": [
    {"from_id": "recon", "to_id": "sec_secrets", "select": ["summary"]},
    {"from_id": "recon", "to_id": "sec_injection", "select": ["summary"]},
    {"from_id": "recon", "to_id": "sec_authinput", "select": ["summary"]},
    {"from_id": "sec_secrets", "to_id": "synthesize", "select": ["findings"]},
    {"from_id": "sec_injection", "to_id": "synthesize", "select": ["findings"]},
    {"from_id": "sec_authinput", "to_id": "synthesize", "select": ["findings"]}
  ]
}
```

- [ ] **Step 2: Write the failing test**

```python
# tests/test_goaltree.py
import json
import pytest

from agenty.goaltree import load_tree, topological_order, TreeError


ENGEL = "trees/engel_security.json"


def test_loads_engel_tree_and_orders_it():
    tree = load_tree(ENGEL)
    order = topological_order(tree)
    assert order[0] == "recon"
    assert order[-1] == "synthesize"
    # every dependency precedes its dependent
    pos = {nid: i for i, nid in enumerate(order)}
    for sg in tree.subgoals:
        for dep in sg.depends_on:
            assert pos[dep] < pos[sg.id]


def test_cycle_is_rejected(tmp_path):
    bad = {"goal": "g", "subgoals": [
        {"id": "a", "description": "", "depends_on": ["b"], "agent_type": "haiku",
         "code_context": [], "constraints": []},
        {"id": "b", "description": "", "depends_on": ["a"], "agent_type": "haiku",
         "code_context": [], "constraints": []}],
        "edges": []}
    p = tmp_path / "cycle.json"
    p.write_text(json.dumps(bad))
    with pytest.raises(TreeError):
        topological_order(load_tree(str(p)))


def test_dangling_depends_on_is_rejected(tmp_path):
    bad = {"goal": "g", "subgoals": [
        {"id": "a", "description": "", "depends_on": ["ghost"], "agent_type": "haiku",
         "code_context": [], "constraints": []}],
        "edges": []}
    p = tmp_path / "dangling.json"
    p.write_text(json.dumps(bad))
    with pytest.raises(TreeError):
        load_tree(str(p))


def test_dangling_edge_endpoint_is_rejected(tmp_path):
    bad = {"goal": "g", "subgoals": [
        {"id": "a", "description": "", "depends_on": [], "agent_type": "haiku",
         "code_context": [], "constraints": []}],
        "edges": [{"from_id": "a", "to_id": "ghost", "select": ["summary"]}]}
    p = tmp_path / "edge.json"
    p.write_text(json.dumps(bad))
    with pytest.raises(TreeError):
        load_tree(str(p))
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/test_goaltree.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'agenty.goaltree'`

- [ ] **Step 4: Write minimal implementation**

```python
# agenty/goaltree.py
from __future__ import annotations

import json
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

from agenty.models import GoalTree


class TreeError(Exception):
    """Invalid goal tree: dangling refs or a dependency cycle."""


def load_tree(path: str) -> GoalTree:
    data = json.loads(Path(path).read_text())
    tree = GoalTree.model_validate(data)

    ids = {sg.id for sg in tree.subgoals}
    for sg in tree.subgoals:
        for dep in sg.depends_on:
            if dep not in ids:
                raise TreeError(f"subgoal '{sg.id}' depends on unknown '{dep}'")
    for edge in tree.edges:
        if edge.from_id not in ids:
            raise TreeError(f"edge from unknown node '{edge.from_id}'")
        if edge.to_id not in ids:
            raise TreeError(f"edge to unknown node '{edge.to_id}'")
    return tree


def topological_order(tree: GoalTree) -> list[str]:
    graph = {sg.id: set(sg.depends_on) for sg in tree.subgoals}
    try:
        return list(TopologicalSorter(graph).static_order())
    except CycleError as e:
        raise TreeError(f"dependency cycle: {e}") from e
```

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/test_goaltree.py -v`
Expected: PASS (4 passed)

- [ ] **Step 6: Commit**

```bash
git add agenty/goaltree.py trees/engel_security.json tests/test_goaltree.py
git commit -m "feat: goal tree loader, topo-sort, and engel security tree"
```

---

### Task 4: Records + cost

**Files:**
- Create: `agenty/prices.py`, `agenty/record.py`
- Test: `tests/test_record.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_record.py
import json

from agenty.prices import cost_usd
from agenty.record import NodeRecord, RunSummary, write_records


def test_cost_is_tokens_times_price():
    # 1000 in + 1000 out at known rates is positive and matches the table math.
    c = cost_usd("haiku", input_tokens=1_000_000, output_tokens=1_000_000)
    assert c > 0


def test_unknown_model_raises():
    import pytest
    with pytest.raises(KeyError):
        cost_usd("gpt-9", 1, 1)


def test_write_records_emits_one_line_per_node_plus_summary(tmp_path):
    recs = [
        NodeRecord(node_id="recon", status="ok", model="haiku",
                   input_tokens=100, output_tokens=50, cost_usd=0.0001,
                   wall_clock_s=1.2, validation_retries=0, known_vuln_id=None),
        NodeRecord(node_id="sec_secrets", status="failed", model="sonnet",
                   input_tokens=0, output_tokens=0, cost_usd=0.0,
                   wall_clock_s=0.5, validation_retries=1, known_vuln_id=None),
    ]
    summary = RunSummary(run_id="r1", total_input_tokens=100, total_output_tokens=50,
                         total_cost_usd=0.0001, total_wall_clock_s=1.7)
    out = tmp_path / "r1.jsonl"
    write_records(out, recs, summary)

    lines = out.read_text().strip().splitlines()
    assert len(lines) == 3                       # 2 nodes + 1 summary
    last = json.loads(lines[-1])
    assert last["kind"] == "run_summary"
    assert last["run_id"] == "r1"
    first = json.loads(lines[0])
    assert first["kind"] == "node" and first["node_id"] == "recon"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_record.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'agenty.prices'`

- [ ] **Step 3: Write minimal implementation**

```python
# agenty/prices.py
from __future__ import annotations

# USD per token. Map agent_type -> (input_per_token, output_per_token).
# Values are per-million-token rates / 1e6. Update when rates change.
_PRICES = {
    "haiku":  (1.00 / 1e6, 5.00 / 1e6),
    "sonnet": (3.00 / 1e6, 15.00 / 1e6),
    "opus":   (15.00 / 1e6, 75.00 / 1e6),
}


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    pin, pout = _PRICES[model]   # KeyError on unknown model is intentional
    return input_tokens * pin + output_tokens * pout
```

```python
# agenty/record.py
from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from agenty.models import Status


class NodeRecord(BaseModel):
    node_id: str
    status: Status
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    wall_clock_s: float
    validation_retries: int
    known_vuln_id: str | None = None


class RunSummary(BaseModel):
    run_id: str
    total_input_tokens: int
    total_output_tokens: int
    total_cost_usd: float
    total_wall_clock_s: float


def write_records(path: Path, records: list[NodeRecord], summary: RunSummary) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps({"kind": "node", **r.model_dump()}) for r in records]
    lines.append(json.dumps({"kind": "run_summary", **summary.model_dump()}))
    path.write_text("\n".join(lines) + "\n")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_record.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add agenty/prices.py agenty/record.py tests/test_record.py
git commit -m "feat: jsonl run records and token-based cost"
```

---

### Task 5: Runner + live SDK smoke test

Uses the SDK surface confirmed in Task 0. The prompt is built by `render_prompt` (the single assembly path from `bundle.py`) — the runner reads ONLY the bundle, never the disk.

**Treat `_query`'s body as a stub to be replaced wholesale by what Task 0 / `SDK_NOTES.md` found — do NOT edit it line-by-line.** The current body assumes `msg.usage` is a dict with `input_tokens`/`output_tokens`; the real surface may differ (usage may arrive only on a final `ResultMessage`, or as an object not a dict). Rewrite the whole `_query` from `SDK_NOTES.md`; everything outside `_query` (render → query → parse → retry-with-count) stays.

**Files:**
- Create: `agenty/runner.py`
- Test: `tests/test_runner_live.py`

- [ ] **Step 1: Write the live smoke test (off by default)**

```python
# tests/test_runner_live.py
import pytest

from agenty.goaltree import load_tree
from agenty.bundle import assemble_bundle
from agenty.runner import run_node

ENGEL_REPO = "/Users/arsshkumar/projects/engel/backend"
pytestmark = pytest.mark.live


def test_recon_smoke_produces_summary():
    tree = load_tree("trees/engel_security.json")
    recon = next(sg for sg in tree.subgoals if sg.id == "recon")
    bundle = assemble_bundle(recon, {}, tree.edges, repo_root=ENGEL_REPO)

    output, usage, retries = run_node(recon, bundle)

    # recon's contract is `summary`, NOT findings — assert against the real contract.
    assert output.summary.strip() != ""
    assert len(output.summary) > 80                    # substantive, not a stub
    assert usage["input_tokens"] > 0 and usage["output_tokens"] > 0
    assert retries >= 0
```

Register the marker — add to `pyproject.toml`:

```toml
[tool.pytest.ini_options]
markers = ["live: hits the real Claude Agent SDK (network); off by default"]
addopts = "-m 'not live'"
```

- [ ] **Step 2: Run test to verify it is collected but skipped by default**

Run: `uv run pytest tests/test_runner_live.py -v`
Expected: deselected (0 selected by default due to `-m 'not live'`). It must not error on collection — that confirms imports resolve.

- [ ] **Step 3: Write the implementation**

The prompt comes from `render_prompt` (single path, no disk read here). `MODEL_FOR` maps `agent_type` to the concrete model id discovered at install. The retry loop lives inside ONE async function so there is exactly one `asyncio.run` per node (avoids tearing down/recreating the event loop between retries, and avoids the "cannot be called from a running event loop" crash when Phase 1 parallelizes). `run_node` returns the retry count so the record captures SDK-output flakiness.

```python
# agenty/runner.py
from __future__ import annotations

import asyncio

import claude_agent_sdk as sdk   # ADAPT: real import from SDK_NOTES.md

from agenty.bundle import render_prompt
from agenty.models import ContextBundle, NodeOutput, Subgoal

MODEL_FOR = {                    # ADAPT: real model ids
    "haiku": "claude-haiku-4-5-20251001",
    "sonnet": "claude-sonnet-4-6",
    "opus": "claude-opus-4-8",
}

_SYSTEM = (
    "You are a security analysis agent. Use ONLY the context provided. "
    "Respond with a single JSON object matching this schema and nothing else: "
    '{"findings": [{"id": str, "title": str, '
    '"severity": "low|med|high|crit", "location": str, "evidence": str, '
    '"proposed_fix": str}], "summary": str}.'
)


async def _query(prompt: str, model: str) -> tuple[str, dict]:
    # STUB — replace this entire body with the real surface from SDK_NOTES.md.
    # Do not edit line-by-line; usage may arrive as an object (not a dict) and
    # only on a final ResultMessage. Return (full_text, {"input_tokens", "output_tokens"}).
    text_parts: list[str] = []
    usage = {"input_tokens": 0, "output_tokens": 0}
    async for msg in sdk.query(prompt=prompt, options=sdk.ClaudeAgentOptions(
            system_prompt=_SYSTEM, model=model)):
        if hasattr(msg, "content"):
            for block in getattr(msg, "content", []):
                if getattr(block, "text", None):
                    text_parts.append(block.text)
        if getattr(msg, "usage", None):
            usage["input_tokens"] = msg.usage.get("input_tokens", usage["input_tokens"])
            usage["output_tokens"] = msg.usage.get("output_tokens", usage["output_tokens"])
    return "".join(text_parts), usage


async def _run_node_async(prompt: str, model: str, node_id: str
                          ) -> tuple[NodeOutput, dict, int]:
    last_err: Exception | None = None
    for attempt in range(2):                 # initial try + one retry
        raw, usage = await _query(prompt, model)
        try:
            text = raw[raw.index("{"): raw.rindex("}") + 1]
            return NodeOutput.model_validate_json(text), usage, attempt
        except Exception as e:               # noqa: BLE001 - retry on any parse failure
            last_err = e
    raise ValueError(f"node {node_id} output did not validate: {last_err}")


def run_node(node: Subgoal, bundle: ContextBundle) -> tuple[NodeOutput, dict, int]:
    """Run one node as an independent SDK query. Returns (output, usage, retries).
    One asyncio.run per node; the retry loop is inside the async function."""
    prompt = render_prompt(bundle)           # single assembly path; reads only the bundle
    model = MODEL_FOR[node.agent_type]
    return asyncio.run(_run_node_async(prompt, model, node.id))
```

- [ ] **Step 4: Run the live smoke test explicitly (requires API access)**

Run: `uv run pytest tests/test_runner_live.py -v -m live`
Expected: PASS (1 passed). If it fails on the SDK call shape, rewrite the `_query` body from `SDK_NOTES.md` and rerun. This is the moment the SDK surface is proven against real output.

- [ ] **Step 5: Commit**

```bash
git add agenty/runner.py tests/test_runner_live.py pyproject.toml
git commit -m "feat: SDK runner with structured output and live smoke test"
```

---

### Task 6: Orchestrator

**Files:**
- Create: `agenty/orchestrator.py`
- Test: `tests/test_orchestrator.py`

- [ ] **Step 1: Write the failing tests (fake runner; covers ok / node-raises / dep-fails→skipped)**

```python
# tests/test_orchestrator.py
import json

from agenty.goaltree import load_tree
from agenty.models import NodeOutput, Finding
from agenty.orchestrator import run_tree


def _ok_output(nid):
    return NodeOutput(
        findings=[Finding(id=f"{nid}-1", title=f"f-{nid}", severity="low",
                          location="x:1", evidence="e", proposed_fix="p")],
        summary=f"summary-{nid}",
    )


def test_happy_path_runs_all_nodes_in_order(tmp_path):
    tree = load_tree("trees/engel_security.json")

    def fake_runner(node, bundle):                       # returns (output, usage, retries)
        return _ok_output(node.id), {"input_tokens": 10, "output_tokens": 5}, 0

    out = tmp_path / "run.jsonl"
    statuses = run_tree(tree, runner=fake_runner, repo_root=".", out_path=out)

    assert statuses["recon"] == "ok"
    assert statuses["synthesize"] == "ok"
    lines = out.read_text().strip().splitlines()
    assert len(lines) == len(tree.subgoals) + 1          # nodes + summary
    assert json.loads(lines[-1])["kind"] == "run_summary"


def test_retries_are_recorded(tmp_path):
    tree = load_tree("trees/engel_security.json")

    def fake_runner(node, bundle):
        retries = 1 if node.id == "recon" else 0
        return _ok_output(node.id), {"input_tokens": 10, "output_tokens": 5}, retries

    out = tmp_path / "run.jsonl"
    run_tree(tree, runner=fake_runner, repo_root=".", out_path=out)

    recon_rec = next(json.loads(l) for l in out.read_text().splitlines()
                     if json.loads(l).get("node_id") == "recon")
    assert recon_rec["validation_retries"] == 1          # threaded out of run_node, not hardcoded


def test_node_that_raises_is_marked_failed_run_continues(tmp_path):
    tree = load_tree("trees/engel_security.json")

    def fake_runner(node, bundle):
        if node.id == "sec_secrets":
            raise RuntimeError("boom")
        return _ok_output(node.id), {"input_tokens": 10, "output_tokens": 5}, 0

    statuses = run_tree(tree, runner=fake_runner, repo_root=".",
                        out_path=tmp_path / "run.jsonl")

    assert statuses["sec_secrets"] == "failed"
    assert statuses["sec_injection"] == "ok"            # siblings still run
    assert statuses["synthesize"] == "ok"               # runs on survivors


def test_dependency_failure_skips_dependents(tmp_path):
    tree = load_tree("trees/engel_security.json")

    def fake_runner(node, bundle):
        if node.id == "recon":
            raise RuntimeError("recon down")
        return _ok_output(node.id), {"input_tokens": 10, "output_tokens": 5}, 0

    statuses = run_tree(tree, runner=fake_runner, repo_root=".",
                        out_path=tmp_path / "run.jsonl")

    assert statuses["recon"] == "failed"
    # the three analysis nodes depend on recon -> skipped, not run on empty context
    assert statuses["sec_secrets"] == "skipped"
    assert statuses["sec_injection"] == "skipped"
    assert statuses["sec_authinput"] == "skipped"
    # synthesize's deps are all skipped -> it too is skipped
    assert statuses["synthesize"] == "skipped"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `uv run pytest tests/test_orchestrator.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'agenty.orchestrator'`

- [ ] **Step 3: Write minimal implementation**

```python
# agenty/orchestrator.py
from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import Callable

from agenty.bundle import assemble_bundle
from agenty.goaltree import topological_order
from agenty.models import ContextBundle, GoalTree, NodeOutput, Status, Subgoal
from agenty.prices import cost_usd
from agenty.record import NodeRecord, RunSummary, write_records

# runner(node, bundle) -> (output, usage, retries)
Runner = Callable[[Subgoal, ContextBundle], tuple[NodeOutput, dict, int]]


def run_tree(tree: GoalTree, runner: Runner, repo_root: str, out_path: Path
             ) -> dict[str, Status]:
    by_id = {sg.id: sg for sg in tree.subgoals}
    order = topological_order(tree)

    completed: dict[str, NodeOutput] = {}
    statuses: dict[str, Status] = {}
    records: list[NodeRecord] = []

    for nid in order:
        node = by_id[nid]

        # A hard dependency that is failed or skipped blocks this node.
        if any(statuses.get(dep) in ("failed", "skipped") for dep in node.depends_on):
            statuses[nid] = "skipped"
            records.append(NodeRecord(
                node_id=nid, status="skipped", model=node.agent_type,
                input_tokens=0, output_tokens=0, cost_usd=0.0,
                wall_clock_s=0.0, validation_retries=0))
            continue

        bundle = assemble_bundle(node, completed, tree.edges, repo_root=Path(repo_root))
        start = time.monotonic()
        try:
            output, usage, retries = runner(node, bundle)
            completed[nid] = output
            statuses[nid] = "ok"
            in_tok = usage.get("input_tokens", 0)
            out_tok = usage.get("output_tokens", 0)
            records.append(NodeRecord(
                node_id=nid, status="ok", model=node.agent_type,
                input_tokens=in_tok, output_tokens=out_tok,
                cost_usd=cost_usd(node.agent_type, in_tok, out_tok),
                wall_clock_s=time.monotonic() - start, validation_retries=retries))
        except Exception:                                  # noqa: BLE001 - non-fatal
            statuses[nid] = "failed"
            records.append(NodeRecord(
                node_id=nid, status="failed", model=node.agent_type,
                input_tokens=0, output_tokens=0, cost_usd=0.0,
                wall_clock_s=time.monotonic() - start, validation_retries=0))

    summary = RunSummary(
        run_id=uuid.uuid4().hex[:8],
        total_input_tokens=sum(r.input_tokens for r in records),
        total_output_tokens=sum(r.output_tokens for r in records),
        total_cost_usd=sum(r.cost_usd for r in records),
        total_wall_clock_s=sum(r.wall_clock_s for r in records),
    )
    write_records(out_path, records, summary)
    return statuses
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_orchestrator.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add agenty/orchestrator.py tests/test_orchestrator.py
git commit -m "feat: orchestrator with non-fatal failure and dep-skip handling"
```

---

### Task 7: Entrypoint + full live run

**Files:**
- Create: `agenty/main.py`

- [ ] **Step 1: Write the entrypoint**

```python
# agenty/main.py
from __future__ import annotations

import sys
from pathlib import Path

from agenty.goaltree import load_tree
from agenty.orchestrator import run_tree
from agenty.runner import run_node

ENGEL_REPO = "/Users/arsshkumar/projects/engel/backend"


def main() -> int:
    tree = load_tree("trees/engel_security.json")
    run_id_path = Path("runs") / "engel_security_latest.jsonl"
    statuses = run_tree(tree, runner=run_node, repo_root=ENGEL_REPO, out_path=run_id_path)

    print("Node statuses:")
    for nid, st in statuses.items():
        print(f"  {nid:16} {st}")
    print(f"\nRun records: {run_id_path}")
    return 0 if all(s == "ok" for s in statuses.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 2: Run the full deterministic test suite (no network)**

Run: `uv run pytest -v`
Expected: PASS, all tiers 1-3 green, live test deselected.

- [ ] **Step 3: Run the full live build once**

Run: `uv run python -m agenty.main`
Expected: five node statuses printed; ideally all `ok`. A `failed`/`skipped` node is acceptable as long as the run completes and `runs/engel_security_latest.jsonl` exists with one line per node plus a summary. Inspect that the per-node token counts are non-zero for `ok` nodes.

- [ ] **Step 4: Sanity-check the invariant on the real run**

Confirm no raw-transcript leakage occurred in practice by spot-reading the prompt rendering is bundle-only (already guaranteed by Task 2 tests; this is a confidence check, not a gate).

- [ ] **Step 5: Commit**

```bash
git add agenty/main.py
git commit -m "feat: entrypoint to run the engel security tree end-to-end"
```

---

## Success bar (from the spec)

The slice passes when: tiers 1-3 are green, the live smoke (Task 5) proves the SDK structured-output + usage surface, and one full run (Task 7) completes with per-node records written. "The findings look good" is **not** a pass signal — there is no baseline arm yet, so the thesis is not under test and the plan's kill condition cannot fire here.

## Out of scope (do not build)

Arms A/C, planner, interview, gates, quality judge, concurrency, repo mutation, UI, any database. Ground-truth planted vulns and recall scoring are deferred to when the judge lands (see spec Confounds).
