# M2 Symbol-Level Slicing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the M2 slicer per the frozen spec (`docs/superpowers/specs/2026-07-02-m2-symbol-slicing-design.md`): `tree_p.json → tree_p2.json`, elide-bodies rendering, deterministic enforcement, arm P2 — without touching M1 behavior.

**Architecture:** Two new modules split LLM from deterministic (mirrors roles/planner): `agenty/slicer.py` = symbol table, within-file reference closure, elide renderer, linter, `enforce_slices` (all pure, LLM-free); `agenty/slicepass.py` = Stage-1 LLM symbol selection + `slice_task` orchestration with the pre-registered N-sample/median-freeze protocol. `bundle.py` renders a slice when `FileRef.symbols` is non-empty; `symbols=[]` stays byte-identical to M1. Closure is **pure-AST, no type inference, no Jedi** — unresolvable references degrade to signature-visible by design; do not "fix" this into a resolver.

**Risk note (build order rationale):** Stage 2 closure is the only component whose bugs are silent — a missed edge ships a parsing, lint-passing slice that's semantically missing context. Tasks 1–2 front-load its adversarial cases before anything else exists.

**Tech Stack:** Python 3.12 stdlib `ast`, pydantic v2, pytest (`-m 'not live'` default), existing `agenty.llmcall.parse_structured`.

---

## File map

| file | responsibility |
|---|---|
| Create `agenty/slicer.py` | deterministic core: `symbol_table`, `within_file_refs`, `closure`, `render_slice`, `lint_slice`, `enforce_slices`, constants |
| Create `agenty/slicepass.py` | Stage-1 LLM pass (schema + prompt), `slice_task` sampling/median-freeze orchestration, `slicer_log.json` |
| Modify `agenty/bundle.py:52-55` | render slice when `ref.symbols` non-empty |
| Modify `agenty/experiment.py:27,107` | arm `P2` → `tree_p2.json`, armname `SLICED` |
| Create `tests/test_slicer.py` | closure adversarial cases, renderer, linter, enforcement triggers |
| Create `tests/test_slicepass.py` | orchestration with injected fake LLM; blindness |
| Modify `tests/test_bundle.py` | slice-render path + byte-identical invariant |
| Modify `tests/test_experiment.py` | P2 arm mapping |

Symbol naming scheme used everywhere: top-level function `"func"`, class `"Cls"`, method `"Cls.method"`. Selecting `"Cls"` keeps all its methods. Class *structure* (header, class-level assigns, docstring) is always present regardless — only function/method bodies are ever elided.

---

### Task 1: symbol table + within-file reference graph

**Files:**
- Create: `agenty/slicer.py`
- Create: `tests/test_slicer.py`

- [ ] **Step 1: Write the failing tests**

```python
"""Slicer deterministic-core tests.

Closure completeness is UNFALSIFIABLE from inside a slice (the linter proves
well-formedness + presence of what closure selected, never that closure selected
enough). These tests are therefore the only completeness check that exists —
adversarial cases first, calibrated to the known silent-failure shapes.
"""
import ast
import pytest

from agenty.slicer import symbol_table, within_file_refs

SRC = '''\
import os
from x import y

LIMIT = 10

def helper_a(v):
    return helper_b(v) + LIMIT

def helper_b(v):
    return v * 2

class Svc:
    tag = "svc"

    def top(self):
        return self.mid()

    def mid(self):
        def inner():
            return unrelated_c()
        return inner()

def unrelated_c():
    return [helper_b(i) for i in range(3)]
'''


def test_symbol_table_enumerates_functions_classes_methods_with_spans():
    tab = symbol_table(SRC)
    names = set(tab)
    assert {"helper_a", "helper_b", "Svc", "Svc.top", "Svc.mid", "unrelated_c"} <= names
    assert tab["helper_a"].lineno <= tab["helper_a"].end_lineno
    # module-level assigns are NOT symbols (always kept whole)
    assert "LIMIT" not in names


def test_refs_direct_call_and_module_constant():
    refs = within_file_refs(SRC)
    assert "helper_b" in refs["helper_a"]


def test_refs_self_method_resolves_to_qualified_sibling():
    refs = within_file_refs(SRC)
    assert "Svc.mid" in refs["Svc.top"]


def test_refs_found_inside_nested_function_and_comprehension():
    # classic closure bug: walker that only reads the top-level body misses
    # references one scope down
    refs = within_file_refs(SRC)
    assert "unrelated_c" in refs["Svc.mid"]        # inside nested def inner()
    assert "helper_b" in refs["unrelated_c"]       # inside a comprehension
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tests/test_slicer.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'agenty.slicer'`

- [ ] **Step 3: Implement `symbol_table` + `within_file_refs`**

```python
"""M2 slicer — deterministic core (spec: docs/superpowers/specs/
2026-07-02-m2-symbol-slicing-design.md).

Everything here is pure stdlib-ast + text splicing. NO type inference, NO Jedi:
references the AST can't resolve (getattr, dict dispatch, string names) degrade to
signature-visible under the elide rendering — that degradation is a design decision,
not a gap to fix with a resolver that's right 90% of the time and silently wrong 10%.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field

SLICE_MIN_FILE_TOKENS = 1500   # spec trigger 1 — guess, validate at M2
SLICE_KEEP_FRACTION = 0.7      # spec trigger 2 — guess, validate at M2
_TOKENS_PER_CHAR = 0.25        # same estimate the planner uses

# EXACT markers planner.py generates for D1 usage-context files — code constants,
# never prose. Matching prose ("usage context" as free text) both false-positives
# on LLM-written reasons (the frozen engel_security tree has seven reasons
# containing 'usage') and false-misses on rephrasings. A test pins these against
# planner source.
D1_MARKERS = ("(D1 widen)", "(D1 cross-context)")

ELIDE_MARK = "...  # [body elided — code exists and runs]"
SLICE_HEADER = (
    "# [SLICED FILE — unselected function bodies are elided to `...`. Elided code\n"
    "#  EXISTS AND RUNS. If an elided body seems load-bearing for your task, say so\n"
    "#  rather than assume its contents.]\n"
)

_FUNC = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass
class Symbol:
    qualname: str            # "func" | "Cls" | "Cls.method"
    node: ast.AST
    lineno: int
    end_lineno: int


def symbol_table(src: str) -> dict[str, Symbol]:
    """Top-level functions, classes, and class methods. Deeper nesting is not a
    symbol (nested defs travel with their enclosing body). Module-level assigns are
    not symbols: they are always kept whole."""
    tree = ast.parse(src)
    tab: dict[str, Symbol] = {}
    for n in tree.body:
        if isinstance(n, _FUNC):
            tab[n.name] = Symbol(n.name, n, n.lineno, n.end_lineno)
        elif isinstance(n, ast.ClassDef):
            tab[n.name] = Symbol(n.name, n, n.lineno, n.end_lineno)
            for m in n.body:
                if isinstance(m, _FUNC):
                    q = f"{n.name}.{m.name}"
                    tab[q] = Symbol(q, m, m.lineno, m.end_lineno)
    return tab


def _names_in(node: ast.AST) -> tuple[set[str], set[str]]:
    """(bare names, self-attribute names) referenced anywhere under node —
    ast.walk covers nested functions, lambdas, and comprehensions by construction."""
    names: set[str] = set()
    self_attrs: set[str] = set()
    for n in ast.walk(node):
        if isinstance(n, ast.Name):
            names.add(n.id)
        elif isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) \
                and n.value.id == "self":
            self_attrs.add(n.attr)
    return names, self_attrs


def within_file_refs(src: str) -> dict[str, set[str]]:
    """symbol qualname -> sibling qualnames its subtree references. Includes
    decorator names (a guard living in a decorator body is exactly the security
    evidence class slicing must not hide) and, under the pseudo-symbol
    '<module-assigns>', names referenced by module-level assignments
    (HANDLER = _validate indirection). Best-effort by design; misses degrade to
    signature-visible in the render, never to absence."""
    tree = ast.parse(src)
    tab = symbol_table(src)
    top = {q for q in tab if "." not in q}
    refs: dict[str, set[str]] = {q: set() for q in tab}
    refs["<module-assigns>"] = set()

    for q, sym in tab.items():
        node = sym.node
        if isinstance(node, ast.ClassDef):
            continue  # class refs live in its methods
        names, self_attrs = _names_in(node)
        for dec in node.decorator_list:
            d, _ = _names_in(dec)
            names |= d
        out = {n for n in names if n in top and n != q}
        if "." in q:  # method: self.attr -> sibling method of the same class
            cls = q.split(".")[0]
            out |= {f"{cls}.{a}" for a in self_attrs if f"{cls}.{a}" in tab}
        refs[q] = out

    for n in tree.body:
        if isinstance(n, (ast.Assign, ast.AnnAssign)):
            names, _ = _names_in(n)
            refs["<module-assigns>"] |= {x for x in names if x in top}
    return refs
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tests/test_slicer.py -v`
Expected: 4 PASS

