# Phase 0 Three-Arm Experiment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the experiment harness (arm-parameterized context, output persistence, split-token accounting, task-input loading, resumable runner, blind-grading export, C-vs-A gate reader) and execute Stage 1 — the 36 A+C runs across 6 tasks — to the premise-kill gate.

**Architecture:** All three arms reuse the slice's orchestrator unchanged; only context assembly differs. B (`curated`) is the slice's `assemble_bundle` logic; A (`dump`) and C (`ideal`) are **loaders** that read hand-authored per-task context and **hard-fail** if it's missing — never compute it. Each (task, arm, run) cell persists the full `NodeOutput` plus file/upstream-split token accounting. Stage 1 runs only A+C and reads exactly the C-vs-A gate; the three-gap portfolio analysis is deferred to Stage 2.

**Tech Stack:** Python 3.12, uv, Pydantic v2, anthropic SDK (`messages.parse` structured outputs + `count_tokens` for the split), pandas (gate reader), pytest. Builds directly on the slice (`agenty/`).

**Spec:** `docs/superpowers/specs/2026-06-24-phase0-three-arm-experiment-design.md`

**Repos under test:** Engel `/Users/arsshkumar/projects/engel/backend`, Quarry `/Users/arsshkumar/projects/quarry`.

---

## File Structure

```
agenty/
  models.py          # MODIFY: add ProposalOutput/Proposal; add OUTPUT_SCHEMAS by task_type
  taskinputs.py      # NEW: TaskInputs loader + validation (Unit 3)
  context.py         # NEW: build_context dispatcher + dump/ideal loaders (Unit 1)
  tokensplit.py      # NEW: file/upstream token attribution (Unit 2a)
  persist.py         # NEW: per-(task,arm,run) output+accounting record (Unit 2b)
  runner.py          # MODIFY: run_node takes an output schema; returns split usage
  orchestrator.py    # MODIFY: run_tree takes a context_fn + output_schema; returns outputs
  experiment.py      # NEW: resumable run harness (Unit 4)
  grading.py         # NEW: blind-grade export + re-join (Unit 5a)
  gate.py            # NEW: Stage-1 C-vs-A gate reader (Unit 5b)
tasks/
  engel_security/    # one folder per task (authored data — Task 9)
    meta.json tree.json arm_a_files.json arm_c.json checklist.json ground_truth.json
  ...
runs/<task>/<arm>/run<N>.json   # persisted cells (gitignored)
grading/<task>.json             # anonymized grading sheets (gitignored)
tests/
  test_context.py test_tokensplit.py test_persist.py test_taskinputs.py
  test_orchestrator_arms.py test_grading.py test_gate.py
```

**Per-task authored-data formats** (used by every code task — fixed here so tasks stay consistent):

- `meta.json`: `{"task_type": "security"|"add-feature"|"refactor", "repo_root": "/abs/path"}`
- `tree.json`: a `GoalTree` (the canonical shape for this task-type). Carries B's per-node `code_context` + `edges`. A and C use only node `id`/`description`/`depends_on`/`agent_type`/`constraints`.
- `arm_a_files.json`: `{"files": ["app/main.py", ...]}` — the independently-authored whole-file relevant set; **same set given to every node** in Arm A.
- `arm_c.json`: `{"<node_id>": {"files": ["..."], "upstream": [{"from_id": "...", "fields": ["summary"|"findings"|"proposals"|"*"]}]}, ...}`
- `checklist.json`: `{"items": ["found hardcoded key in app/core/config.py", ...]}` (8–12 strings)
- `ground_truth.json`: `{"items": ["..."], "complete": true|false}` (`complete:false` ⇒ low-confidence recall, e.g. Quarry)

---

### Task 1: Per-task-type output schemas

**Files:**
- Modify: `agenty/models.py`
- Test: `tests/test_models_schemas.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_models_schemas.py
import pytest
from agenty.models import ProposalOutput, Proposal, NodeOutput, OUTPUT_SCHEMAS


def test_proposal_output_round_trips():
    p = ProposalOutput(
        proposals=[Proposal(id="P1", title="Add rate limit", target="app/api/waitlist.py",
                            rationale="public endpoint unprotected", sketch="add slowapi limiter")],
        summary="one change proposed",
    )
    assert ProposalOutput.model_validate_json(p.model_dump_json()) == p


def test_output_schemas_maps_task_types():
    assert OUTPUT_SCHEMAS["security"] is NodeOutput
    assert OUTPUT_SCHEMAS["add-feature"] is ProposalOutput
    assert OUTPUT_SCHEMAS["refactor"] is ProposalOutput


def test_unknown_task_type_is_keyerror():
    with pytest.raises(KeyError):
        OUTPUT_SCHEMAS["mystery"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_models_schemas.py -v`
Expected: FAIL — `ImportError: cannot import name 'ProposalOutput'`

- [ ] **Step 3: Append to `agenty/models.py`**

```python
class Proposal(BaseModel):
    id: str
    title: str
    target: str           # file or symbol the change touches
    rationale: str
    sketch: str           # short description of the change; NOT applied to the repo


class ProposalOutput(BaseModel):
    proposals: list[Proposal]
    summary: str


# task_type -> the NodeOutput-shaped schema all three arms of that task use
OUTPUT_SCHEMAS: dict[str, type[BaseModel]] = {
    "security": NodeOutput,
    "add-feature": ProposalOutput,
    "refactor": ProposalOutput,
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_models_schemas.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add agenty/models.py tests/test_models_schemas.py
git commit -m "feat: per-task-type output schemas (security/proposal)"
```

---

### Task 2: Generalize field selection for any output schema

`bundle._select_field` currently hard-codes `summary`/`findings`. Arm A forwards the *whole* dep output and proposal tasks use `proposals`, so selection must be schema-agnostic and support `"*"` (whole output).

**Files:**
- Modify: `agenty/bundle.py`
- Test: `tests/test_bundle.py` (append)

- [ ] **Step 1: Write the failing test**

```python
# append to tests/test_bundle.py
from agenty.bundle import _select_field
from agenty.models import NodeOutput, Finding


def test_select_star_returns_whole_output_json():
    out = NodeOutput(findings=[Finding(id="F1", title="t", severity="low",
                     location="x:1", evidence="e", proposed_fix="f")], summary="s")
    whole = _select_field("recon", out, "*")
    restored = NodeOutput.model_validate_json(whole)
    assert restored == out


def test_select_summary_still_returns_plain_string():
    out = NodeOutput(findings=[], summary="THE-SUMMARY")
    assert _select_field("recon", out, "summary") == "THE-SUMMARY"


def test_select_unknown_field_raises_bundleerror():
    from agenty.bundle import BundleError
    out = NodeOutput(findings=[], summary="s")
    with pytest.raises(BundleError):
        _select_field("recon", out, "nope")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_bundle.py -k select -v`
Expected: FAIL — `_select_field` has no `"*"` handling / wrong behavior

- [ ] **Step 3: Replace `_select_field` in `agenty/bundle.py`**

