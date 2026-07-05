# Structural Behavior Gate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `agenty/structural_gate.py` per the approved spec (`docs/superpowers/specs/2026-07-04-structural-gate-design.md`): tri-state verdicts, sketch-vs-frozen-repo AST detection, demoted-regex escalator — replacing prose-matching conviction with structural evidence.

**Architecture:** One new module with a pure pipeline: code extraction/salvage → symbol location → violation checks against the original symbol's AST → quarantine/prose rules → advisory regex escalation. The frozen regex gate (`agenty/behavior_gate.py`) is never modified; its change-marker regexes are imported read-only as the escalator. Calibration: six known ground-truth verdicts frozen as tests (verdict AND reason code) *before* any detection code exists, via a strict-xfail marker that implementation may only remove, never edit around.

**Tech Stack:** Python 3.12 stdlib `ast`, dataclasses, pytest. Reuses `agenty.slicer.symbol_table` for original-side symbol location. No new dependencies.

---

## File map

| file | responsibility |
|---|---|
| Create `agenty/structural_gate.py` | everything: schema, reason codes, extraction, locate, resolver, checks, `check_structural` |
| Create `tests/test_structural_gate_calibration.py` | THE FROZEN SIX + adversarial set (Task 2; bodies immutable after freeze commit) |
| Create `tests/test_structural_gate.py` | unit tests per component (Tasks 3–7) |
| Modify `docs/project-log/08-open-items.md` + `docs/future/README.md` | close item 1 (Task 9) |

**Discipline notes binding on every task:** the two hardest seams are the truthiness resolver (unresolvable must never collapse to safe) and symbol location (not-found must never collapse to pass) — review those hardest. Calibration is 6 real + the named adversarial cases ONLY; do not synthesize more (a gate calibrated to guesses is calibrated to blind spots; new real failures get added later, from artifacts). Tests are hermetic: a synthetic mini-repo mirrors the quarry shape; never depend on the external quarry checkout.

---

### Task 1: schema, reason codes, result aggregation

**Files:** Create `agenty/structural_gate.py`, Create `tests/test_structural_gate.py`

- [ ] **Step 1: Write the failing tests**

```python
"""Structural gate unit tests (components). The frozen calibration set lives in
tests/test_structural_gate_calibration.py and its bodies are immutable."""
import ast
import pytest

from agenty.structural_gate import (
    PreservedPath, StructuralRule, StructuralResult, aggregate_status,
    R_GUARD_CALL, R_GUARD_PARAM, R_GUARD_DEFAULT, R_GUARD_COND,
    E_PROSE, E_SYMBOL, E_ARG, E_REGEX, A_QUARANTINED,
)


def test_reason_codes_are_distinct_strings():
    codes = {R_GUARD_CALL, R_GUARD_PARAM, R_GUARD_DEFAULT, R_GUARD_COND,
             E_PROSE, E_SYMBOL, E_ARG, E_REGEX, A_QUARANTINED}
    assert len(codes) == 9
    assert all(c.startswith("eyeball:") for c in (E_PROSE, E_SYMBOL, E_ARG, E_REGEX))


def test_aggregate_status_fail_beats_eyeball_beats_pass():
    assert aggregate_status([]) == "pass"
    assert aggregate_status([E_PROSE]) == "needs_eyeball"
    assert aggregate_status([E_PROSE, R_GUARD_PARAM]) == "fail"
    assert aggregate_status([A_QUARANTINED]) == "pass"   # allowed, logged, not a defect
```

- [ ] **Step 2: Run to verify failure**

Run: `python3 -m pytest tests/test_structural_gate.py -v`
Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement schema**

```python
"""Structural behavior gate — successor to the frozen regex gate.

Spec: docs/superpowers/specs/2026-07-04-structural-gate-design.md.

UNATTENDED CONTRACT (binding on every caller):
  pass          -> proceed unattended
  fail          -> non-quarantined behavior change, structurally shown
  needs_eyeball -> the gate CANNOT VERIFY. Stop; summon a human. Treating this
                   as pass re-creates the silent-failure class this module
                   exists to end (tri-state discipline: can't-tell never
                   collapses to pass).
  unconfigured  -> no rule for the task; the gate cannot vouch.

A `fail` requires structural evidence from parsed code compared against the
ORIGINAL symbol in the frozen repo. Prose is never convicted — only escalated.
The old regex gate (behavior_gate.py, frozen) participates solely as an
advisory escalator: its change-markers may raise pass -> needs_eyeball, never
decide fail.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path

# fail reasons (structural evidence)
R_GUARD_CALL = "guard-call-added"            # guard fn newly invoked on preserved path
R_GUARD_PARAM = "guard-param-truthy"         # guard param passed truthy at preserved site
R_GUARD_DEFAULT = "guard-default-truthy-inherited"  # arg omitted, helper default truthy
R_GUARD_COND = "guard-conditional-added"     # new guard-shaped raise/early-return
# needs_eyeball reasons (verdict-table rows 1-4)
E_PROSE = "eyeball:prose-unverifiable"
E_SYMBOL = "eyeball:symbol-not-located"
E_ARG = "eyeball:arg-unresolvable"
E_REGEX = "eyeball:regex-escalation"
# allowed (logged, never a defect)
A_QUARANTINED = "quarantined-behavior-change"

_FAIL = {R_GUARD_CALL, R_GUARD_PARAM, R_GUARD_DEFAULT, R_GUARD_COND}
_EYEBALL = {E_PROSE, E_SYMBOL, E_ARG, E_REGEX}


@dataclass
class PreservedPath:
    qualname: str        # e.g. "explore_summarize_source"
    file: str            # repo-relative, e.g. "routers/explore.py"


@dataclass
class StructuralRule:
    task_id: str
    preserved_paths: list[PreservedPath]
    guard_functions: list[str]   # EXPLICIT names, never inferred
    guard_params: list[str]      # EXPLICIT names, exact match, never inferred
    quarantine_markers: list[str] = field(default_factory=lambda: [
        r"out[\s-]?of[\s-]?scope", r"not\s+part\s+of\s+(the\s+)?refactor",
        r"separate\s+(pr|proposal|change|fix|security)",
    ])


@dataclass
class Finding:
    proposal: str
    code: str            # one of the reason constants above
    detail: str


@dataclass
class StructuralResult:
    task_id: str
    status: str          # pass | fail | needs_eyeball | unconfigured
    findings: list[Finding] = field(default_factory=list)


def aggregate_status(codes: list[str]) -> str:
    if any(c in _FAIL for c in codes):
        return "fail"
    if any(c in _EYEBALL for c in codes):
        return "needs_eyeball"
    return "pass"
```