- [ ] **Step 5: Commit**

```bash
git add agenty/slicer.py tests/test_slicer.py
git commit -m "feat(m2): slicer symbol table + within-file reference graph"
```

---

### Task 2: dependency closure — adversarial cases

**Files:**
- Modify: `agenty/slicer.py`
- Modify: `tests/test_slicer.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_slicer.py`:

```python
from agenty.slicer import closure

CHAIN_SRC = '''\
def gate(f):
    def wrap(*a):
        if not check():
            raise PermissionError
        return f(*a)
    return wrap

def check():
    return probe()

def probe():
    return True

HANDLER = _validate

def _validate(x):
    return sanitize(x)

def sanitize(x):
    return x.strip()

@gate
def handler(x):
    return HANDLER(x)

class Svc:
    def top(self):
        return self.mid()
    def mid(self):
        return self.deep()
    def deep(self):
        return leaf()

def leaf():
    return 1

def dyn(x):
    fn = getattr(__import__("m"), "impl_" + x)   # unresolvable by design
    return fn(x)

def impl_a(x):
    return x
'''


def test_closure_transitive_self_method_chain_depth_3():
    # A calls B calls C via self; selecting A must pull B AND C — a depth-1
    # graph is the classic silent closure bug
    keep = closure({"Svc.top"}, CHAIN_SRC)
    assert {"Svc.top", "Svc.mid", "Svc.deep", "leaf"} <= keep


def test_closure_pulls_decorator_definition_and_its_transitive_guards():
    # the guard lives in the decorator body (and two hops down); eliding it would
    # hide exactly the security-evidence class M2 must not hide
    keep = closure({"handler"}, CHAIN_SRC)
    assert {"gate", "check", "probe"} <= keep


def test_closure_module_constant_indirection_pulls_target():
    # handler calls HANDLER; HANDLER = _validate is a module assign (always kept);
    # the assign's reference pulls _validate's BODY, transitively sanitize too
    keep = closure({"handler"}, CHAIN_SRC)
    assert {"_validate", "sanitize"} <= keep


def test_dynamic_dispatch_degrades_to_signature_visible_NOT_resolved():
    # DESIGNED DEGRADATION — do not "fix" into a resolver. getattr/string dispatch
    # is out of scope for pure-AST closure; impl_a must NOT be pulled by closure.
    # Task 3 asserts the other half: its signature stays visible in the render.
    keep = closure({"dyn"}, CHAIN_SRC)
    assert "impl_a" not in keep


def test_closure_selecting_class_keeps_all_its_methods():
    keep = closure({"Svc"}, CHAIN_SRC)
    assert {"Svc.top", "Svc.mid", "Svc.deep"} <= keep
```

- [ ] **Step 2: Run to verify failure**

Run: `python3 -m pytest tests/test_slicer.py -v -k closure or dynamic`
Expected: FAIL — `ImportError: cannot import name 'closure'`

- [ ] **Step 3: Implement `closure`**

Append to `agenty/slicer.py`:

```python
def closure(selected: set[str], src: str) -> set[str]:
    """Transitive within-file dependency closure over the reference graph.
    Module-level assigns are an implicit root: they are always rendered whole, so
    symbols they reference (HANDLER = _validate) are load-bearing and join the
    closure. Selecting a class selects all its methods. A registry dict that maps
    to every handler will balloon the closure — the SLICE_KEEP_FRACTION trigger
    then falls back to whole-file, which is the fail-safe direction."""
    refs = within_file_refs(src)
    tab = symbol_table(src)
    work = set(selected) | {"<module-assigns>"}
    for q in list(work):
        if q in tab and isinstance(tab[q].node, ast.ClassDef):
            work |= {m for m in tab if m.startswith(q + ".")}
    seen: set[str] = set()
    while work:
        q = work.pop()
        if q in seen:
            continue
        seen.add(q)
        for r in refs.get(q, set()):
            if r not in seen:
                work.add(r)
                if r in tab and isinstance(tab[r].node, ast.ClassDef):
                    work |= {m for m in tab if m.startswith(r + ".")}
        if "." in q:  # keeping a method keeps its class structurally
            seen.add(q.split(".")[0])
    seen.discard("<module-assigns>")
    return {q for q in seen if q in tab}
```

- [ ] **Step 4: Run full slicer tests**

Run: `python3 -m pytest tests/test_slicer.py -v`
Expected: 9 PASS

- [ ] **Step 5: Commit**

```bash
git add agenty/slicer.py tests/test_slicer.py
git commit -m "feat(m2): transitive closure — self-chains, decorator defs, assign indirection; dynamic dispatch degrades by design"
```

---

### Task 3: elide-bodies renderer

**Files:**
- Modify: `agenty/slicer.py`
- Modify: `tests/test_slicer.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_slicer.py`:

```python
from agenty.slicer import render_slice, ELIDE_MARK, SLICE_HEADER

RENDER_SRC = '''\
"""Module doc."""
import os

# Auth disabled — kept on disk (comment-borne evidence, must survive)
API_MODE = "dev"

@app.get("/keep")
def kept(x):
    # inline comment inside kept body must survive verbatim
    return x + 1

def elided(y):
    """Docstring stays."""
    secret = y * 2
    return secret

class C:
    attr = 1
    def m_kept(self):
        return 1
    def m_elided(self):
        return 2
'''


def test_render_parses_and_elides_only_unselected_bodies():
    out = render_slice(RENDER_SRC, {"kept", "C.m_kept"})
    ast.parse(out)                                   # linter precondition
    assert "return x + 1" in out                     # kept body verbatim
    assert "# inline comment inside kept body" in out
    assert "secret = y * 2" not in out               # elided body gone
    assert ELIDE_MARK in out
    assert "def m_kept" in out and "return 1" in out
    assert "return 2" not in out


def test_render_keeps_signatures_decorators_docstrings_module_level():
    out = render_slice(RENDER_SRC, {"kept"})
    assert 'def elided(y):' in out                   # signature visible
    assert '"""Docstring stays."""' in out
    assert '@app.get("/keep")' in out                # decorator verbatim
    assert "# Auth disabled — kept on disk" in out   # module-level comment
    assert 'API_MODE = "dev"' in out
    assert "class C:" in out and "attr = 1" in out


def test_render_header_note_present_and_file_still_parses():
    out = render_slice(RENDER_SRC, {"kept"})
    assert out.startswith(SLICE_HEADER)
    ast.parse(out)


def test_render_dynamic_dispatch_target_signature_visible():
    # second half of the designed degradation from Task 2: closure didn't pull
    # impl_a, but the render still SHOWS it exists (signature, not hole)
    out = render_slice(CHAIN_SRC, closure({"dyn"}, CHAIN_SRC))
    assert "def impl_a(x):" in out
    assert ELIDE_MARK in out


def test_render_docstring_only_body_left_intact():
    src = 'def d():\n    """only doc."""\n'
    out = render_slice(src, set())
    ast.parse(out)
    assert '"""only doc."""' in out
```

- [ ] **Step 2: Run to verify failure**

Run: `python3 -m pytest tests/test_slicer.py -k render -v`
Expected: FAIL — `ImportError: cannot import name 'render_slice'`

- [ ] **Step 3: Implement `render_slice`**

Append to `agenty/slicer.py`:

```python
def _body_span(node) -> tuple[int, int, int] | None:
    """(first_line, last_line, col) of the elidable body statements — everything
    after a leading docstring. None when there is nothing to elide."""
    body = node.body
    i = 0
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
            and isinstance(body[0].value.value, str):
        i = 1
    if i >= len(body):
        return None
    return body[i].lineno, body[-1].end_lineno, body[i].col_offset


def render_slice(src: str, keep: set[str]) -> str:
    """Whole file, unselected function/method bodies elided by TEXT SPLICING over
    AST line ranges — never ast.unparse (unparse drops comments; comment-borne
    evidence like 'Auth disabled — kept on disk' is the class M2 cannot lose).
    Kept code is verbatim source. Always prepends SLICE_HEADER."""
    tab = symbol_table(src)
    spans: list[tuple[int, int, int]] = []
    for q, sym in tab.items():
        if q in keep or isinstance(sym.node, ast.ClassDef):
            continue  # classes elide via their methods, never as a block
        if "." in q and q.split(".")[0] in keep:
            continue  # whole class selected
        span = _body_span(sym.node)
        if span:
            spans.append(span)

    lines = src.splitlines(keepends=True)
    out: list[str] = []
    skip_until = 0
    span_by_start = {s[0]: s for s in sorted(spans)}
    for ln, text in enumerate(lines, start=1):
        if ln < skip_until:
            continue
        if ln in span_by_start:
            start, end, col = span_by_start[ln]
            out.append(" " * col + ELIDE_MARK + "\n")
            skip_until = end + 1
            continue
        out.append(text)
    return SLICE_HEADER + "".join(out)
```

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest tests/test_slicer.py -v`
Expected: 14 PASS

- [ ] **Step 5: Commit**

```bash
git add agenty/slicer.py tests/test_slicer.py
git commit -m "feat(m2): elide-bodies renderer — text splicing, comments preserved, header note"
```

---

### Task 4: slice linter

**Files:**
- Modify: `agenty/slicer.py`
- Modify: `tests/test_slicer.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_slicer.py`:

```python
from agenty.slicer import lint_slice


def test_lint_passes_a_good_render():
    keep = {"kept", "C.m_kept"}
    out = render_slice(RENDER_SRC, keep)
    assert lint_slice(RENDER_SRC, out, keep) == []


def test_lint_catches_unparseable_and_missing_kept_body_and_lost_imports():
    keep = {"kept"}
    good = render_slice(RENDER_SRC, keep)
    assert lint_slice(RENDER_SRC, "def broken(:", keep) != []
    assert lint_slice(RENDER_SRC, good.replace("return x + 1", ""), keep) != []
    assert lint_slice(RENDER_SRC, good.replace("import os\n", ""), keep) != []
```

- [ ] **Step 2: Run to verify failure**

Run: `python3 -m pytest tests/test_slicer.py -k lint -v`
Expected: FAIL — ImportError

- [ ] **Step 3: Implement `lint_slice`**

Append to `agenty/slicer.py`:

```python
def lint_slice(src: str, rendered: str, keep: set[str]) -> list[str]:
    """Structural well-formedness check. THE GUARANTEE, PRECISELY: this proves the
    slice parses and contains what closure selected (kept bodies verbatim,
    imports/module-level intact). It does NOT and CANNOT prove closure selected
    everything it should have — completeness is unfalsifiable from inside the
    slice. The hard floor under that fuzzy part is the elide form itself plus the
    D1/edit-target whole-file exemptions. Do not tighten this linter expecting it
    to catch incomplete closure; it can't."""
    errors: list[str] = []
    try:
        ast.parse(rendered)
    except SyntaxError as e:
        return [f"parse: {e}"]

    tab = symbol_table(src)
    for q in keep:
        sym = tab.get(q)
        if sym is None or isinstance(sym.node, ast.ClassDef):
            continue
        seg = ast.get_source_segment(src, sym.node)
        if seg and seg not in rendered:
            errors.append(f"kept-body-missing: {q}")

    src_tree, out_tree = ast.parse(src), ast.parse(rendered)

    def _counts(t):
        imps = sum(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(t))
        top_assigns = sum(isinstance(n, (ast.Assign, ast.AnnAssign)) for n in t.body)
        return imps, top_assigns

    si, sa = _counts(src_tree)
    ri, ra = _counts(out_tree)
    if ri < si:
        errors.append(f"imports-lost: {si - ri}")
    if ra < sa:
        errors.append(f"module-assigns-lost: {sa - ra}")
    return errors
```

Note: `ri < si` not `!=` — imports inside elided bodies may legitimately vanish; module-level ones are outside any body span so splicing can only lose them by bug. Same for assigns.

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest tests/test_slicer.py -v`
Expected: 16 PASS