```python
def _select_field(dep_id: str, output, field: str) -> str:
    """Forward one whole field of a dependency output, or the entire output
    when field == '*'. Schema-agnostic: works for NodeOutput, ProposalOutput, etc."""
    if field == "*":
        return output.model_dump_json()
    if not hasattr(output, field):
        raise BundleError(
            f"edge from {dep_id} selects '{field}', not a field of {type(output).__name__}"
        )
    value = getattr(output, field)
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        # list of pydantic items (findings/proposals) -> lossless JSON
        return json.dumps([v.model_dump() for v in value])
    return str(value)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_bundle.py -v`
Expected: PASS (all bundle tests, old + 3 new)

- [ ] **Step 5: Commit**

```bash
git add agenty/bundle.py tests/test_bundle.py
git commit -m "feat: schema-agnostic field selection with whole-output (*) support"
```

---

### Task 3: Task inputs loader + validation (Unit 3)

**Files:**
- Create: `agenty/taskinputs.py`
- Test: `tests/test_taskinputs.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_taskinputs.py
import json
import pytest
from agenty.taskinputs import load_task, TaskInputError


def _write_task(tmp_path, *, with_a=True, with_c=True, checklist_n=8):
    d = tmp_path / "engel_security"
    d.mkdir()
    (d / "meta.json").write_text(json.dumps(
        {"task_type": "security", "repo_root": str(tmp_path / "repo")}))
    (tmp_path / "repo").mkdir()
    tree = {"goal": "g", "subgoals": [
        {"id": "recon", "description": "map", "depends_on": [], "agent_type": "haiku",
         "code_context": [], "constraints": []},
        {"id": "sec", "description": "find", "depends_on": ["recon"], "agent_type": "sonnet",
         "code_context": [], "constraints": []}],
        "edges": [{"from_id": "recon", "to_id": "sec", "select": ["summary"]}]}
    (d / "tree.json").write_text(json.dumps(tree))
    (d / "checklist.json").write_text(json.dumps({"items": [f"item{i}" for i in range(checklist_n)]}))
    (d / "ground_truth.json").write_text(json.dumps({"items": ["v1"], "complete": True}))
    if with_a:
        (d / "arm_a_files.json").write_text(json.dumps({"files": ["f.py"]}))
    if with_c:
        (d / "arm_c.json").write_text(json.dumps({"recon": {"files": [], "upstream": []},
                                                  "sec": {"files": [], "upstream": []}}))
    return d


def test_loads_valid_task(tmp_path):
    d = _write_task(tmp_path)
    t = load_task(str(d), arms=["A", "C"])
    assert t.task_type == "security"
    assert t.tree.subgoals[0].id == "recon"
    assert len(t.checklist) == 8
    assert t.ground_truth_complete is True


def test_checklist_outside_8_to_12_rejected(tmp_path):
    d = _write_task(tmp_path, checklist_n=5)
    with pytest.raises(TaskInputError):
        load_task(str(d), arms=["A", "C"])


def test_missing_arm_a_files_hard_fails_when_A_requested(tmp_path):
    d = _write_task(tmp_path, with_a=False)
    with pytest.raises(TaskInputError, match="arm_a_files"):
        load_task(str(d), arms=["A", "C"])


def test_missing_arm_c_not_required_when_only_B(tmp_path):
    d = _write_task(tmp_path, with_a=False, with_c=False)
    t = load_task(str(d), arms=["B"])   # B uses the tree only
    assert t.task_type == "security"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_taskinputs.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agenty.taskinputs'`

- [ ] **Step 3: Write `agenty/taskinputs.py`**

```python
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from agenty.goaltree import load_tree
from agenty.models import GoalTree, OUTPUT_SCHEMAS


class TaskInputError(Exception):
    """A task folder is missing or malformed for the requested arms."""


@dataclass
class TaskInputs:
    task_id: str
    task_type: str
    repo_root: str
    tree: GoalTree
    checklist: list[str]
    ground_truth: list[str]
    ground_truth_complete: bool
    arm_a_files: list[str] | None          # whole-file relevant set (Arm A)
    arm_c: dict | None                      # per-node ideal context (Arm C)

    @property
    def output_schema(self):
        return OUTPUT_SCHEMAS[self.task_type]


def _read_json(folder: Path, name: str) -> dict:
    p = folder / name
    if not p.exists():
        raise TaskInputError(f"{folder.name}: missing {name}")
    return json.loads(p.read_text())


def load_task(folder: str, arms: list[str]) -> TaskInputs:
    d = Path(folder)
    if not d.is_dir():
        raise TaskInputError(f"task folder not found: {folder}")

    meta = _read_json(d, "meta.json")
    if meta.get("task_type") not in OUTPUT_SCHEMAS:
        raise TaskInputError(f"{d.name}: unknown task_type {meta.get('task_type')!r}")

    tree = load_tree(str(d / "tree.json"))   # validates DAG / dangling refs

    checklist = _read_json(d, "checklist.json")["items"]
    if not (8 <= len(checklist) <= 12):
        raise TaskInputError(f"{d.name}: checklist must be 8-12 items, got {len(checklist)}")

    gt = _read_json(d, "ground_truth.json")

    # Hard-fail on authored context for requested arms — NEVER compute it.
    arm_a_files = None
    if "A" in arms:
        if not (d / "arm_a_files.json").exists():
            raise TaskInputError(f"{d.name}: arm 'A' requested but arm_a_files.json missing")
        arm_a_files = _read_json(d, "arm_a_files.json")["files"]

    arm_c = None
    if "C" in arms:
        if not (d / "arm_c.json").exists():
            raise TaskInputError(f"{d.name}: arm 'C' requested but arm_c.json missing")
        arm_c = _read_json(d, "arm_c.json")

    return TaskInputs(
        task_id=d.name, task_type=meta["task_type"], repo_root=meta["repo_root"],
        tree=tree, checklist=checklist,
        ground_truth=gt["items"], ground_truth_complete=bool(gt.get("complete", False)),
        arm_a_files=arm_a_files, arm_c=arm_c,
    )
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_taskinputs.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add agenty/taskinputs.py tests/test_taskinputs.py
git commit -m "feat: task inputs loader with hard-fail on missing authored context"
```

---

### Task 4: Arm-parameterized context — dump + ideal loaders (Unit 1)

**Files:**
- Create: `agenty/context.py`
- Test: `tests/test_context.py`

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_context.py
import json
import pytest

from agenty.models import FileRef, Finding, NodeOutput, Edge, Subgoal, GoalTree
from agenty.bundle import render_prompt
from agenty.context import build_context, ContextError


def _repo(tmp_path):
    (tmp_path / "a.py").write_text("A_CONTENT=1\n")
    (tmp_path / "b.py").write_text("B_CONTENT=2\n")
    return tmp_path


class _Inputs:
    """Minimal stand-in for TaskInputs used by build_context."""
    def __init__(self, tree, repo_root, arm_a_files=None, arm_c=None):
        self.tree = tree; self.repo_root = str(repo_root)
        self.arm_a_files = arm_a_files; self.arm_c = arm_c


def _tree():
    sg = lambda i, d: Subgoal(id=i, description=i, depends_on=d, agent_type="haiku",
                              code_context=[FileRef(path="a.py", reason="r")], constraints=["c"])
    return GoalTree(goal="g", subgoals=[sg("recon", []), sg("sec", ["recon"])],
                    edges=[Edge(from_id="recon", to_id="sec", select=["summary"])])