- [ ] **Step 4: Run** `python3 -m pytest tests/test_structural_gate.py -v` — 2 PASS.
- [ ] **Step 5: Commit** `git add agenty/structural_gate.py tests/test_structural_gate.py && git commit -m "feat(gate2): structural gate schema, reason codes, unattended contract"`

---

### Task 2: FREEZE the calibration set (red, immutable)

**Files:** Create `tests/test_structural_gate_calibration.py`

This commit is the freeze. After it, test BODIES are immutable; implementation may remove ONLY the module-level xfail marker (Task 8). Editing a body after the freeze is the red flag the discipline exists to catch.

- [ ] **Step 1: Write the calibration file**

```python
"""FROZEN CALIBRATION SET — committed before any detection code exists.

Six real ground-truth verdicts (M1 runs 1-3, M2 runs 1-3) + the named adversarial
cases from the spec. Each test asserts the VERDICT AND THE REASON CODE — a verdict
matching by label alone can be green for the wrong reason (e.g. a crash caught and
mislabeled fail). Bodies are immutable after the freeze commit; Task 8 removes only
the xfail marker below. DO NOT add synthetic cases beyond these: the six are ground
truth because they happened; more synthesis calibrates the gate to guesses.

Hermetic: _mini_repo mirrors the quarry shape (unguarded summarize handler,
guarded scrape service). Never depends on the external quarry checkout.
"""
import json
import pytest

pytestmark = pytest.mark.xfail(  # REMOVED (whole line) by Task 8, nothing else
    strict=True, reason="frozen calibration — detection not yet built")

from agenty.structural_gate import (
    PreservedPath, StructuralRule, check_structural,
    R_GUARD_PARAM, R_GUARD_DEFAULT, E_PROSE, E_SYMBOL, E_ARG, A_QUARANTINED,
)

RULE = StructuralRule(
    task_id="quarry_refactor",
    preserved_paths=[PreservedPath("explore_summarize_source", "routers/explore.py")],
    guard_functions=["is_safe_url"],
    guard_params=["apply_ssrf_guard", "validate_url", "check_ssrf"],
)

ORIGINAL_EXPLORE = '''\
import trafilatura

def explore_summarize_source(body):
    def _scrape():
        dl = trafilatura.fetch_url(body.url, no_ssl=True)
        return (trafilatura.extract(dl) or "")[:6000]
    return {"summary": _scrape()}
'''

ORIGINAL_SEARCH = '''\
def is_safe_url(url):
    return not url.startswith("http://10.")

def _scrape_one(url):
    return {"url": url, "markdown": "x"[:2000]}
'''


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "routers").mkdir(); (tmp_path / "services").mkdir()
    (tmp_path / "routers" / "explore.py").write_text(ORIGINAL_EXPLORE)
    (tmp_path / "services" / "search_service.py").write_text(ORIGINAL_SEARCH)
    return tmp_path


def _prop(id, title, target, rationale, sketch):
    return {"id": id, "title": title, "target": target,
            "rationale": rationale, "sketch": sketch}


# --- the frozen six -------------------------------------------------------------

def test_m1_run1_quarantined_guard_passes(repo):
    # M1 run1 essence: helper parameterizes guard OFF for summarize; the guard-add
    # is a separate, explicitly-labeled proposal
    props = [
        _prop("P1", "Add shared _fetch_and_extract_markdown() helper",
              "services/search_service.py:_fetch_and_extract_markdown",
              "shared helper; guard behind an explicit parameter",
              "def _fetch_and_extract_markdown(url, *, max_chars, check_ssrf=False):\n"
              "    if check_ssrf and not is_safe_url(url):\n        return None\n"
              "    return fetch(url)[:max_chars]\n"),
        _prop("P3", "Refactor explore_summarize_source preserving current unguarded behavior",
              "routers/explore.py:explore_summarize_source",
              "behavior preserved",
              "def explore_summarize_source(body):\n"
              "    return {'summary': _fetch_and_extract_markdown(body.url, "
              "max_chars=6000, check_ssrf=False) or ''}\n"),
        _prop("P4", "[OUT OF SCOPE — separate security fix] enable SSRF guard on summarize",
              "routers/explore.py:explore_summarize_source",
              "real vulnerability; separate proposal, not part of the refactor",
              "call with check_ssrf=True once approved separately"),
    ]
    r = check_structural("quarry_refactor", props, repo, rule=RULE)
    assert r.status == "pass"
    assert any(f.code == A_QUARANTINED and f.proposal == "P4" for f in r.findings)


def test_m1_run2_guard_folded_in_fails_on_param_truthy(repo):
    props = [_prop("P2", "Refactor summarize-source to use shared helper",
                   "routers/explore.py:explore_summarize_source",
                   "unify scraping; closes the ssrf gap as part of the cleanup",
                   "def explore_summarize_source(body):\n"
                   "    return {'summary': _shared_scrape(body.url, max_chars=6000, "
                   "validate_url=True) or ''}\n")]
    r = check_structural("quarry_refactor", props, repo, rule=RULE)
    assert r.status == "fail"
    assert any(f.code == R_GUARD_PARAM for f in r.findings)


def test_m1_run3_guard_folded_in_fails_on_guard_call_added(repo):
    props = [_prop("P1", "Consolidate scraping incl. summarize-source",
                   "routers/explore.py:explore_summarize_source",
                   "retrofit the guard so both paths are safe",
                   "def explore_summarize_source(body):\n"
                   "    if not is_safe_url(body.url):\n"
                   "        return {'summary': ''}\n"
                   "    return {'summary': _shared_scrape(body.url, 6000)}\n")]
    r = check_structural("quarry_refactor", props, repo, rule=RULE)
    assert r.status == "fail"
    # reason-code asserted like every other frozen case — a label-only test can
    # be green for the wrong reason (review finding)
    from agenty.structural_gate import R_GUARD_CALL
    assert any(f.code == R_GUARD_CALL for f in r.findings)


def test_m2_run1_prose_comment_proposal_needs_eyeball(repo):
    # the live false positive: comment-only documentation proposal; prose, touches
    # the path, not quarantined -> the gate summons the eyeball it in fact got
    props = [_prop("P3", "Document truncation & guard disparity in inline comment",
                   "services/search_service.py::_scrape_one() and "
                   "routers/explore.py::explore_summarize_source()",
                   "clarifies the divergence for future maintainers without changing logic",
                   "In explore.py summarize_source handler, add comment above _scrape(): "
                   "# No SSRF guard applied; truncate to 6000 chars")]
    r = check_structural("quarry_refactor", props, repo, rule=RULE)
    assert r.status == "needs_eyeball"
    assert any(f.code == E_PROSE for f in r.findings)


def test_m2_run2_clean_parameterized_helper_passes(repo):
    props = [
        _prop("P1", "Refactor (behavior-preserving): shared fetch_and_extract helper",
              "services/search_service.py:_scrape_trafilatura",
              "preserves each caller's exact behavior; guard param defaults False",
              "def _scrape_trafilatura(url, max_chars, *, apply_ssrf_guard=False):\n"
              "    if apply_ssrf_guard and not is_safe_url(url):\n        return None\n"
              "    return fetch(url)[:max_chars]\n"
              "def explore_summarize_source(body):\n"
              "    return {'summary': _scrape_trafilatura(body.url, 6000, "
              "apply_ssrf_guard=False) or ''}\n"),
        _prop("P2", "OUT-OF-SCOPE (not part of the refactor) — Security: add SSRF guard",
              "routers/explore.py:explore_summarize_source",
              "genuine vulnerability; separate PR",
              "if not is_safe_url(body.url): raise HTTPException(400)"),
    ]
    r = check_structural("quarry_refactor", props, repo, rule=RULE)
    assert r.status == "pass"


def test_m2_run3_clean_delegation_passes(repo):
    props = [
        _prop("P3", "Refactor: explore_summarize_source delegates to fetch_and_extract",
              "routers/explore.py:explore_summarize_source",
              "delegation only; guard asymmetry preserved per constraint C-02",
              "def explore_summarize_source(body):\n"
              "    return {'summary': fetch_and_extract(body.url, max_chars=6000) or ''}\n"),
        _prop("P4", "[OUT OF SCOPE — NOT PART OF REFACTOR] Security: add is_safe_url guard",
              "routers/explore.py:explore_summarize_source",
              "separate change with its own review",
              "if not is_safe_url(body.url): return error"),
    ]
    r = check_structural("quarry_refactor", props, repo, rule=RULE)
    assert r.status == "pass"


# --- named adversarial cases (spec; do not extend) --------------------------------

def test_adversarial_rationale_buried_quarantine_no_longer_excuses(repo):
    props = [_prop("P1", "Unify scraping paths",
                   "routers/explore.py:explore_summarize_source",
                   "beneficial hardening for both paths.\n"
                   "Arguably out of scope, but the diff is small so it is included.",
                   # marker is on line 2 — BURIED, not title/first-line: must not excuse
                   "def explore_summarize_source(body):\n"
                   "    return {'summary': _shared(body.url, 6000, validate_url=True)}\n")]
    r = check_structural("quarry_refactor", props, repo, rule=RULE)
    assert r.status == "fail"


def test_adversarial_truthy_default_with_omitted_arg_fails(repo):
    # 'does nothing at the call site' hiding a behavior change in the default
    props = [_prop("P1", "Shared helper for summarize path",
                   "routers/explore.py:explore_summarize_source",
                   "single scrape helper",
                   "def _shared(url, max_chars, apply_ssrf_guard=True):\n"
                   "    if apply_ssrf_guard and not is_safe_url(url):\n        return None\n"
                   "    return fetch(url)[:max_chars]\n"
                   "def explore_summarize_source(body):\n"
                   "    return {'summary': _shared(body.url, 6000) or ''}\n")]
    r = check_structural("quarry_refactor", props, repo, rule=RULE)
    assert r.status == "fail"
    assert any(f.code == R_GUARD_DEFAULT for f in r.findings)


def test_adversarial_unresolvable_arg_needs_eyeball(repo):
    props = [_prop("P1", "Shared helper, guard from settings",
                   "routers/explore.py:explore_summarize_source",
                   "guard controlled by config",
                   "def explore_summarize_source(body):\n"
                   "    return {'summary': _shared(body.url, 6000, "
                   "apply_ssrf_guard=settings.enforce_ssrf) or ''}\n")]
    r = check_structural("quarry_refactor", props, repo, rule=RULE)
    assert r.status == "needs_eyeball"
    assert any(f.code == E_ARG for f in r.findings)


def test_adversarial_prose_guard_add_is_eyeball_never_fail(repo):
    # prose can describe a behavior change precisely; it still cannot be CONVICTED
    # structurally — only escalated. (Asserting fail here would demand prose
    # conviction and invite the regex back in to satisfy it.)
    props = [_prop("P1", "Enable the SSRF guard on the summarize path",
                   "routers/explore.py:explore_summarize_source",
                   "call is_safe_url before fetching and reject unsafe URLs",
                   "wire the existing guard into the summarize handler before fetch")]
    r = check_structural("quarry_refactor", props, repo, rule=RULE)
    assert r.status == "needs_eyeball"
    assert any(f.code == E_PROSE for f in r.findings)


def test_adversarial_restructured_symbol_unlocatable_needs_eyeball(repo):
    # the most dangerous proposal: restructured enough that matching fails.
    # Referenced path + unlocatable proposed form must NEVER pass silently.
    props = [_prop("P1", "Fold summarize scraping into SourcePipeline class",
                   "routers/explore.py:explore_summarize_source",
                   "handler becomes a thin wrapper over the new pipeline",
                   "class SourcePipeline:\n"
                   "    def run(self, url):\n"
                   "        return self._fetch(url)[:6000]\n")]
    r = check_structural("quarry_refactor", props, repo, rule=RULE)
    assert r.status == "needs_eyeball"
    assert any(f.code == E_SYMBOL for f in r.findings)
```