- [ ] **Step 5: Commit**

```bash
git add agenty/slicer.py tests/test_slicer.py
git commit -m "feat(m2): slice linter with precisely-stated guarantee (well-formedness, not closure completeness)"
```

---

### Task 5: `enforce_slices` — triggers + logging

**Files:**
- Modify: `agenty/slicer.py`
- Modify: `tests/test_slicer.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_slicer.py`:

```python
import json
from agenty.slicer import enforce_slices, SLICE_MIN_FILE_TOKENS


def _mk_repo(tmp_path):
    (tmp_path / "big.py").write_text(RENDER_SRC + ("\n# pad" * 2000))   # > floor
    (tmp_path / "small.py").write_text("X = 1\n")                        # < floor
    (tmp_path / "chain.py").write_text(CHAIN_SRC + ("\n# pad" * 2000))
    return tmp_path


def _tree(reason_big="analysis surface", task_type="security"):
    return {
        "goal": "g",
        "subgoals": [
            {"id": "n1", "description": "d", "depends_on": [], "agent_type": "sonnet",
             "code_context": [
                 {"path": "big.py", "symbols": [], "reason": reason_big},
                 {"path": "small.py", "symbols": [], "reason": "tiny"}],
             "constraints": []},
            {"id": "sink", "description": "merge", "depends_on": ["n1"],
             "agent_type": "sonnet", "code_context": [], "constraints": []},
        ],
        "edges": [{"from_id": "n1", "to_id": "sink", "select": ["findings"]}],
    }


def _choices(big_syms=("kept",), mode="slice", edit_target=False):
    return {"n1": [
        {"path": "big.py", "mode": mode, "symbols": list(big_syms),
         "edit_target": edit_target, "reason": "r"},
        {"path": "small.py", "mode": "slice", "symbols": ["anything"],
         "edit_target": False, "reason": "r"},
    ]}


def test_enforce_slices_happy_path_fills_symbols_and_logs_kept_tokens(tmp_path):
    repo = _mk_repo(tmp_path)
    tree2, log = enforce_slices(_tree(), _choices(), repo, task_type="security")
    n1 = tree2["subgoals"][0]
    big = next(f for f in n1["code_context"] if f["path"] == "big.py")
    assert "kept" in big["symbols"]                  # selected ∪ closure, final
    assert big["reason"] == "analysis surface"       # reason (liveness carrier) untouched
    sliced = [e for e in log if e["action"] == "slice"]
    assert sliced and {"kept_tokens", "whole_tokens"} <= set(sliced[0])


def test_trigger1_size_floor_forces_whole(tmp_path):
    repo = _mk_repo(tmp_path)
    tree2, log = enforce_slices(_tree(), _choices(), repo, task_type="security")
    small = next(f for f in tree2["subgoals"][0]["code_context"]
                 if f["path"] == "small.py")
    assert small["symbols"] == []                    # whole
    assert any(e["action"] == "whole" and e["trigger"] == "size-floor"
               and e["file"] == "small.py" for e in log)


def test_trigger3_empty_or_whole_mode_forces_whole(tmp_path):
    repo = _mk_repo(tmp_path)
    _, log = enforce_slices(_tree(), _choices(big_syms=()), repo, "security")
    assert any(e["trigger"] == "empty-selection" for e in log)


def test_trigger4_refactor_edit_target_forces_whole(tmp_path):
    repo = _mk_repo(tmp_path)
    _, log = enforce_slices(_tree(task_type="refactor"),
                            _choices(edit_target=True), repo, task_type="refactor")
    assert any(e["trigger"] == "refactor-edit-target" for e in log)
    # NOT triggered on non-refactor tasks
    _, log2 = enforce_slices(_tree(), _choices(edit_target=True), repo, "security")
    assert not any(e.get("trigger") == "refactor-edit-target" for e in log2)


def test_trigger5_matches_exact_d1_markers_only(tmp_path):
    repo = _mk_repo(tmp_path)
    for marker_reason in ("usage context of x.py (D1 widen)",
                          "usage context (D1 cross-context)"):
        _, log = enforce_slices(_tree(reason_big=marker_reason), _choices(),
                                repo, "security")
        assert any(e["trigger"] == "d1-usage-context" for e in log), marker_reason


def test_trigger5_no_false_positive_on_usage_prose(tmp_path):
    # real phrasing from the frozen engel_security tree — LLM prose containing
    # 'usage' must NOT force whole-file (a prose match silently kills the slice)
    repo = _mk_repo(tmp_path)
    tree = _tree(reason_big="shows credential usage and request construction")
    _, log = enforce_slices(tree, _choices(), repo, "security")
    assert not any(e.get("trigger") == "d1-usage-context" for e in log)
    assert any(e["action"] == "slice" for e in log)


def test_trigger5_markers_match_what_planner_actually_generates():
    # pins the cross-module coupling: if planner.py ever rephrases its generated
    # D1 reasons, this fails at build time instead of silently reopening the
    # engel_security false-alarm mechanism at grading time. The markers are
    # code-generated constants (planner.py d1-widen / d1-cross-context branches),
    # not prose — that's what makes exact matching sound.
    import inspect
    from agenty import planner as planner_mod
    from agenty.slicer import D1_MARKERS
    src = inspect.getsource(planner_mod)
    for m in D1_MARKERS:
        assert m in src, f"planner no longer generates marker {m!r}"


def test_xctx_nodes_are_never_sliced(tmp_path):
    repo = _mk_repo(tmp_path)
    tree = _tree()
    tree["subgoals"].insert(1, {
        "id": "xctx_dead", "description": "judge with usage", "depends_on": ["n1"],
        "agent_type": "sonnet",
        "code_context": [{"path": "big.py", "symbols": [],
                          "reason": "definition site"}],
        "constraints": []})
    choices = _choices()
    choices["xctx_dead"] = [{"path": "big.py", "mode": "slice", "symbols": ["kept"],
                             "edit_target": False, "reason": "r"}]
    tree2, log = enforce_slices(tree, choices, repo, "security")
    x = next(s for s in tree2["subgoals"] if s["id"] == "xctx_dead")
    assert x["code_context"][0]["symbols"] == []
    assert any(e["trigger"] == "xctx-node" for e in log)


def test_trigger2_keep_fraction_forces_whole(tmp_path):
    repo = _mk_repo(tmp_path)
    (repo / "big.py").write_text(RENDER_SRC)  # small file, no pad: keep most of it
    tree = _tree()
    # select everything -> kept fraction ~1 -> whole  (rewrite floor low for test)
    import agenty.slicer as S
    old = S.SLICE_MIN_FILE_TOKENS
    S.SLICE_MIN_FILE_TOKENS = 1
    try:
        _, log = enforce_slices(tree, _choices(big_syms=("kept", "elided", "C")),
                                repo, "security")
    finally:
        S.SLICE_MIN_FILE_TOKENS = old
    assert any(e["trigger"] == "keep-fraction" for e in log)


def test_hallucinated_symbols_dropped_then_empty_forces_whole(tmp_path):
    repo = _mk_repo(tmp_path)
    _, log = enforce_slices(_tree(), _choices(big_syms=("no_such_fn",)),
                            repo, "security")
    assert any(e["action"] == "drop-hallucinated-symbol" for e in log)
    assert any(e["trigger"] == "empty-selection" for e in log)


def test_file_set_is_frozen_choices_cannot_add_files(tmp_path):
    repo = _mk_repo(tmp_path)
    ch = _choices()
    ch["n1"].append({"path": "chain.py", "mode": "slice", "symbols": ["gate"],
                     "edit_target": False, "reason": "r"})
    tree2, log = enforce_slices(_tree(), ch, repo, "security")
    paths = {f["path"] for f in tree2["subgoals"][0]["code_context"]}
    assert "chain.py" not in paths                   # frozen M1 file set
    assert any(e["action"] == "drop-file-not-in-tree" for e in log)


def test_missing_choice_defaults_whole(tmp_path):
    repo = _mk_repo(tmp_path)
    tree2, log = enforce_slices(_tree(), {"n1": []}, repo, "security")
    big = next(f for f in tree2["subgoals"][0]["code_context"]
               if f["path"] == "big.py")
    assert big["symbols"] == []
    assert any(e["trigger"] == "no-choice-default-whole" for e in log)
```