def test_dump_gives_whole_a_set_and_full_upstream(tmp_path):
    repo = _repo(tmp_path)
    tree = _tree()
    sec = tree.subgoals[1]
    recon_out = NodeOutput(findings=[Finding(id="R1", title="RAWFIND", severity="low",
                           location="x:1", evidence="e", proposed_fix="f")], summary="SUM")
    inp = _Inputs(tree, repo, arm_a_files=["a.py", "b.py"])

    bundle = build_context(sec, {"recon": recon_out}, inp, arm="A")

    paths = sorted(cf.path for cf in bundle.code_context)
    assert paths == ["a.py", "b.py"]                       # whole independent set, not scoped
    prompt = render_prompt(bundle)
    assert "RAWFIND" in prompt                              # FULL upstream NodeOutput forwarded
    assert "SUM" in prompt


def test_curated_uses_existing_edge_logic(tmp_path):
    repo = _repo(tmp_path)
    tree = _tree()
    sec = tree.subgoals[1]
    recon_out = NodeOutput(findings=[Finding(id="R1", title="RAWFIND", severity="low",
                           location="x:1", evidence="e", proposed_fix="f")], summary="SUM")
    inp = _Inputs(tree, repo)

    bundle = build_context(sec, {"recon": recon_out}, inp, arm="B")

    prompt = render_prompt(bundle)
    assert "SUM" in prompt and "RAWFIND" not in prompt     # only edge-selected summary flows
    assert [cf.path for cf in bundle.code_context] == ["a.py"]   # node's scoped file only


def test_ideal_reads_authored_per_node_context(tmp_path):
    repo = _repo(tmp_path)
    tree = _tree()
    sec = tree.subgoals[1]
    recon_out = NodeOutput(findings=[], summary="IDEAL-SUM")
    inp = _Inputs(tree, repo, arm_c={
        "recon": {"files": [], "upstream": []},
        "sec": {"files": ["b.py"], "upstream": [{"from_id": "recon", "fields": ["summary"]}]},
    })

    bundle = build_context(sec, {"recon": recon_out}, inp, arm="C")

    assert [cf.path for cf in bundle.code_context] == ["b.py"]
    assert any("IDEAL-SUM" in u for u in bundle.upstream_findings)


def test_dump_without_authored_a_set_hard_fails(tmp_path):
    inp = _Inputs(_tree(), _repo(tmp_path), arm_a_files=None)
    with pytest.raises(ContextError):
        build_context(_tree().subgoals[1], {}, inp, arm="A")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_context.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agenty.context'`

- [ ] **Step 3: Write `agenty/context.py`**

```python
from __future__ import annotations

from pathlib import Path

from agenty.bundle import assemble_bundle, _select_field
from agenty.models import CodeFile, ContextBundle, NodeOutput, Subgoal


class ContextError(Exception):
    """Authored context required for an arm is missing (A/C never compute it)."""


def _read_files(repo_root: str, paths: list[str]) -> list[CodeFile]:
    out: list[CodeFile] = []
    for p in paths:
        content = (Path(repo_root) / p).read_text()
        out.append(CodeFile(path=p, reason="arm-authored", content=content))
    return out


def _dump(node: Subgoal, completed: dict, inp) -> ContextBundle:
    if inp.arm_a_files is None:
        raise ContextError(f"arm A requested but no authored file set for node {node.id}")
    # Every node gets the whole independent relevant set...
    code = _read_files(inp.repo_root, inp.arm_a_files)
    # ...plus the FULL NodeOutput of every completed dependency (mechanism OFF).
    upstream = [_select_field(dep, completed[dep], "*")
                for dep in node.depends_on if dep in completed]
    return ContextBundle(task=node.description, code_context=code,
                         upstream_findings=upstream, constraints=list(node.constraints))


def _ideal(node: Subgoal, completed: dict, inp) -> ContextBundle:
    if inp.arm_c is None or node.id not in inp.arm_c:
        raise ContextError(f"arm C requested but no authored ideal context for node {node.id}")
    spec = inp.arm_c[node.id]
    code = _read_files(inp.repo_root, spec.get("files", []))
    upstream: list[str] = []
    for sel in spec.get("upstream", []):
        dep = completed.get(sel["from_id"])
        if dep is None:
            continue
        for field in sel["fields"]:
            upstream.append(_select_field(sel["from_id"], dep, field))
    return ContextBundle(task=node.description, code_context=code,
                         upstream_findings=upstream, constraints=list(node.constraints))


def build_context(node: Subgoal, completed: dict[str, NodeOutput], inp, arm: str) -> ContextBundle:
    """One dispatcher. B is real logic (edge/scoped); A and C are loaders of
    hand-authored context that hard-fail rather than compute."""
    if arm in ("B", "curated"):
        return assemble_bundle(node, completed, inp.tree.edges, repo_root=inp.repo_root)
    if arm in ("A", "dump"):
        return _dump(node, completed, inp)
    if arm in ("C", "ideal"):
        return _ideal(node, completed, inp)
    raise ContextError(f"unknown arm {arm!r}")
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `uv run pytest tests/test_context.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add agenty/context.py tests/test_context.py
git commit -m "feat: arm-parameterized context — B logic + A/C hard-fail loaders"
```

---

### Task 5: File/upstream token split (Unit 2a)

The cost axis must separate file-input tokens from upstream-input tokens. Use the SDK's `count_tokens` (never tiktoken) on the two bundle segments, with an injectable counter so tests need no network.

**Files:**
- Create: `agenty/tokensplit.py`
- Test: `tests/test_tokensplit.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_tokensplit.py
from agenty.models import CodeFile, ContextBundle
from agenty.tokensplit import split_input_tokens


def test_split_counts_file_and_upstream_with_node_model():
    bundle = ContextBundle(
        task="t",
        code_context=[CodeFile(path="a.py", reason="r", content="FILE TEXT")],
        upstream_findings=["UPSTREAM TEXT ONE", "UPSTREAM TEXT TWO"],
        constraints=["c"],
    )
    seen_models = []
    # counter is (text, model) -> int; deterministic, no network
    def counter(text, model):
        seen_models.append(model)
        return len(text.split())

    split = split_input_tokens(bundle, "claude-sonnet-4-6", counter)

    assert split["file_input_tokens"] == 2          # "FILE TEXT"
    assert split["upstream_input_tokens"] == 6       # two 3-word lines
    assert set(seen_models) == {"claude-sonnet-4-6"} # node's model used, not a pinned one


def test_empty_segments_are_zero_without_calling_counter():
    bundle = ContextBundle(task="t", code_context=[], upstream_findings=[], constraints=[])
    called = []
    split = split_input_tokens(bundle, "claude-haiku-4-5",
                               lambda text, model: called.append(1) or 0)
    assert split == {"file_input_tokens": 0, "upstream_input_tokens": 0}
    assert called == []                               # empty segments skip the counter
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_tokensplit.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agenty.tokensplit'`

- [ ] **Step 3: Write `agenty/tokensplit.py`**