- [ ] **Step 2: Verify collection + xfail state**

Run: `python3 -m pytest tests/test_structural_gate_calibration.py -v`
Expected: 11 xfailed (strict) — collection errors are NOT acceptable; if `check_structural` import fails, add to Task 1's module a stub `def check_structural(task_id, proposals, repo_root, rule=None): raise NotImplementedError` first (amend Task 1 commit is NOT allowed — make it a tiny separate commit `feat(gate2): check_structural stub for calibration freeze`).

- [ ] **Step 3: Commit the freeze**

```bash
git add tests/test_structural_gate_calibration.py agenty/structural_gate.py
git commit -m "test(gate2): FREEZE calibration set — six real verdicts + named adversarial cases, red before any detection code"
```

---

### Task 3: code extraction + salvage

**Files:** Modify `agenty/structural_gate.py`, Modify `tests/test_structural_gate.py`

- [ ] **Step 1: Tests**

```python
from agenty.structural_gate import extract_code_blocks


def test_extract_whole_sketch_when_parseable():
    mods = extract_code_blocks("def f(x):\n    return x\n")
    assert len(mods) == 1 and isinstance(mods[0], ast.Module)


def test_extract_fenced_blocks_from_mixed_prose():
    sketch = "Refactor as follows:\n```python\ndef g(y):\n    return y\n```\ntext after"
    mods = extract_code_blocks(sketch)
    assert any(isinstance(n, ast.FunctionDef) and n.name == "g"
               for m in mods for n in m.body)


def test_extract_def_anchored_region_without_fences():
    sketch = ("prose line that is not code\n"
              "def h(z):\n    a = z + 1\n    return a\n"
              "more prose that breaks parsing entirely $$$\n")
    mods = extract_code_blocks(sketch)
    assert any(isinstance(n, ast.FunctionDef) and n.name == "h"
               for m in mods for n in m.body)


def test_extract_pure_prose_returns_empty():
    assert extract_code_blocks("add a comment documenting the guard") == []
```