- [ ] **Step 2: Run to verify failure**

Run: `python3 -m pytest tests/test_slicer.py -k enforce_slices -v`
Expected: FAIL — ImportError

- [ ] **Step 3: Implement `enforce_slices`**

Append to `agenty/slicer.py`:

```python
import json as _json
from pathlib import Path


def _est_tokens(text: str) -> int:
    return int(len(text) * _TOKENS_PER_CHAR)


def enforce_slices(tree_p: dict, choices: dict[str, list[dict]], repo_root,
                   task_type: str) -> tuple[dict, list[dict]]:
    """Deterministic Stage-2 enforcement (pure; fully testable without an LLM).
    The tree_p FILE SET IS FROZEN — choices can only narrow within it, never add
    or remove files (the confound-isolation invariant). Fallback-to-whole triggers
    fire in spec order; every decision is logged (which trigger, which file, kept
    vs whole tokens) so the pre-run arithmetic appendix is checkable post-run."""
    repo_root = Path(repo_root)
    tree = _json.loads(_json.dumps(tree_p))   # deep copy, never mutate input
    log: list[dict] = []
    by_node = {c_id: {f["path"]: f for f in files} for c_id, files in choices.items()}

    # Token-estimate bias, named: chars×0.25 undercounts real tokens by ~15–20%
    # (spec appendix). The size-floor comparison inherits the bias fail-safe
    # (undercount -> forced whole -> over-inclusion, never a corrupted slice).
    # The keep-fraction is a RATIO of two same-biased estimates, so the bias
    # cancels to first order. Decisions inside the ±20% band around either
    # threshold are flagged threshold_adjacent so a slice/whole flip there reads
    # as estimate-sensitive, not as clean deterministic ground truth.
    _EST_BIAS = 1.2

    for sg in tree["subgoals"]:
        if sg["id"].startswith("xctx_"):
            # D1 cross-context judge nodes hold definition + usage together so
            # liveness can be judged from BOTH; slicing either side guts the
            # node's purpose. Deterministic id prefix from planner.py.
            for ref in sg["code_context"]:
                ref["symbols"] = []
                log.append({"action": "whole", "node": sg["id"],
                            "file": ref["path"], "trigger": "xctx-node"})
            continue

        node_choices = by_node.get(sg["id"], {})
        tree_paths = {f["path"] for f in sg["code_context"]}
        for extra in set(node_choices) - tree_paths:
            log.append({"action": "drop-file-not-in-tree", "node": sg["id"],
                        "file": extra})

        for ref in sg["code_context"]:
            rel = ref["path"]
            whole = dict(action="whole", node=sg["id"], file=rel)

            choice = node_choices.get(rel)
            if choice is None:
                ref["symbols"] = []
                log.append({**whole, "trigger": "no-choice-default-whole"})
                continue
            try:
                # single read: symbol_table, closure, render, lint all operate on
                # THIS text, so a decode replacement can't produce a line-offset
                # mismatch between parse and splice
                src = (repo_root / rel).read_text(errors="replace")
            except OSError:
                ref["symbols"] = []
                log.append({**whole, "trigger": "unreadable"})
                continue
            whole_tok = _est_tokens(src)
            if whole_tok < SLICE_MIN_FILE_TOKENS:
                entry = {**whole, "trigger": "size-floor", "whole_tokens": whole_tok}
                if whole_tok * _EST_BIAS >= SLICE_MIN_FILE_TOKENS:
                    entry["threshold_adjacent"] = True
                ref["symbols"] = []
                log.append(entry)
                continue
            if task_type == "refactor" and choice.get("edit_target"):
                ref["symbols"] = []
                log.append({**whole, "trigger": "refactor-edit-target"})
                continue
            if any(m in ref.get("reason", "") for m in D1_MARKERS):
                ref["symbols"] = []
                log.append({**whole, "trigger": "d1-usage-context"})
                continue
            try:
                tab = symbol_table(src)
            except SyntaxError:
                ref["symbols"] = []
                log.append({**whole, "trigger": "parse-failure"})
                continue
            selected = set(choice.get("symbols", []))
            for s in selected - set(tab):
                log.append({"action": "drop-hallucinated-symbol", "node": sg["id"],
                            "file": rel, "symbol": s})
            selected &= set(tab)
            if choice.get("mode") == "whole" or not selected:
                ref["symbols"] = []
                log.append({**whole, "trigger": "empty-selection"})
                continue
            keep = closure(selected, src)
            rendered = render_slice(src, keep)
            kept_tok = _est_tokens(rendered)
            frac = kept_tok / whole_tok
            adjacent = SLICE_KEEP_FRACTION / _EST_BIAS < frac < SLICE_KEEP_FRACTION * _EST_BIAS
            if frac > SLICE_KEEP_FRACTION:
                entry = {**whole, "trigger": "keep-fraction",
                         "kept_tokens": kept_tok, "whole_tokens": whole_tok,
                         "kept_fraction": round(frac, 3)}
                if adjacent:
                    entry["threshold_adjacent"] = True
                ref["symbols"] = []
                log.append(entry)
                continue
            errs = lint_slice(src, rendered, keep)
            if errs:
                ref["symbols"] = []
                log.append({**whole, "trigger": "lint-failure", "errors": errs})
                continue
            ref["symbols"] = sorted(keep)   # final keep-set: selected ∪ closure
            entry = {"action": "slice", "node": sg["id"], "file": rel,
                     "selected": sorted(selected), "kept": sorted(keep),
                     "kept_tokens": kept_tok, "whole_tokens": whole_tok,
                     "kept_fraction": round(frac, 3)}
            if adjacent:
                entry["threshold_adjacent"] = True
            log.append(entry)
    return tree, log
```