```python
from __future__ import annotations

from typing import Callable

from agenty.models import ContextBundle

# (text, model) -> token count. Model-aware so each node is counted with its own
# tokenizer, not a pinned one.
Counter = Callable[[str, str], int]


def split_input_tokens(bundle: ContextBundle, model: str, counter: Counter) -> dict:
    """Attribute input tokens to the file segment vs the upstream segment, using the
    node's own model. Diagnostic only; the run's true cost uses the API's reported
    usage total. `counter(text, model) -> int` is injectable so tests need no network."""
    files_text = "\n".join(cf.content for cf in bundle.code_context)
    upstream_text = "\n".join(bundle.upstream_findings)
    return {
        "file_input_tokens": counter(files_text, model) if files_text else 0,
        "upstream_input_tokens": counter(upstream_text, model) if upstream_text else 0,
    }


def anthropic_counter(client) -> Counter:
    """Real model-aware counter backed by the Messages count_tokens endpoint."""
    def _count(text: str, model: str) -> int:
        if not text:
            return 0
        r = client.messages.count_tokens(
            model=model, messages=[{"role": "user", "content": text}])
        return r.input_tokens
    return _count
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_tokensplit.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add agenty/tokensplit.py tests/test_tokensplit.py
git commit -m "feat: file/upstream input-token split via injectable counter"
```

---

### Task 6: Per-cell persistence (Unit 2b)

**Files:**
- Create: `agenty/persist.py`
- Test: `tests/test_persist.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_persist.py
import json
from agenty.models import NodeOutput, Finding
from agenty.persist import write_cell, cell_path, CellNode


def test_write_cell_persists_outputs_and_split(tmp_path):
    out = NodeOutput(findings=[Finding(id="F1", title="t", severity="low",
                     location="x:1", evidence="e", proposed_fix="f")], summary="s")
    nodes = [CellNode(node_id="recon", status="ok", model="haiku",
                      output=out, input_tokens=100, output_tokens=50,
                      file_input_tokens=70, upstream_input_tokens=0,
                      cost_usd=0.0001, wall_clock_s=1.0, validation_retries=0)]
    p = write_cell(tmp_path, task="engel_security", arm="A", run=1, nodes=nodes)

    assert p == cell_path(tmp_path, "engel_security", "A", 1)
    data = json.loads(p.read_text())
    assert data["task"] == "engel_security" and data["arm"] == "A" and data["run"] == 1
    n0 = data["nodes"][0]
    assert n0["node_id"] == "recon"
    assert n0["file_input_tokens"] == 70 and n0["upstream_input_tokens"] == 0
    # the actual NodeOutput is persisted (grading needs it)
    assert n0["output"]["findings"][0]["title"] == "t"


def test_cell_path_is_stable_and_nested(tmp_path):
    assert cell_path(tmp_path, "t", "C", 3) == tmp_path / "t" / "C" / "run3.json"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_persist.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agenty.persist'`

- [ ] **Step 3: Write `agenty/persist.py`**

```python
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

from agenty.models import Status


@dataclass
class CellNode:
    node_id: str
    status: Status
    model: str
    output: BaseModel | None       # the full NodeOutput / ProposalOutput, or None if failed/skipped
    input_tokens: int
    output_tokens: int
    file_input_tokens: int
    upstream_input_tokens: int
    cost_usd: float
    wall_clock_s: float
    validation_retries: int


def cell_path(runs_root: Path, task: str, arm: str, run: int) -> Path:
    return Path(runs_root) / task / arm / f"run{run}.json"


def write_cell(runs_root: Path, task: str, arm: str, run: int, nodes: list[CellNode]) -> Path:
    p = cell_path(runs_root, task, arm, run)
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "task": task, "arm": arm, "run": run,
        "nodes": [
            {**{k: v for k, v in n.__dict__.items() if k != "output"},
             "output": (n.output.model_dump() if n.output is not None else None)}
            for n in nodes
        ],
    }
    p.write_text(json.dumps(payload, indent=2))
    return p
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_persist.py -v`
Expected: PASS (2 passed)

- [ ] **Step 5: Commit**

```bash
git add agenty/persist.py tests/test_persist.py
git commit -m "feat: per-cell persistence of node outputs + split-token accounting"
```

---

### Task 7: `run_node` takes an output schema (minimal runner change)

The experiment's loop lives in `run_cell` (Task 8), which calls `run_node` directly per node — so `run_tree` is **not** parameterized here (avoid adding unused flexibility to the slice's orchestrator). The only change `run_node` needs is to validate against the task's output schema instead of hard-coding `NodeOutput`. The slice's `run_tree` keeps its signature/return; it just passes `NodeOutput` through.

**Files:**
- Modify: `agenty/runner.py`, `agenty/orchestrator.py` (one line), `tests/test_orchestrator.py` (fake-runner arity)
- Test: `tests/test_runner_schema.py`

- [ ] **Step 1: Write the failing test (no network — patch the client)**

```python
# tests/test_runner_schema.py
import agenty.runner as runner
from agenty.models import ContextBundle, ProposalOutput, Subgoal


class _FakeResp:
    def __init__(self, parsed):
        self.parsed_output = parsed
        self.stop_reason = "end_turn"
        class U: input_tokens = 10; output_tokens = 5
        self.usage = U()


def test_run_node_validates_against_passed_schema(monkeypatch):
    node = Subgoal(id="impl", description="propose", depends_on=[], agent_type="haiku",
                   code_context=[], constraints=[])
    bundle = ContextBundle(task="propose", code_context=[], upstream_findings=[], constraints=[])
    want = ProposalOutput(proposals=[], summary="ok")

    class FakeMessages:
        def parse(self, **kwargs):
            assert kwargs["output_format"] is ProposalOutput   # schema threaded through
            return _FakeResp(want)

    class FakeClient:
        messages = FakeMessages()

    monkeypatch.setattr(runner, "_client", FakeClient())
    out, usage, retries = runner.run_node(node, bundle, output_schema=ProposalOutput)
    assert out == want and usage["input_tokens"] == 10 and retries == 0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_runner_schema.py -v`
Expected: FAIL — `run_node() got an unexpected keyword argument 'output_schema'`

- [ ] **Step 3: Modify `agenty/runner.py`**

Change `run_node`'s signature and the parse call; the lazy-client preflight, retry loop, and exception chaining all stay exactly as the slice left them:

```python
def run_node(node: Subgoal, bundle: ContextBundle,
             output_schema: type = NodeOutput) -> tuple[object, dict, int]:
    prompt = render_prompt(bundle)
    model = MODEL_FOR[node.agent_type]
    client = _get_client()
    last_err: Exception | None = None
    for attempt in range(2):
        try:
            resp = client.messages.parse(
                model=model, max_tokens=_MAX_TOKENS, system=_SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                output_format=output_schema,          # was hard-coded NodeOutput
            )
            output = resp.parsed_output
            if output is None:
                raise ValueError(f"no parsed output (stop_reason={resp.stop_reason})")
            usage = {"input_tokens": resp.usage.input_tokens,
                     "output_tokens": resp.usage.output_tokens}
            return output, usage, attempt
        except Exception as e:  # noqa: BLE001
            last_err = e
    raise ValueError(
        f"node {node.id} did not produce valid output: {last_err}") from last_err
```