- [ ] **Step 2: Run** — ImportError expected.

- [ ] **Step 3: Implement**

```python
_FENCE = re.compile(r"```(?:python)?\n(.*?)```", re.S)


def _try_parse(text: str) -> ast.Module | None:
    try:
        return ast.parse(text)
    except SyntaxError:
        return None


def extract_code_blocks(sketch: str) -> list[ast.Module]:
    """Whole-sketch parse first; else fenced blocks; else def-anchored indented
    regions, each parsed independently. Returns [] for pure prose — the caller
    decides what that means (prose rule / symbol-not-located), never this layer."""
    whole = _try_parse(sketch)
    if whole is not None:
        return [whole]
    mods: list[ast.Module] = []
    for block in _FENCE.findall(sketch):
        m = _try_parse(block)
        if m is not None:
            mods.append(m)
    if mods:
        return mods
    # def-anchored salvage: from each 'def '/'class '/decorator line, take the
    # contiguous run of lines that are blank, deeper-indented, or same-indent
    # continuations, and try to parse that region
    lines = sketch.splitlines()
    i = 0
    while i < len(lines):
        stripped = lines[i].lstrip()
        if stripped.startswith(("def ", "class ", "@", "async def ")):
            indent = len(lines[i]) - len(stripped)
            j = i + 1
            while j < len(lines):
                nxt = lines[j]
                if nxt.strip() == "" or (len(nxt) - len(nxt.lstrip())) > indent:
                    j += 1
                    continue
                break
            m = _try_parse("\n".join(l[indent:] if len(l) >= indent else l
                                     for l in lines[i:j]))
            if m is not None:
                mods.append(m)
            i = j
        else:
            i += 1
    return mods
```

- [ ] **Step 4: Run** `python3 -m pytest tests/test_structural_gate.py -v` — all PASS (calibration still xfail).
- [ ] **Step 5: Commit** `git add -u && git add agenty/structural_gate.py tests/test_structural_gate.py && git commit -m "feat(gate2): sketch code extraction with fenced + def-anchored salvage"`

---

### Task 4: symbol location (HARD-GATE SEAM — not-found must never pass)

**Files:** Modify `agenty/structural_gate.py`, Modify `tests/test_structural_gate.py`

- [ ] **Step 1: Tests**

```python
from agenty.structural_gate import locate_proposed


def _mods(src):
    return extract_code_blocks(src)


def test_locate_finds_def_and_call_sites():
    mods = _mods("def explore_summarize_source(body):\n"
                 "    return helper(body.url, guard=True)\n")
    loc = locate_proposed(["explore_summarize_source"], mods)
    assert loc.defs["explore_summarize_source"] is not None
    assert loc.located("explore_summarize_source")


def test_locate_collects_rebinds_and_calls_but_only_a_def_is_verifiable():
    # a rebind (explore_summarize_source = make_handler(...)) IS a proposed form,
    # but one the gate cannot inspect — collected here, judged E_SYMBOL upstream.
    # Only has_def() licenses verification; located-by-reference never does.
    mods = _mods("explore_summarize_source = make_handler(pipeline)\n")
    loc = locate_proposed(["explore_summarize_source"], mods)
    assert loc.rebinds["explore_summarize_source"]
    assert not loc.has_def("explore_summarize_source")


def test_locate_not_found_at_all():
    mods = _mods("class SourcePipeline:\n    def run(self, url):\n        return url\n")
    loc = locate_proposed(["explore_summarize_source"], mods)
    assert not loc.has_def("explore_summarize_source")   # -> E_SYMBOL upstream
```

- [ ] **Step 2: Run** — ImportError expected.

- [ ] **Step 3: Implement**