- [ ] **Step 4: Run all slicer tests**

Run: `python3 -m pytest tests/test_slicer.py -v`
Expected: all PASS (Tasks 1–5 tests)

- [ ] **Step 5: Commit**

```bash
git add agenty/slicer.py tests/test_slicer.py
git commit -m "feat(m2): enforce_slices — spec triggers, frozen file set, kept/whole token logging"
```

---

### Task 6: bundle integration + byte-identical invariant

**Files:**
- Modify: `agenty/bundle.py:52-55`
- Modify: `tests/test_bundle.py`

- [ ] **Step 1: Write the failing tests**

Append to `tests/test_bundle.py`:

```python
from agenty.slicer import ELIDE_MARK, SLICE_HEADER

SLICEABLE = (
    "import os\n\ndef keep_me(x):\n    return x + 1\n\n"
    "def drop_me(y):\n    body = y * 2\n    return body\n"
)


def test_symbols_empty_is_byte_identical_to_whole_file(tmp_path):
    # THE confound-isolation invariant: symbols=[] must reproduce the M1 bundle
    # exactly, so any P2-vs-M1 delta is attributable to granularity alone
    (tmp_path / "f.py").write_text(SLICEABLE)
    node = Subgoal(id="n", description="d", depends_on=[], agent_type="sonnet",
                   code_context=[FileRef(path="f.py", reason="r")], constraints=[])
    bundle = assemble_bundle(node, {}, [], repo_root=tmp_path)
    assert bundle.code_context[0].content == SLICEABLE


def test_symbols_nonempty_renders_elided_slice(tmp_path):
    (tmp_path / "f.py").write_text(SLICEABLE)
    node = Subgoal(id="n", description="d", depends_on=[], agent_type="sonnet",
                   code_context=[FileRef(path="f.py", symbols=["keep_me"],
                                         reason="r")],
                   constraints=[])
    bundle = assemble_bundle(node, {}, [], repo_root=tmp_path)
    content = bundle.code_context[0].content
    assert content.startswith(SLICE_HEADER)
    assert "return x + 1" in content
    assert "body = y * 2" not in content
    assert ELIDE_MARK in content
    assert "def drop_me(y):" in content              # signature visible, not a hole
```

- [ ] **Step 2: Run to verify failure**

Run: `python3 -m pytest tests/test_bundle.py -v`
Expected: 2 new FAIL (slice not rendered), old tests PASS

- [ ] **Step 3: Implement in `bundle.py`**

Replace lines 52–55 of `agenty/bundle.py`:

```python
    code: list[CodeFile] = []
    for ref in node.code_context:
        content = (repo_root / ref.path).read_text()
        if ref.symbols:
            # M2: symbols is the FINAL keep-set (selected ∪ closure), computed by
            # enforce_slices; render deterministically from it. Empty = whole file,
            # byte-identical to the M1 path.
            from agenty.slicer import render_slice
            content = render_slice(content, set(ref.symbols))
        code.append(CodeFile(path=ref.path, reason=ref.reason, content=content))
```

- [ ] **Step 4: Run bundle + slicer tests**

Run: `python3 -m pytest tests/test_bundle.py tests/test_slicer.py -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add agenty/bundle.py tests/test_bundle.py
git commit -m "feat(m2): bundle renders slices from FileRef.symbols; symbols=[] byte-identical to M1"
```

---

### Task 7: arm P2

**Files:**
- Modify: `agenty/experiment.py:27,107`
- Modify: `tests/test_experiment.py`

- [ ] **Step 1: Write the failing test**

Append to `tests/test_experiment.py`:

```python
def test_tree_name_mapping():
    from agenty.experiment import _tree_name
    assert _tree_name("A") == "tree.json"
    assert _tree_name("B") == "tree.json"
    assert _tree_name("P") == "tree_p.json"
    assert _tree_name("P2") == "tree_p2.json"
```

- [ ] **Step 2: Run to verify failure**

Run: `python3 -m pytest tests/test_experiment.py -k tree_name -v`
Expected: FAIL — no `_tree_name`

- [ ] **Step 3: Implement**

In `agenty/experiment.py`, replace line 27 and add the helper above `run_cell`:

```python
def _tree_name(arm: str) -> str:
    return {"P": "tree_p.json", "P2": "tree_p2.json"}.get(arm, "tree.json")
```

```python
    # arm P runs the planner tree; P2 the sliced tree — both through B machinery
    tree_name = _tree_name(arm)
```

And line 107's armname map gains `"P2": "SLICED"`.

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest tests/test_experiment.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add agenty/experiment.py tests/test_experiment.py
git commit -m "feat(m2): arm P2 runs tree_p2.json through unchanged machinery"
```

---

### Task 8: Stage-1 LLM pass + `slice_task` sampling orchestration

**Files:**
- Create: `agenty/slicepass.py`
- Create: `tests/test_slicepass.py`

- [ ] **Step 1: Write the failing tests**

```python
"""slice_task orchestration tests — LLM injected as a fake; no network.

Pre-registered protocol under test: N samples, freeze the MEDIAN-total-sliced-tokens
sample, log per-sample per-file kept sets (the named-symbol fragility evidence),
never read keys/grades.
"""
import json
from pathlib import Path

import pytest

from agenty.slicepass import slice_task, SlicePlan, NodeSliceChoices, SliceChoice

BIG = ("import os\n\ndef a(x):\n    return b(x)\n\ndef b(x):\n    return x\n\n"
       "def c(x):\n    return x * 3\n" + "# pad\n" * 3000)


def _task_dir(tmp_path):
    repo = tmp_path / "repo"; repo.mkdir()
    (repo / "big.py").write_text(BIG)
    d = tmp_path / "task"; d.mkdir()
    (d / "meta.json").write_text(json.dumps(
        {"task_type": "security", "repo_root": str(repo)}))
    (d / "tree_p.json").write_text(json.dumps({
        "goal": "g",
        "subgoals": [
            {"id": "n1", "description": "d", "depends_on": [], "agent_type": "sonnet",
             "code_context": [{"path": "big.py", "symbols": [], "reason": "r"}],
             "constraints": []},
            {"id": "sink", "description": "m", "depends_on": ["n1"],
             "agent_type": "sonnet", "code_context": [], "constraints": []}],
        "edges": [{"from_id": "n1", "to_id": "sink", "select": ["findings"]}],
    }))
    return d


def _fake_llm_seq(symbol_lists):
    """Returns a fake llm(prompt) cycling through per-sample symbol choices."""
    it = iter(symbol_lists)

    def fake(prompt: str) -> SlicePlan:
        syms = next(it)
        return SlicePlan(nodes=[NodeSliceChoices(node_id="n1", files=[
            SliceChoice(path="big.py", mode="slice", symbols=syms,
                        edit_target=False, reason="r")])])
    return fake