- [ ] **Step 4: Update `run_tree`'s call site (one line) in `agenty/orchestrator.py`**

`run_tree` is unchanged except it now passes the schema (it only ever runs security/`NodeOutput`):

```python
            output, usage, retries = runner(node, bundle, NodeOutput)
```

And in `tests/test_orchestrator.py`, change every `def fake_runner(node, bundle):` to
`def fake_runner(node, bundle, schema=None):` (the orchestrator now passes a 3rd arg).

- [ ] **Step 5: Run the full suite**

Run: `uv run pytest -q`
Expected: PASS (all prior tests + the new schema test; live deselected). `run_tree` still returns `statuses` only — `agenty/main.py` is untouched.

- [ ] **Step 6: Commit**

```bash
git add agenty/runner.py agenty/orchestrator.py tests/test_runner_schema.py tests/test_orchestrator.py
git commit -m "feat: run_node validates against a passed output schema"
```

---

### Task 8: Resumable run harness (Unit 4)

**Files:**
- Create: `agenty/experiment.py`
- Test: `tests/test_experiment.py`

- [ ] **Step 1: Write the failing test (fake runner; resume skips done cells)**

```python
# tests/test_experiment.py
import json
from pathlib import Path

from agenty.models import NodeOutput, Finding
from agenty.experiment import run_cell, cell_done


def _ok(nid):
    return NodeOutput(findings=[Finding(id=f"{nid}1", title="t", severity="low",
                      location="x:1", evidence="e", proposed_fix="f")], summary=f"s{nid}")


def _task(tmp_path):
    d = tmp_path / "engel_security"; d.mkdir()
    (tmp_path / "repo").mkdir()
    (tmp_path / "repo" / "a.py").write_text("X=1\n")
    (d / "meta.json").write_text(json.dumps({"task_type": "security",
        "repo_root": str(tmp_path / "repo")}))
    tree = {"goal": "g", "subgoals": [
        {"id": "recon", "description": "map", "depends_on": [], "agent_type": "haiku",
         "code_context": [], "constraints": []}], "edges": []}
    (d / "tree.json").write_text(json.dumps(tree))
    (d / "checklist.json").write_text(json.dumps({"items": [f"i{i}" for i in range(8)]}))
    (d / "ground_truth.json").write_text(json.dumps({"items": ["v"], "complete": True}))
    (d / "arm_a_files.json").write_text(json.dumps({"files": ["a.py"]}))
    return d


def test_run_cell_persists_and_is_detected_done(tmp_path):
    d = _task(tmp_path)
    runs = tmp_path / "runs"

    def fake_runner(node, bundle, schema):
        return _ok(node.id), {"input_tokens": 10, "output_tokens": 5,
                              "file_input_tokens": 6, "upstream_input_tokens": 0}, 0

    assert not cell_done(runs, "engel_security", "A", 1)
    run_cell(str(d), arm="A", run=1, runs_root=runs, runner=fake_runner,
             counter=lambda text, model=None: len(text.split()))
    assert cell_done(runs, "engel_security", "A", 1)
    data = json.loads((runs / "engel_security" / "A" / "run1.json").read_text())
    assert data["nodes"][0]["output"]["summary"] == "srecon"
    assert data["nodes"][0]["file_input_tokens"] == len("X=1\n".split())
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_experiment.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agenty.experiment'`

- [ ] **Step 3: Write `agenty/experiment.py`**

```python
from __future__ import annotations

import time
from pathlib import Path

from agenty.context import build_context
from agenty.goaltree import topological_order
from agenty.persist import CellNode, cell_path, write_cell
from agenty.prices import cost_usd
from agenty.taskinputs import load_task
from agenty.tokensplit import split_input_tokens
from agenty import runner as runner_mod


def cell_done(runs_root: Path, task: str, arm: str, run: int) -> bool:
    return cell_path(runs_root, task, arm, run).exists()


def run_cell(task_folder: str, arm: str, run: int, runs_root: Path,
             runner=None, counter=None) -> Path:
    """Run one (task, arm, run) cell to completion and persist it.
    `runner` and `counter` are injectable for tests; production passes the real ones."""
    runner = runner or runner_mod.run_node
    inp = load_task(task_folder, arms=[arm])
    by_id = {sg.id: sg for sg in inp.tree.subgoals}
    schema = inp.output_schema

    completed: dict[str, object] = {}
    statuses: dict[str, str] = {}
    cell_nodes: list[CellNode] = []

    for nid in topological_order(inp.tree):
        node = by_id[nid]
        if node.depends_on and all(
            statuses.get(d) in ("failed", "skipped") for d in node.depends_on):
            statuses[nid] = "skipped"
            cell_nodes.append(CellNode(nid, "skipped", node.agent_type, None,
                0, 0, 0, 0, 0.0, 0.0, 0))
            continue
        start = time.monotonic()
        try:
            bundle = build_context(node, completed, inp, arm=arm)
            split = split_input_tokens(bundle, runner_mod.MODEL_FOR[node.agent_type], counter) \
                if counter else {"file_input_tokens": 0, "upstream_input_tokens": 0}
            output, usage, retries = runner(node, bundle, schema)
            completed[nid] = output
            statuses[nid] = "ok"
            in_tok, out_tok = usage.get("input_tokens", 0), usage.get("output_tokens", 0)
            cell_nodes.append(CellNode(nid, "ok", node.agent_type, output,
                in_tok, out_tok, split["file_input_tokens"], split["upstream_input_tokens"],
                cost_usd(node.agent_type, in_tok, out_tok), time.monotonic() - start, retries))
        except Exception:  # noqa: BLE001 - non-fatal
            statuses[nid] = "failed"
            cell_nodes.append(CellNode(nid, "failed", node.agent_type, None,
                0, 0, 0, 0, 0.0, time.monotonic() - start, 0))

    return write_cell(runs_root, inp.task_id, arm, run, cell_nodes)


def run_matrix(task_folders: list[str], arms: list[str], runs: int,
               runs_root: Path, counter=None) -> None:
    """Resumable: skip any cell already persisted. Real runs use the model-aware
    count_tokens counter, so each node's split is counted with its own tokenizer."""
    if counter is None:
        import anthropic
        from agenty.tokensplit import anthropic_counter
        counter = anthropic_counter(anthropic.Anthropic())   # (text, model) -> int
    for folder in task_folders:
        task_id = Path(folder).name
        for arm in arms:
            for r in range(1, runs + 1):
                if cell_done(runs_root, task_id, arm, r):
                    print(f"skip {task_id}/{arm}/run{r} (done)")
                    continue
                print(f"run  {task_id}/{arm}/run{r} ...")
                run_cell(folder, arm, r, runs_root, counter=counter)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_experiment.py -v`
Expected: PASS (1 passed)

- [ ] **Step 5: Commit**

```bash
git add agenty/experiment.py tests/test_experiment.py
git commit -m "feat: resumable per-cell experiment harness"
```

---

### Task 9: Blind-grading export + re-join (Unit 5a)

**Files:**
- Create: `agenty/grading.py`
- Modify: `agenty/goaltree.py` (add `find_sink`)
- Test: `tests/test_grading.py`