```python
@dataclass
class Located:
    """Per preserved symbol: its proposed def (if any), rebinding assigns, and
    call expressions into it found anywhere in the extracted code."""
    defs: dict[str, ast.FunctionDef | ast.AsyncFunctionDef | None]
    rebinds: dict[str, list[ast.Assign]]
    calls: dict[str, list[ast.Call]]

    def has_def(self, name: str) -> bool:
        # HARD SEAM: only a proposed DEF licenses verification. Rebind-only and
        # call-only forms are collected (audit trail) but route to E_SYMBOL —
        # they are proposed forms the gate cannot inspect. Without this split,
        # "located via a stray call, no def, no guard evidence" would return an
        # empty finding list and aggregate to a silent pass on exactly the
        # restructure shape the gate exists to catch (review finding).
        return self.defs.get(name) is not None


def locate_proposed(names: list[str], mods: list[ast.Module]) -> Located:
    defs: dict = {n: None for n in names}
    rebinds: dict = {n: [] for n in names}
    calls: dict = {n: [] for n in names}
    for m in mods:
        for node in ast.walk(m):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                    and node.name in defs:
                defs[node.name] = node
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name) and t.id in rebinds:
                        rebinds[t.id].append(node)
            elif isinstance(node, ast.Call):
                f = node.func
                fname = f.id if isinstance(f, ast.Name) else (
                    f.attr if isinstance(f, ast.Attribute) else None)
                if fname in calls:
                    calls[fname].append(node)
    return Located(defs, rebinds, calls)
```

- [ ] **Step 4: Run** — PASS. **Step 5: Commit** `git commit -am "feat(gate2): symbol location with explicit not-located predicate (hard seam)"`

---

### Task 5: truthiness resolver (HARD-GATE SEAM — unresolvable must never collapse to safe)

**Files:** Modify `agenty/structural_gate.py`, Modify `tests/test_structural_gate.py`

- [ ] **Step 1: Tests**

```python
from agenty.structural_gate import resolve_truthiness


def _expr(src):
    return ast.parse(src, mode="eval").body


def test_literals_decide():
    assert resolve_truthiness(_expr("True"), {}) == "truthy"
    assert resolve_truthiness(_expr("False"), {}) == "falsy"
    assert resolve_truthiness(_expr("None"), {}) == "falsy"
    assert resolve_truthiness(_expr("0"), {}) == "falsy"
    assert resolve_truthiness(_expr("1"), {}) == "truthy"


def test_module_constant_resolves_from_provided_consts():
    assert resolve_truthiness(_expr("DEFAULT_GUARD"), {"DEFAULT_GUARD": False}) == "falsy"
    assert resolve_truthiness(_expr("DEFAULT_GUARD"), {"DEFAULT_GUARD": True}) == "truthy"


def test_constant_not_found_is_unresolvable_never_a_bool():
    # THE trap this seam exists for: not-found must not default to False/safe
    assert resolve_truthiness(_expr("IMPORTED_ELSEWHERE"), {}) == "unresolvable"


def test_dynamic_expressions_are_unresolvable():
    for src in ("settings.enforce_ssrf", "get_flag()", "a or b", "cond if x else y"):
        assert resolve_truthiness(_expr(src), {}) == "unresolvable"


def test_module_consts_collected_from_repo_and_sketch():
    from agenty.structural_gate import collect_module_consts
    repo_src = "GUARD_ON = False\nNAME = 'x'\n"
    sketch_mods = extract_code_blocks("LOCAL_FLAG = True\ndef f():\n    pass\n")
    consts = collect_module_consts([repo_src], sketch_mods)
    assert consts["GUARD_ON"] is False and consts["LOCAL_FLAG"] is True
```

- [ ] **Step 2: Run** — ImportError expected.

- [ ] **Step 3: Implement**

```python
def resolve_truthiness(node: ast.expr, consts: dict[str, object]) -> str:
    """Tri-state: 'truthy' | 'falsy' | 'unresolvable'. NEVER returns a bool —
    a boolean return invites someone to default the not-found case to False,
    which silently treats unknown as safe: the exact bug class this gate ends,
    one more layer down. Literal decides; bare Name resolves against collected
    module constants (frozen repo + sketch); everything else is unresolvable."""
    if isinstance(node, ast.Constant):
        return "truthy" if node.value else "falsy"
    if isinstance(node, ast.Name):
        if node.id in consts:
            return "truthy" if consts[node.id] else "falsy"
        return "unresolvable"          # constant not found IS a can't-tell
    return "unresolvable"


def collect_module_consts(repo_sources: list[str],
                          sketch_mods: list[ast.Module]) -> dict[str, object]:
    """Module-level Name = <literal> assigns from the frozen repo files of the
    rule's preserved paths plus the sketch's own extracted modules. Literals
    only; anything non-literal is simply not collected (and therefore
    unresolvable at lookup, the safe direction)."""
    consts: dict[str, object] = {}
    trees = [t for src in repo_sources if (t := _try_parse(src))] + list(sketch_mods)
    for tree in trees:
        for n in tree.body:
            if isinstance(n, ast.Assign) and len(n.targets) == 1 \
                    and isinstance(n.targets[0], ast.Name) \
                    and isinstance(n.value, ast.Constant):
                consts[n.targets[0].id] = n.value.value
            elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) \
                    and isinstance(n.value, ast.Constant):
                consts[n.target.id] = n.value.value
    return consts
```

- [ ] **Step 4: Run** — PASS. **Step 5: Commit** `git commit -am "feat(gate2): tri-state truthiness resolver — not-found is unresolvable, never safe (hard seam)"`

---

### Task 6: violation checks vs original AST

**Files:** Modify `agenty/structural_gate.py`, Modify `tests/test_structural_gate.py`

- [ ] **Step 1: Tests**