def test_slice_task_freezes_median_by_ordering_property(tmp_path):
    # assert the ORDERING PROPERTY, not a literal index: the frozen sample's
    # total must be the median of the three totals, whatever closure or a
    # trigger flip did to the absolute numbers (a literal-index assertion would
    # encode assumptions about closure output the test doesn't control)
    d = _task_dir(tmp_path)
    fake = _fake_llm_seq([["a"], ["a", "c"], ["a", "b", "c"]])
    out = slice_task(str(d), samples=3, llm=fake)
    log = json.loads((d / "slicer_log.json").read_text())
    totals = [s["total_sliced_tokens"] for s in log["samples"]]
    assert out["total_sliced_tokens"] == sorted(totals)[1]
    assert log["frozen_sample"] == log["samples"][log["frozen_index"]]["sample"]
    for s in log["samples"]:
        assert "total_sliced_tokens" in s
        assert "kept_by_file" in s          # named-symbol fragility evidence
    tree2 = json.loads((d / "tree_p2.json").read_text())
    assert tree2["subgoals"][0]["code_context"][0]["path"] == "big.py"


def test_slice_task_tie_break_is_lowest_sample_index(tmp_path):
    # identical samples -> identical totals; the tie must resolve to the lowest
    # index deterministically, never to sort-order luck
    d = _task_dir(tmp_path)
    fake = _fake_llm_seq([["a"], ["a"], ["a"]])
    out = slice_task(str(d), samples=3, llm=fake)
    assert out["frozen_index"] == 1   # median position of (total, idx)-sorted
    log = json.loads((d / "slicer_log.json").read_text())
    assert "tie-break" in log["protocol"]


def test_slice_task_rejects_even_sample_counts(tmp_path):
    d = _task_dir(tmp_path)
    with pytest.raises(AssertionError, match="odd"):
        slice_task(str(d), samples=4, llm=_fake_llm_seq([["a"]] * 4))


def test_slice_task_never_reads_keys_or_grades(tmp_path):
    d = _task_dir(tmp_path)
    (d / "ground_truth.json").write_text('{"SPOILER": 1}')
    (d / "checklist.json").write_text('{"SPOILER": 1}')
    seen = []

    def fake(prompt: str) -> SlicePlan:
        seen.append(prompt)
        return SlicePlan(nodes=[])
    slice_task(str(d), samples=1, llm=fake)
    assert all("SPOILER" not in p for p in seen)
```

- [ ] **Step 2: Run to verify failure**

Run: `python3 -m pytest tests/test_slicepass.py -v`
Expected: FAIL — ModuleNotFoundError

- [ ] **Step 3: Implement `agenty/slicepass.py`**

```python
"""M2 Stage 1 — LLM symbol selection + the pre-registered slice-freeze protocol.

Sampling protocol (spec, frozen 2026-07-02): run Stage 1 `samples` times (3 per
task, 5 on engel_refactor — the thin-margin task), enforce each, freeze the sample
with the MEDIAN total sliced tokens; the others exist only to measure spread. The
choice rule is pre-registered so it can't cherry-pick after seeing costs. Per-sample
per-file kept sets are logged — for engel_refactor that log answers the named
question: was build_weekly_insight elided in k/5 samples?

Blindness: reads ONLY meta.json and tree_p.json. Never ground truth, checklists,
grades. LLM token cost accumulates into planner-overhead usage, reported separately
from execution cost (with a running cumulative tally — the product number nets it).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from agenty.slicer import enforce_slices, render_slice, _est_tokens
from agenty.staticgraph import file_skeleton


class SliceChoice(BaseModel):
    path: str
    mode: Literal["whole", "slice"]
    symbols: list[str]
    edit_target: bool
    reason: str


class NodeSliceChoices(BaseModel):
    node_id: str
    files: list[SliceChoice]


class SlicePlan(BaseModel):
    nodes: list[NodeSliceChoices]


_INSTRUCTIONS = """\
You are narrowing per-node file context for a team of analysis agents. The FILES per
node are already chosen and FIXED — you only decide, per file, whether the node needs
the WHOLE file or only specific top-level symbols (functions, classes, or
Class.method) from it. Rules:
- Name symbols exactly as they appear in the skeleton.
- mode="slice" with the minimal symbol set the node's sub-task needs; dependencies
  are closed automatically — do not pad.
- Files whose reason is an existence/scope-boundary check usually need very few
  symbols.