- [ ] **Step 1: Add `find_sink` to `agenty/goaltree.py`**

```python
def find_sink(tree: GoalTree) -> str:
    """The single sink node — no outgoing edges. Grading reads this node's output
    (the final report), not whatever is last in topo order, which varies by tree
    shape. Canonical trees are single-sink; more than one is an authoring error."""
    sinks = [sg.id for sg in tree.subgoals
             if sg.id not in {e.from_id for e in tree.edges}]
    if len(sinks) != 1:
        raise TreeError(f"expected exactly one sink node, found {sinks}")
    return sinks[0]
```

- [ ] **Step 2: Write the failing test**

```python
# tests/test_grading.py
import json
from pathlib import Path

import pytest

from agenty.goaltree import find_sink, TreeError
from agenty.models import Edge, GoalTree, Subgoal
from agenty.grading import export_grading_sheet, rejoin_grades


def _cell(runs, task, arm, run, summary, node_id="synthesize"):
    p = Path(runs) / task / arm / f"run{run}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"task": task, "arm": arm, "run": run, "nodes": [
        {"node_id": "recon", "status": "ok", "output": {"findings": [], "summary": "recon-text"}},
        {"node_id": node_id, "status": "ok", "output": {"findings": [], "summary": summary}}]}))


def _sg(i, d):
    return Subgoal(id=i, description=i, depends_on=d, agent_type="haiku",
                   code_context=[], constraints=[])


def test_find_sink_returns_terminal_node():
    tree = GoalTree(goal="g", subgoals=[_sg("recon", []), _sg("synthesize", ["recon"])],
                    edges=[Edge(from_id="recon", to_id="synthesize", select=["summary"])])
    assert find_sink(tree) == "synthesize"


def test_find_sink_rejects_multiple_sinks():
    bad = GoalTree(goal="g", subgoals=[_sg("a", []), _sg("b", [])], edges=[])
    with pytest.raises(TreeError):
        find_sink(bad)


def test_export_is_blind_shuffled_and_grades_the_sink(tmp_path):
    runs = tmp_path / "runs"
    for arm in ("A", "C"):
        for r in (1, 2, 3):
            _cell(runs, "engel_security", arm, r, f"{arm}-run{r}-SINK")
    checklist = [f"item{i}" for i in range(8)]

    sheet = export_grading_sheet(runs, "engel_security", checklist, arms=["A", "C"],
                                 sink_node_id="synthesize", out_dir=tmp_path / "grading", seed=0)

    assert all("arm" not in e for e in sheet["entries"])          # no arm label leaks
    assert "checklist" in sheet and len(sheet["checklist"]) == 8
    assert len(sheet["entries"]) == 6                             # 2 arms x 3 runs
    assert all("SINK" in e["output"] for e in sheet["entries"])   # graded the sink, not recon
    assert all("recon-text" not in e["output"] for e in sheet["entries"])
    keyfile = json.loads((tmp_path / "grading" / "engel_security.key.json").read_text())
    assert set(map(tuple, keyfile.values())) == {
        ("A", 1), ("A", 2), ("A", 3), ("C", 1), ("C", 2), ("C", 3)}


def test_rejoin_maps_grades_back_to_arms(tmp_path):
    key = {"e0": ["A", 1], "e1": ["C", 2]}
    (tmp_path / "engel_security.key.json").write_text(json.dumps(key))
    graded = {"e0": [True, False, True], "e1": [True, True, True]}
    joined = rejoin_grades(tmp_path / "engel_security.key.json", graded)
    assert joined[("A", 1)] == [True, False, True]
    assert joined[("C", 2)] == [True, True, True]
```

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/test_grading.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agenty.grading'`

- [ ] **Step 4: Write `agenty/grading.py`**

```python
from __future__ import annotations

import json
import random
from pathlib import Path


def _sink_output(cell: dict, sink_node_id: str) -> str:
    """The graded artifact = the SINK node's output (the final report), located by
    id — not whatever is last in node order, which varies by tree shape."""
    node = next((n for n in cell["nodes"] if n["node_id"] == sink_node_id), None)
    out = (node or {}).get("output") or {}
    items = out.get("findings", out.get("proposals", []))
    return json.dumps({"summary": out.get("summary", ""), "items": items}, indent=2)


def export_grading_sheet(runs_root: Path, task: str, checklist: list[str],
                         arms: list[str], sink_node_id: str, out_dir: Path,
                         seed: int = 0) -> dict:
    """Emit an arm-anonymized, shuffled grading sheet + a separate hidden key."""
    runs_root, out_dir = Path(runs_root), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    cells = []
    for arm in arms:
        for cell_file in sorted((runs_root / task / arm).glob("run*.json")):
            run = int(cell_file.stem.replace("run", ""))
            cells.append((arm, run, json.loads(cell_file.read_text())))

    random.Random(seed).shuffle(cells)

    entries, key = [], {}
    for i, (arm, run, cell) in enumerate(cells):
        eid = f"e{i}"
        entries.append({"id": eid, "output": _sink_output(cell, sink_node_id)})  # NO arm label
        key[eid] = [arm, run]

    sheet = {"task": task, "checklist": checklist, "entries": entries}
    (out_dir / f"{task}.json").write_text(json.dumps(sheet, indent=2))
    (out_dir / f"{task}.key.json").write_text(json.dumps(key, indent=2))
    return sheet


def rejoin_grades(keyfile: Path, graded: dict[str, list[bool]]) -> dict:
    """Map {entry_id: [pass/fail per checklist item]} back to {(arm, run): grades}."""
    key = json.loads(Path(keyfile).read_text())
    return {tuple(key[eid]): grades for eid, grades in graded.items()}
```

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/test_grading.py -v`
Expected: PASS (4 passed)

- [ ] **Step 6: Commit**

```bash
git add agenty/grading.py agenty/goaltree.py tests/test_grading.py
git commit -m "feat: find_sink + blind grading export (anonymized, shuffled, sink-graded)"
```

---

### Task 10: Stage-1 C-vs-A gate reader (Unit 5b)

Only the gate. Per task: quality bands (min–max across runs), cost medians with file/upstream split, and "does C clear A on the majority." Three-gap portfolio analysis is **Stage 2**.

**Files:**
- Create: `agenty/gate.py`
- Test: `tests/test_gate.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/test_gate.py
from agenty.gate import quality_band, cost_median, c_beats_a_on_task, gate_verdict


def test_quality_band_is_min_max_fraction():
    # 3 runs of an 8-item checklist: 6,7,8 passed -> band (0.75, 1.0)
    grades = [[True]*6 + [False]*2, [True]*7 + [False]*1, [True]*8]
    assert quality_band(grades) == (0.75, 1.0)


def test_equal_quality_overlap_and_cheaper_wins():
    # bands overlap -> equal; C >=25% cheaper -> win
    assert c_beats_a_on_task((0.5, 0.9), (0.6, 0.8), c_cost=1000, a_cost=2000, n_items=8) is True


def test_c_worse_quality_by_more_than_one_item_loses_even_if_cheaper():
    # 8-item checklist: one item = 0.125. C band entirely >1 item below A.
    assert c_beats_a_on_task((0.20, 0.30), (0.70, 0.90), c_cost=500, a_cost=2000, n_items=8) is False