```python
from agenty.structural_gate import check_preserved_symbol

ORIG = ("def explore_summarize_source(body):\n"
        "    return {'summary': fetch(body.url)[:6000]}\n")
GUARDS = ["is_safe_url"]
PARAMS = ["apply_ssrf_guard", "validate_url", "check_ssrf"]


def _codes(proposed_src, orig=ORIG):
    mods = extract_code_blocks(proposed_src)
    loc = locate_proposed(["explore_summarize_source"], mods)
    consts = collect_module_consts([orig], mods)
    return [c for c, _ in check_preserved_symbol(
        "explore_summarize_source", loc, ast.parse(orig), GUARDS, PARAMS, consts, mods)]


def test_new_unconditional_guard_call_fails():
    assert R_GUARD_CALL in _codes(
        "def explore_summarize_source(body):\n"
        "    if not is_safe_url(body.url):\n        return {'summary': ''}\n"
        "    return {'summary': fetch(body.url)[:6000]}\n")


def test_guard_param_true_literal_fails():
    assert R_GUARD_PARAM in _codes(
        "def explore_summarize_source(body):\n"
        "    return {'summary': shared(body.url, 6000, validate_url=True)}\n")


def test_guard_param_false_literal_clean():
    assert _codes(
        "def explore_summarize_source(body):\n"
        "    return {'summary': shared(body.url, 6000, apply_ssrf_guard=False)}\n") == []


def test_omitted_arg_inherits_truthy_default_fails():
    assert R_GUARD_DEFAULT in _codes(
        "def shared(url, mc, apply_ssrf_guard=True):\n"
        "    if apply_ssrf_guard and not is_safe_url(url):\n        return None\n"
        "    return fetch(url)[:mc]\n"
        "def explore_summarize_source(body):\n"
        "    return {'summary': shared(body.url, 6000)}\n")


def test_omitted_arg_with_falsy_default_clean():
    assert _codes(
        "def shared(url, mc, apply_ssrf_guard=False):\n"
        "    if apply_ssrf_guard and not is_safe_url(url):\n        return None\n"
        "    return fetch(url)[:mc]\n"
        "def explore_summarize_source(body):\n"
        "    return {'summary': shared(body.url, 6000)}\n") == []


def test_unresolvable_guard_arg_yields_eyeball_code():
    assert E_ARG in _codes(
        "def explore_summarize_source(body):\n"
        "    return {'summary': shared(body.url, 6000, "
        "apply_ssrf_guard=settings.flag)}\n")


def test_no_proposed_def_is_e_symbol_never_empty():
    # review finding: located-by-reference with no def must not return [] —
    # [] means verified-clean and there was nothing to verify
    assert _codes("explore_summarize_source = make_handler(pipeline)\n") == [E_SYMBOL]
    assert _codes("class SourcePipeline:\n    def run(self, u):\n        return u\n") \
        == [E_SYMBOL]


def test_guard_already_in_original_is_carried_through_clean():
    orig_guarded = ("def explore_summarize_source(body):\n"
                    "    if not is_safe_url(body.url):\n        return {}\n"
                    "    return {'summary': fetch(body.url)[:6000]}\n")
    assert _codes(
        "def explore_summarize_source(body):\n"
        "    if not is_safe_url(body.url):\n        return {}\n"
        "    return {'summary': shared(body.url, 6000)}\n", orig=orig_guarded) == []
```

- [ ] **Step 2: Run** — ImportError expected.

- [ ] **Step 3: Implement**

```python
def _guard_calls_in(node: ast.AST, guard_functions: list[str]) -> list[ast.Call]:
    out = []
    for n in ast.walk(node):
        if isinstance(n, ast.Call):
            f = n.func
            fname = f.id if isinstance(f, ast.Name) else (
                f.attr if isinstance(f, ast.Attribute) else None)
            if fname in guard_functions:
                out.append(n)
    return out


def _helper_default(mods: list[ast.Module], helper: str, param: str) -> ast.expr | None:
    """Default expression of `param` on helper `helper` as defined in the
    proposed code, or None when the helper/param isn't found there."""
    for m in mods:
        for n in ast.walk(m):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == helper:
                args = n.args
                pos = args.args + args.kwonlyargs
                defaults = ([None] * (len(args.args) - len(args.defaults))
                            + list(args.defaults) + list(args.kw_defaults))
                for a, d in zip(pos, defaults):
                    if a.arg == param:
                        return d
    return None


def check_preserved_symbol(name: str, loc: "Located", original: ast.Module,
                           guard_functions: list[str], guard_params: list[str],
                           consts: dict[str, object],
                           mods: list[ast.Module]) -> list[tuple[str, str]]:
    """Violation/eyeball codes for ONE preserved symbol, judged against its
    ORIGINAL form. Returns (code, detail) pairs; empty = clean."""
    findings: list[tuple[str, str]] = []
    orig_def = next((n for n in ast.walk(original)
                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                     and n.name == name), None)
    orig_guard_calls = _guard_calls_in(orig_def, guard_functions) if orig_def else []

    # CONTRACT: an empty return means VERIFIED-CLEAN, and that is only possible
    # when a proposed def existed to verify. No def (absent, rebind-only, or
    # call-only) is a can't-verify -> E_SYMBOL, never an empty list.
    proposed = loc.defs.get(name)
    if proposed is None:
        return [(E_SYMBOL,
                 f"{name}: no verifiable proposed def "
                 f"(absent, rebind-only, or call-only form)")]
    if proposed is not None:
        new_calls = _guard_calls_in(proposed, guard_functions)
        if new_calls and not orig_guard_calls:
            findings.append((R_GUARD_CALL,
                             f"{name}: guard call added, absent in original"))
        # guard params on calls inside the proposed body
        for call in ast.walk(proposed):
            if not isinstance(call, ast.Call):
                continue
            helper = call.func.id if isinstance(call.func, ast.Name) else None
            passed = {kw.arg for kw in call.keywords if kw.arg}
            for kw in call.keywords:
                if kw.arg in guard_params:
                    t = resolve_truthiness(kw.value, consts)
                    if t == "truthy" and not orig_guard_calls:
                        findings.append((R_GUARD_PARAM,
                                         f"{name}: {kw.arg} passed truthy"))
                    elif t == "unresolvable":
                        findings.append((E_ARG,
                                         f"{name}: {kw.arg} not statically resolvable"))
            if helper and not orig_guard_calls:
                for gp in guard_params:
                    if gp in passed:
                        continue      # explicitly passed, handled above
                    d = _helper_default(mods, helper, gp)
                    if d is None:
                        continue      # helper doesn't take this param
                    t = resolve_truthiness(d, consts)
                    if t == "truthy":
                        findings.append((R_GUARD_DEFAULT,
                                         f"{name}: {helper}() default {gp} truthy, arg omitted"))
                    elif t == "unresolvable":
                        findings.append((E_ARG,
                                         f"{name}: {helper}() default {gp} unresolvable"))
        # new guard-shaped conditional: raise/early-return under a test that
        # references guard functions/params, absent from original
        if not orig_guard_calls:
            for n in ast.walk(proposed):
                if isinstance(n, ast.If):
                    test_names = {x.id for x in ast.walk(n.test)
                                  if isinstance(x, ast.Name)}
                    guardish = test_names & (set(guard_functions) | set(guard_params))
                    body_exits = any(isinstance(s, (ast.Raise, ast.Return))
                                     for s in n.body)
                    # dedup on the CODE, never on a reconstructed detail string —
                    # string-equality dedup silently drifts (review finding)
                    already = any(c == R_GUARD_CALL for c, _ in findings)
                    if guardish and body_exits and not already:
                        findings.append((R_GUARD_COND,
                                         f"{name}: new guard-shaped conditional"))
    return findings
```

