"""M2 slicer — deterministic core (spec: docs/superpowers/specs/
2026-07-02-m2-symbol-slicing-design.md).

Everything here is pure stdlib-ast + text splicing. NO type inference, NO Jedi:
references the AST can't resolve (getattr, dict dispatch, string names) degrade to
signature-visible under the elide rendering — that degradation is a design decision,
not a gap to fix with a resolver that's right 90% of the time and silently wrong 10%.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass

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