def test_equal_quality_but_not_cheaper_enough_loses():
    # bands overlap (equal), but C saves <25%
    assert c_beats_a_on_task((0.5, 0.9), (0.5, 0.9), c_cost=1800, a_cost=2000, n_items=8) is False


def test_c_better_quality_and_cheaper_wins():
    # C band entirely ABOVE A, and cheaper -> clean win
    assert c_beats_a_on_task((0.85, 1.0), (0.40, 0.55), c_cost=900, a_cost=2000, n_items=8) is True


def test_c_better_quality_but_pricier_is_not_a_rule_A_win():
    # Rule A is cost-at-equal-quality: a more-expensive C is NOT a win even if better.
    assert c_beats_a_on_task((0.85, 1.0), (0.40, 0.55), c_cost=2200, a_cost=2000, n_items=8) is False


def test_gate_verdict_requires_majority():
    per_task = {"t1": True, "t2": True, "t3": True, "t4": True, "t5": False, "t6": False}
    v = gate_verdict(per_task, n_tasks=6)
    assert v["c_wins"] == 4 and v["passes_gate"] is True   # >=4 of 6

    per_task2 = {"t1": True, "t2": True, "t3": False, "t4": False, "t5": False, "t6": False}
    assert gate_verdict(per_task2, n_tasks=6)["passes_gate"] is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_gate.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agenty.gate'`

- [ ] **Step 3: Write `agenty/gate.py`**

```python
from __future__ import annotations

import statistics

# Rule A thresholds (from the spec)
MIN_COST_SAVING = 0.25      # C must use <=75% of A's cost to count as cheaper
QUALITY_TOLERANCE_ITEMS = 1 # bands within 1 checklist item = equal quality


def quality_band(grades: list[list[bool]]) -> tuple[float, float]:
    """min-max fraction passed across runs. grades = [[bool per item] per run]."""
    fracs = [sum(run) / len(run) for run in grades]
    return (min(fracs), max(fracs))


def cost_median(totals: list[int]) -> float:
    return statistics.median(totals)


def c_beats_a_on_task(c_band, a_band, c_cost, a_cost, n_items: int) -> bool:
    """Rule A, per task: does the challenger (C) beat the baseline (A) on
    cost-at-equal-quality? Three explicit cases, no dead state:

      1. C clearly WORSE  — C's whole band > 1 item below A's whole band  -> False
      2. C equal-within-tol OR better quality                            -> cost decides
      3. cost decides = C must be materially (>=25%) cheaper than A

    (Stage 2 reuses this with B in C's place for B-vs-A; B beating A on
    quality is a live outcome there, which is exactly why case 2/3 must treat
    'challenger better quality' correctly — better-but-pricier is still not a
    Rule-A win.)"""
    tol = QUALITY_TOLERANCE_ITEMS / n_items
    # Case 1: challenger strictly worse — entire band more than one item below A.
    if (a_band[0] - c_band[1]) > tol:
        return False
    # Cases 2 & 3: equal-within-tol or better -> Rule A requires a real cost saving.
    if a_cost <= 0:
        return False
    saving = (a_cost - c_cost) / a_cost
    return saving >= MIN_COST_SAVING


def gate_verdict(per_task: dict[str, bool], n_tasks: int) -> dict:
    c_wins = sum(1 for v in per_task.values() if v)
    majority = (n_tasks // 2) + 1
    return {"c_wins": c_wins, "n_tasks": n_tasks, "majority": majority,
            "passes_gate": c_wins >= majority}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_gate.py -v`
Expected: PASS (7 passed)

- [ ] **Step 5: Full suite green + commit**

Run: `uv run pytest -q`
Expected: PASS (all deterministic tests; live deselected)

```bash
git add agenty/gate.py tests/test_gate.py
git commit -m "feat: Stage-1 C-vs-A gate reader (bands, cost medians, majority verdict)"
```

---

### Task 11: Gitignore runs/ and grading/ artifacts

**Files:**
- Modify: `.gitignore`

- [ ] **Step 1: Append and commit**

```bash
cd /Users/arsshkumar/agenty-main
printf '%s\n' 'runs/' 'grading/' >> .gitignore
git add .gitignore
git commit -m "chore: gitignore experiment run + grading artifacts"
```

(`runs/` may already be present from the slice — dedupe if so.)

---

### Task 12 (procedural, human): Quarry sizing gate

Not TDD — this is the spec's Quarry gate, run before authoring tasks.