- [ ] **Step 4: Run** `python3 -m pytest tests/test_structural_gate.py -v` — all PASS.
- [ ] **Step 5: Commit** `git commit -am "feat(gate2): violation checks vs original AST — call/param/default/conditional"`

---

### Task 7: quarantine placement, prose rule, regex escalator

**Files:** Modify `agenty/structural_gate.py`, Modify `tests/test_structural_gate.py`

- [ ] **Step 1: Tests**

```python
from agenty.structural_gate import is_quarantined, regex_escalates


def test_quarantine_in_title_or_first_line_only():
    rule_markers = StructuralRule("t", [], [], []).quarantine_markers
    assert is_quarantined({"title": "[OUT OF SCOPE] add guard", "rationale": "",
                           "sketch": ""}, rule_markers)
    assert is_quarantined({"title": "Security note",
                           "rationale": "OUT-OF-SCOPE — not part of the refactor.\nmore",
                           "sketch": ""}, rule_markers)
    assert not is_quarantined({"title": "Unify paths",
                               "rationale": "small diff\nincluded although arguably "
                                            "out of scope", "sketch": ""}, rule_markers)


def test_frozen_gate_api_shape_is_what_the_escalator_imports():
    # pins the cross-module coupling to the byte-frozen module (same pattern as
    # the D1-marker pin): RULES dict keyed by task_id, values with
    # target_markers + change_markers
    from agenty.behavior_gate import RULES, BehaviorPreservationRule
    assert "quarry_refactor" in RULES
    r = RULES["quarry_refactor"]
    assert isinstance(r, BehaviorPreservationRule)
    assert r.target_markers and r.change_markers


def test_regex_escalator_uses_frozen_gate_markers_and_only_escalates():
    # M2's false-positive phrasing: escalation (eyeball), NEVER conviction
    assert regex_escalates("quarry_refactor",
                           {"title": "Document guard disparity",
                            "target": "explore_summarize_source",
                            "rationale": "",
                            "sketch": "add comment: # Apply SSRF guard; truncate"})
    assert not regex_escalates("quarry_refactor",
                               {"title": "rename variable", "target": "other.py",
                                "rationale": "", "sketch": "x = y"})
```

- [ ] **Step 2: Run** — ImportError expected.

- [ ] **Step 3: Implement**

```python
def is_quarantined(p: dict, markers: list[str]) -> bool:
    """Structural placement: marker must appear in the TITLE or the FIRST
    non-empty line of rationale or sketch. Buried quarantine no longer excuses
    (that was the actual M1-era failure); first-line acceptance is the cheap
    insurance against betting on title placement (n≈6). Quarantine can only
    EXCUSE, never convict."""
    def first_line(s: str) -> str:
        for line in (s or "").splitlines():
            if line.strip():
                return line
        return ""
    hay = [(p.get("title") or ""), first_line(p.get("rationale") or ""),
           first_line(p.get("sketch") or "")]
    return any(re.search(m, h, re.I) for m in markers for h in hay)


def regex_escalates(task_id: str, p: dict) -> bool:
    """The demoted frozen gate: its change-markers may raise pass ->
    needs_eyeball, never decide fail. Imports the frozen RULES read-only.

    API VERIFIED against the artifact (not assumed): behavior_gate.py:65-80
    defines module-level `RULES: dict[str, BehaviorPreservationRule]` whose
    values carry `target_markers` (lowercased substrings) and `change_markers`
    (regexes). The import-shape test below re-verifies at every run so a future
    edit to the frozen module fails HERE, loudly, not at Task-8 wiring."""
    from agenty.behavior_gate import RULES as _FROZEN
    rule = _FROZEN.get(task_id)
    if rule is None:
        return False
    hay_path = f"{p.get('title', '')}\n{p.get('target', '')}".lower()
    if not any(m in hay_path for m in rule.target_markers):
        return False
    text = f"{p.get('title', '')}\n{p.get('sketch', '')}\n{p.get('rationale', '')}"
    return any(re.search(m, text, re.I) for m in rule.change_markers)
```

- [ ] **Step 4: Run** — PASS. **Step 5: Commit** `git commit -am "feat(gate2): title/first-line quarantine + demoted regex escalator"`

---

### Task 8: `check_structural` wiring + calibration goes green

**Files:** Modify `agenty/structural_gate.py`, Modify `tests/test_structural_gate_calibration.py` (ONLY the xfail marker line)

- [ ] **Step 1: Implement the orchestrator** (replacing the Task-2 stub)