- mode="whole" when the node genuinely needs most of the file.
- edit_target=true iff the node proposes changes IN that file. When unsure, true.
"""


_SKELETON_CAP = 2000


def _render_prompt(tree: dict, task_type: str,
                   repo_root: Path) -> tuple[str, list[dict]]:
    """Returns (prompt, truncations). A truncated skeleton means the LLM never
    saw later symbols and can't select them — over-inclusion or a bad slice on
    that file is then explainable from the log instead of mysterious."""
    parts = [_INSTRUCTIONS, f"## TASK GOAL\n{tree['goal']}",
             f"task_type: {task_type}", "## NODES AND THEIR FIXED FILES"]
    seen: set[str] = set()
    for sg in tree["subgoals"]:
        parts.append(f"### node {sg['id']}: {sg['description']}")
        for ref in sg["code_context"]:
            parts.append(f"- {ref['path']} (reason: {ref['reason']})")
            seen.add(ref["path"])
    parts.append("## FILE SKELETONS")
    truncations: list[dict] = []
    for rel in sorted(seen):
        sk = file_skeleton(repo_root / rel)
        if len(sk) > _SKELETON_CAP:
            truncations.append({"file": rel, "skeleton_chars": len(sk),
                                "cap": _SKELETON_CAP})
        parts.append(f"### {rel}\n{sk[:_SKELETON_CAP]}")
    return "\n".join(parts), truncations


def _sample_total(tree2: dict, repo_root: Path) -> int:
    """Total post-enforcement file tokens across all nodes (the quantity the cost
    bar moves on)."""
    total = 0
    for sg in tree2["subgoals"]:
        for ref in sg["code_context"]:
            src = (repo_root / ref["path"]).read_text(errors="replace")
            text = render_slice(src, set(ref["symbols"])) if ref["symbols"] else src
            total += _est_tokens(text)
    return total


def slice_task(task_folder: str, samples: int = 3,
               model: str = "claude-haiku-4-5", llm=None) -> dict:
    """Run Stage 1 `samples` times, enforce each, freeze the median-total sample.
    Writes tree_p2.json + slicer_log.json. `llm` is injectable for tests:
    callable(prompt) -> SlicePlan; production default uses llmcall."""
    assert samples % 2 == 1, \
        "samples must be odd — the median-freeze protocol is defined on odd counts"
    d = Path(task_folder)
    meta = json.loads((d / "meta.json").read_text())
    tree_p = json.loads((d / "tree_p.json").read_text())
    repo_root = Path(meta["repo_root"])
    task_type = meta["task_type"]
    usage: dict = {}

    if llm is None:
        from agenty.llmcall import get_client, parse_structured
        client = get_client()

        def llm(prompt: str) -> SlicePlan:
            return parse_structured(client, prompt, SlicePlan, model, usage=usage)

    prompt, truncations = _render_prompt(tree_p, task_type, repo_root)
    results = []
    for i in range(samples):
        plan = llm(prompt)
        choices = {n.node_id: [f.model_dump() for f in n.files] for n in plan.nodes}
        tree2, log = enforce_slices(tree_p, choices, repo_root, task_type)
        kept_by_file = {
            f"{sg['id']}:{ref['path']}": ref["symbols"]
            for sg in tree2["subgoals"] for ref in sg["code_context"]
        }
        results.append({"sample": i, "total_sliced_tokens": _sample_total(tree2, repo_root),
                        "kept_by_file": kept_by_file, "tree": tree2, "log": log})

    # deterministic tie-break: equal totals resolve by lowest sample index —
    # likely in practice (stable pass + size-floor fallbacks give identical
    # totals), and the frozen choice must never look like sort-order luck
    order = sorted(range(samples),
                   key=lambda i: (results[i]["total_sliced_tokens"], i))
    frozen_index = order[samples // 2]     # median position; samples asserted odd
    frozen = results[frozen_index]

    (d / "tree_p2.json").write_text(json.dumps(frozen["tree"], indent=2))
    (d / "slicer_log.json").write_text(json.dumps({
        "task": d.name,
        "protocol": ("median-of-odd-samples by (total_sliced_tokens, sample_index); "
                     "tie-break = lowest index (pre-registered)"),
        "skeleton_truncations": truncations,
        "samples": [{k: s[k] for k in ("sample", "total_sliced_tokens", "kept_by_file")}
                    for s in results],
        "frozen_index": frozen_index,
        "frozen_sample": frozen["sample"],
        "spread_tokens": results[order[-1]]["total_sliced_tokens"]
                         - results[order[0]]["total_sliced_tokens"],
        "decisions": frozen["log"],
        "planner_usage": usage,
    }, indent=2))
    return {"task": d.name, "frozen_index": frozen_index,
            "total_sliced_tokens": frozen["total_sliced_tokens"],
            "spread_tokens": results[order[-1]]["total_sliced_tokens"]
                             - results[order[0]]["total_sliced_tokens"],
            "planner_usage": usage}
```

- [ ] **Step 4: Run tests**

Run: `python3 -m pytest tests/test_slicepass.py -v`
Expected: 5 PASS

- [ ] **Step 5: Commit**

```bash
git add agenty/slicepass.py tests/test_slicepass.py
git commit -m "feat(m2): Stage-1 slice pass + pre-registered median-sample freeze protocol"
```

---

### Task 9: full verification + real-artifact smoke check

**Files:** none created; verification only.

- [ ] **Step 1: Full suite**

Run: `python3 -m pytest tests/ -q`
Expected: all pass (105 pre-existing + ~30 new), 1 deselected (live)

- [ ] **Step 2: Deterministic smoke on the real frozen artifact (no LLM, no spend)**

Run:
```bash
python3 - <<'EOF'
import json
from pathlib import Path
from agenty.slicer import enforce_slices, render_slice, symbol_table, closure

d = Path("tasks/engel_refactor")
meta = json.loads((d / "meta.json").read_text())
tree_p = json.loads((d / "tree_p.json").read_text())
root = Path(meta["repo_root"])

# hand-written plausible choice for the appendix's load-bearing file
choices = {"recon": [
    {"path": "app/services/insight_engine.py", "mode": "slice",
     "symbols": ["_build_chains"], "edit_target": False, "reason": "scope check"},
]}
tree2, log = enforce_slices(tree_p, choices, root, meta["task_type"])
for e in log:
    print(e)
src = (root / "app/services/insight_engine.py").read_text()
keep = closure({"_build_chains"}, src)
r = render_slice(src, keep)
print("kept:", sorted(keep), "chars:", len(r), "/", len(src))
assert "def build_weekly_insight" in r   # signature visible even when elided
EOF
```
Expected: log shows `slice` action for insight_engine with kept/whole tokens; `build_weekly_insight` signature present; kept fraction well under 0.7. **This validates the appendix arithmetic's good case against the real file before any spend.** If keep-fraction unexpectedly trips whole here, stop and revisit the appendix before running the milestone — that's fragile-case (b) firing at build time, which is exactly when we want to see it.

- [ ] **Step 3: D1 marker audit over the six frozen trees**

Run:
```bash
python3 - <<'EOF'
import json, glob
from agenty.slicer import D1_MARKERS

partial = []
for t in sorted(glob.glob("tasks/*/tree_p.json")):
    for sg in json.load(open(t))["subgoals"]:
        for f in sg["code_context"]:
            r = f["reason"]
            exact = any(m in r for m in D1_MARKERS)
            fuzzy = "D1" in r or "usage context" in r or "usage-context" in r
            if fuzzy and not exact:
                partial.append((t, sg["id"], f["path"], r[:90]))
            if exact:
                print("D1 file:", t, sg["id"], f["path"])
assert not partial, f"phrasing mismatch — trigger 5 would miss: {partial}"
print("audit clean (known state 2026-07-02: zero D1 files in the frozen trees; "
      "seven 'usage' prose reasons correctly ignored)")
EOF
```
Expected: `audit clean`. This catches a marker/phrasing mismatch at build time
instead of at grading time — the failure direction is the engel_security
false-alarm reopening, the one thing trigger 5 exists to prevent.

- [ ] **Step 4: Confirm zero M1 behavioral change**

Run: `python3 -m pytest tests/test_bundle.py tests/test_planner.py tests/test_experiment.py tests/test_behavior_gate.py -q`
Expected: all pass — M1 paths untouched (`symbols=[]` byte-identical test is the pin).

- [ ] **Step 5: Commit any stragglers + report**

```bash
git status --short   # should be clean of source changes
```
Report: suite counts, smoke-check kept fraction for insight_engine, and confirmation the behavior_gate tests are green. Do NOT run the milestone (slice_task with real LLM / run_matrix P2) — that starts the measured experiment and is a separate, human-authorized step per the spec's freeze discipline.

---

## Self-review notes

- Spec coverage: Stage 1 → Task 8; Stage 2 closure/triggers/logging → Tasks 2, 5; Stage 3 render+linter → Tasks 3, 4; bundle hook + byte-identical invariant → Task 6; arm P2 → Task 7; slice-freeze protocol + named-symbol logging + blindness → Task 8; removal-blindness structural test → Tasks 2/3 (`dynamic_dispatch_degrades…`, `signature_visible`); D1 exemption → Task 5; liveness-reason passthrough → implicit (enforce_slices never touches `reason`; the deep-copy test in Task 5 covers structure) — if reviewing, spot-check `reason` fields in Task 5's happy-path test output.
- The measured milestone run (samples on real tasks, P2 cells, grading) is intentionally NOT in this plan — it's experiment execution under the frozen bar, not implementation.
- Constants stay module-level (`SLICE_MIN_FILE_TOKENS`, `SLICE_KEEP_FRACTION`) — named guesses per spec; do not tune during build.