- [ ] **Step 1: Draft one realistic Quarry task** (e.g. a security pass) and write down the file set a competent engineer would open (Arm A's relevant set for it).

- [ ] **Step 2: Measure the dump context size**

```bash
cd /Users/arsshkumar/agenty-main
uv run python -c "
import anthropic, sys
from pathlib import Path
c = anthropic.Anthropic()
root = Path('/Users/arsshkumar/projects/quarry')
files = [ ... ]   # the relevant set you drafted, repo-relative
text = '\n'.join((root/f).read_text() for f in files)
print('files', len(files), 'tokens',
      c.messages.count_tokens(model='claude-haiku-4-5',
      messages=[{'role':'user','content':text}]).input_tokens)
"
```

- [ ] **Step 3: Decide.** If a typical task pulls only ~4–5 clean files / a small token count, Quarry isn't buying the size contrast → take the **bounded fallback** (spec): run Engel-only and downgrade the verdict's external validity to "holds on small repos; size-generalization untested." Do not open-endedly hunt for a repo. Record the decision in `tasks/DECISIONS.md`.

---

### Task 13 (procedural, human): Author the per-task inputs

Not TDD — this is the experiment's judgment work, where bias enters if rushed. **Order matters** (spec independence rules).

- [ ] **Step 1: Author the canonical tree shape per task-type** — one `tree.json` shape each for security, add-feature, refactor, instantiated per repo with repo-specific files but identical node/edge structure. Reuse `engel_security.json` as the security shape. Each must have real fan-out/fan-in.

- [ ] **Step 2: Per task, author A's relevant file set FIRST** (`arm_a_files.json`) — "what a competent engineer would open" — before scoping anything for B. Never derive from B.

- [ ] **Step 3: Per task, author the ground-truth key** (`ground_truth.json`) — the real answer set — **before** the checklist. Set `"complete": false` for any Quarry task where you can't guarantee completeness.

- [ ] **Step 4: Per task, author the 8–12 item checklist** (`checklist.json`) from the ground-truth key.

- [ ] **Step 5: Per task, author C's unconstrained ideal per-node context** (`arm_c.json`) — any files, any upstream slice. Genuinely ideal, not a tidier B.

- [ ] **Step 6: Validate all task folders load**

```bash
uv run python -c "
from agenty.taskinputs import load_task; import glob
for f in sorted(glob.glob('tasks/*')):
    t = load_task(f, arms=['A','C']); print(t.task_id, t.task_type, len(t.checklist), 'ok')
"
```
Expected: every task prints `ok`.

- [ ] **Step 7: Commit the authored inputs** (data only — no secrets)

```bash
git add tasks/
git commit -m "data: authored Stage-1 inputs (trees, A-sets, C-context, checklists, ground truth)"
```

---

### Task 14 (procedural, human): Run Stage 1 + read the gate

- [ ] **Step 1: Run the 36 A+C cells** (resumable; real key in env, ASCII-clean)

```bash
cd /Users/arsshkumar/agenty-main
export ANTHROPIC_API_KEY=$(tr -d '\n\r' < ~/.anthropic_key)
uv run python -c "
from pathlib import Path; import glob
from agenty.experiment import run_matrix
run_matrix(sorted(glob.glob('tasks/*')), arms=['A','C'], runs=3, runs_root=Path('runs'))
"
```
Expected: 36 `runs/<task>/<arm>/run<N>.json` files. Re-running skips completed cells.

- [ ] **Step 2: Synthesize-inflation precondition check** (spec: quality-validity gate)

```bash
uv run python -c "
import json, glob
for f in glob.glob('runs/*/*/run*.json'):
    cell = json.load(open(f)); nodes = {n['node_id']: n for n in cell['nodes']}
    if 'synthesize' in nodes and nodes['synthesize']['output']:
        syn = len(nodes['synthesize']['output'].get('findings', []))
        ups = sum(len((nodes[d]['output'] or {}).get('findings', []))
                  for d in nodes if d != 'synthesize' and nodes[d]['output'])
        if syn > ups: print('INFLATION', f, syn, '>', ups)
"
```
Expected: no `INFLATION` lines. If any fire, **that task's quality axis is invalid** — fix synthesize before grading it (spec precondition).

- [ ] **Step 3: Export blind grading sheets**

```bash
uv run python -c "
from pathlib import Path; import glob, json
from agenty.grading import export_grading_sheet
from agenty.goaltree import load_tree, find_sink
for f in sorted(glob.glob('tasks/*')):
    t = Path(f).name; cl = json.load(open(f+'/checklist.json'))['items']
    sink = find_sink(load_tree(f+'/tree.json'))
    export_grading_sheet(Path('runs'), t, cl, arms=['A','C'],
                         sink_node_id=sink, out_dir=Path('grading'))
"
```

- [ ] **Step 4: Grade by hand, blind.** For each `grading/<task>.json`, score every entry's output against the checklist (true/false per item), using the task's ground-truth key for correctness. Save as `grading/<task>.graded.json` = `{entry_id: [bool per item]}`. Do not open the `.key.json` files while grading.

- [ ] **Step 5: Read the C-vs-A gate**

```bash
uv run python -c "
from pathlib import Path; import glob, json, statistics
from agenty.grading import rejoin_grades
from agenty.gate import quality_band, c_beats_a_on_task, gate_verdict
per_task = {}
for f in sorted(glob.glob('tasks/*')):
    t = Path(f).name
    graded = json.load(open(f'grading/{t}.graded.json'))
    joined = rejoin_grades(f'grading/{t}.key.json', graded)
    n = len(json.load(open(f+'/checklist.json'))['items'])
    cg = [joined[k] for k in joined if k[0]=='C']; ag = [joined[k] for k in joined if k[0]=='A']
    cb, ab = quality_band(cg), quality_band(ag)
    # cost medians from persisted cells (total input+output tokens per run)
    def cost(arm):
        tot=[]
        for cf in sorted(glob.glob(f'runs/{t}/{arm}/run*.json')):
            c=json.load(open(cf)); tot.append(sum(nd['input_tokens']+nd['output_tokens'] for nd in c['nodes']))
        return statistics.median(tot)
    per_task[t] = c_beats_a_on_task(cb, ab, cost('C'), cost('A'), n)
    print(t, 'Cband',cb,'Aband',ab,'C_beats_A',per_task[t])
print(gate_verdict(per_task, n_tasks=len(per_task)))
"
```

- [ ] **Step 6: Decide the branch (spec outcomes).**
  - Gate **fails** (C does not clear A on the majority) → **O3: premise dead. STOP.** Never run B. Record the verdict and the run data; the project ends here, one budget spent, not two.
  - Gate **passes** (C clears A) → proceed to **Stage 2** (separate plan): author 6 B-trees in one pass (before re-reading A/C grades), run B's 18 cells (`run_matrix(..., arms=['B'])`), extend the gate reader to the three-gap portfolio verdict (B−A, C−B) and O1/O2 selection.

---

## Stage 2 — conditional continuation (do NOT build now)

Fires only if Task 14's gate passes. Known delta, written here so it's a small known step, not "do the rest":
1. Author the 6 Arm-B scoped trees **in one pass, before re-opening any per-task A/C result** (independence; spec). B's `code_context` + `edges` go into each `tree.json` (or a sibling `arm_b` tree).
2. `run_matrix(tasks, arms=["B"], runs=3, ...)` — 18 cells. Units 1–8 are reused untouched.
3. Extend `gate.py` into a portfolio reader: per-task B−A (same `c_beats_a_on_task` logic with B in A's place) and C−B, then select **O1** (B clears A on majority → thesis survives, planner confirmation required) vs **O2** (C beats A but B doesn't → mechanism weak, loosen it).

---

## Self-Review

**Spec coverage:**
- Rule A quality bands / cost split / blind grading / portfolio verdict → Tasks 5 (split), 9 (blind export), 10 (bands+gate), 14 (grade+read). ✓
- Arm A independent set, full-upstream, hard-fail → Task 4 `_dump` + Task 3 loader hard-fail. ✓
- Arm B existing, Arm C unconstrained loader → Task 4 dispatcher. ✓
- Confound/ceiling, staged order, outcomes → Task 14 step 6 + Stage-2 section. ✓
- Task set 3×2, Quarry gate + bounded fallback → Tasks 12, 13. ✓
- Six per-task inputs incl. ground-truth-before-checklist → Task 13 ordering. ✓
- Tree shape per type, fan-out/fan-in → Task 13 step 1. ✓
- Output persistence + per-type schemas → Tasks 6, 1. ✓
- Synthesize-inflation validity precondition → Task 14 step 2. ✓
- Unit 5 cut to export+gate, three-gap deferred → Tasks 9/10 + Stage-2 section. ✓

**Placeholder scan:** the only `...` are in Task 12's human measurement snippet (you fill the drafted file list) and Task 7's elided unchanged `run_node` body — both intentional and marked, not code the engineer must invent. No TBDs.

**Type consistency:** `build_context(node, completed, inp, arm)` consistent (Tasks 4, 8). `run_node(node, bundle, output_schema=NodeOutput)` consistent (Tasks 7, 8 via `runner_mod.run_node`). `CellNode` field order matches between Task 6 definition and Task 8 construction (positional). `c_beats_a_on_task(c_band, a_band, c_cost, a_cost, n_items)` consistent (Tasks 10, 14). `run_tree` is **unchanged** (still returns `statuses` only); Task 7 only adds the schema arg to the `run_node` call and fixes `test_orchestrator.py` fake-runner arity — `agenty/main.py` untouched. The experiment never calls `run_tree`; `run_cell` (Task 8) is its loop, a deliberate separate orchestrator (different per-node work: split tokens, `CellNode` persistence, schema, arm dispatch).