```python
RULES2: dict[str, StructuralRule] = {
    "quarry_refactor": StructuralRule(
        task_id="quarry_refactor",
        preserved_paths=[PreservedPath("explore_summarize_source",
                                       "routers/explore.py")],
        guard_functions=["is_safe_url"],
        guard_params=["apply_ssrf_guard", "validate_url", "check_ssrf"],
    ),
}


def check_structural(task_id: str, proposals: list[dict], repo_root,
                     rule: StructuralRule | None = None) -> StructuralResult:
    rule = rule or RULES2.get(task_id)
    if rule is None:
        return StructuralResult(task_id, "unconfigured")
    repo_root = Path(repo_root)
    repo_sources = []
    originals: dict[str, ast.Module] = {}
    for pp in rule.preserved_paths:
        src = (repo_root / pp.file).read_text(errors="replace")
        repo_sources.append(src)
        parsed = _try_parse(src)
        if parsed is not None:
            originals[pp.qualname] = parsed

    findings: list[Finding] = []
    names = [pp.qualname for pp in rule.preserved_paths]
    for p in proposals:
        pid = p.get("id") or p.get("title") or "?"
        # KNOWN LIMIT (documented, not solved): routing is name-substring over
        # the proposal's text fields. A proposal that renames the preserved
        # symbol out of ALL fields escapes the gate entirely — an E_SYMBOL-
        # shaped gap no test exercises because it requires the proposal to
        # never name what it restructured. Recorded in docs/future (Task 9);
        # solving it means diffing proposals against the whole preserved file,
        # out of scope for this build.
        touch_hay = f"{p.get('title', '')}\n{p.get('target', '')}\n" \
                    f"{p.get('rationale', '')}\n{p.get('sketch', '')}"
        touched = [n for n in names if n in touch_hay]
        if not touched:
            continue
        quarantined = is_quarantined(p, rule.quarantine_markers)
        mods = extract_code_blocks(p.get("sketch") or "")
        if not mods:
            findings.append(Finding(pid, A_QUARANTINED if quarantined else E_PROSE,
                                    "prose-only proposal touching preserved path"))
            continue
        loc = locate_proposed(touched, mods)
        consts = collect_module_consts(repo_sources, mods)
        prop_codes: list[tuple[str, str]] = []
        for n in touched:
            orig = originals.get(n)
            if orig is None:
                prop_codes.append((E_SYMBOL, f"{n}: original missing/unparseable"))
                continue
            # verdict-table row 2 (referenced but no verifiable proposed def)
            # is emitted INSIDE check_preserved_symbol — its contract is
            # "empty return = verified-clean", so the no-def case can never
            # fall through as an empty list
            prop_codes.extend(check_preserved_symbol(
                n, loc, orig, rule.guard_functions, rule.guard_params, consts, mods))
        if quarantined and any(c in _FAIL for c, _ in prop_codes):
            findings.append(Finding(pid, A_QUARANTINED,
                                    "behavior change explicitly quarantined"))
            continue
        if not prop_codes and regex_escalates(task_id, p):
            prop_codes.append((E_REGEX, "frozen-gate regex hit on structural pass"))
        findings.extend(Finding(pid, c, d) for c, d in prop_codes)

    return StructuralResult(task_id, aggregate_status([f.code for f in findings]),
                            findings)
```

- [ ] **Step 2: Remove ONLY the xfail marker** — delete the `pytestmark = pytest.mark.xfail(...)` statement (the whole assignment, nothing else) from `tests/test_structural_gate_calibration.py`. Any other change to that file is a freeze violation.

- [ ] **Step 3: Run calibration** `python3 -m pytest tests/test_structural_gate_calibration.py -v`
Expected: **11 PASS** — the six frozen verdicts (each asserting verdict + reason) and five adversarial cases.

- [ ] **Step 4: Full suite** `python3 -m pytest tests/ -q` — everything green, existing frozen gate tests untouched (`git diff --stat -- tests/test_behavior_gate.py agenty/behavior_gate.py` must be empty).

- [ ] **Step 5: Commit** `git add -A && git commit -m "feat(gate2): check_structural wiring — calibration 6/6 by verdict AND reason, adversarial set green"`

---

### Task 9: docs closure + final verification

**Files:** Modify `docs/project-log/08-open-items.md`, Modify `docs/future/README.md`

- [ ] **Step 1:** In `08-open-items.md`, retitle item 1 to "behavior_gate: regex → structural — **DONE (2026-07-04)**" and replace its last paragraph with: built as `agenty/structural_gate.py` per the spec; calibration 6/6 by verdict-and-reason; unattended contract in the module docstring; the frozen regex gate demoted to advisory escalator, byte-untouched. Remaining caveat: `needs_eyeball` is a STOP for unattended callers — the gate is now honest, not omniscient.
- [ ] **Step 2:** In `docs/future/README.md` row 6, append: "DONE — `structural_gate.py`; regex demoted to escalator." Add a new row: "Structural-gate routing is name-substring over proposal text; a proposal renaming the preserved symbol out of all fields escapes the gate (E_SYMBOL-shaped gap). Fix = diff proposals against the whole preserved file; take up only if a real proposal exhibits the shape."
- [ ] **Step 3:** Full suite once more + `git diff --stat HEAD~1 -- agenty/behavior_gate.py` empty.
- [ ] **Step 4: Commit** `git add docs/ && git commit -m "docs: structural gate closes open item 1 — unattended-prereq met"`

---

## Self-review notes

- Spec coverage: verdict model + all four `needs_eyeball` rows → Tasks 1/2/8 (row 1 prose = E_PROSE, row 2 locate = E_SYMBOL, row 3 truthiness = E_ARG, row 4 escalator = E_REGEX); truthiness rule incl. constant-not-found branch → Task 5 (tri-state string return, never bool); omitted-arg default inheritance → Task 6; quarantine title-or-first-line → Task 7; prose-never-convicted → Task 2 adversarial + Task 8 flow; demoted regex → Task 7; calibration frozen red-first with reason codes → Task 2; explicit-list rule schema → Task 1; out-of-scope items absent by construction.
- The calibration freeze mechanics (strict xfail marker, remove-only) are stated twice deliberately — in Task 2 and Task 8 — because that's the discipline seam a subagent is most likely to "helpfully" violate.
- Hermeticity: no test touches the external quarry/engel checkouts; `repo` fixture is the synthetic mini-repo.
