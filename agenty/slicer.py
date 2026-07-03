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

    # same-file inheritance map, precomputed so the per-symbol loop can resolve
    # self.attr against ancestors. Bare-Name positional bases plus bare-Name
    # keyword values (metaclass=Meta) — attribute bases (module.Cls) stay
    # unresolved by design and degrade to signature-visible.
    bases_by_class: dict[str, set[str]] = {}
    for n in tree.body:
        if isinstance(n, ast.ClassDef):
            b = {x.id for x in n.bases if isinstance(x, ast.Name) and x.id in top}
            b |= {k.value.id for k in n.keywords
                  if isinstance(k.value, ast.Name) and k.value.id in top}
            bases_by_class[n.name] = b

    def _resolve_inherited(cls: str, attr: str) -> set[str]:
        """ALL matches for attr on the same-file ancestor chain (gate-1 re-review:
        a self.inherited() call must pull the base body even without super()).
        Accumulate-all, never first-hit: set-ordered bases made first-hit vary
        with hash randomization, and the wrong diamond pick elides the body the
        MRO actually executes — under-pull, the forbidden direction. Keeping
        every candidate is deterministic and moots MRO precision (out of scope)."""
        hits: set[str] = set()
        work, seen_cls = list(bases_by_class.get(cls, ())), {cls}
        while work:
            anc = work.pop()
            if anc in seen_cls:
                continue
            seen_cls.add(anc)
            if f"{anc}.{attr}" in tab:
                hits.add(f"{anc}.{attr}")
            work.extend(bases_by_class.get(anc, ()))
        return hits

    for q, sym in tab.items():
        node = sym.node
        if isinstance(node, ast.ClassDef):
            continue  # class refs live in its methods
        names, self_attrs = _names_in(node)
        for dec in node.decorator_list:
            d, _ = _names_in(dec)
            names |= d
        out = {n for n in names if n in top and n != q}
        if "." in q:  # method: self.attr -> own class first, then ancestors
            cls = q.split(".")[0]
            for a in self_attrs:
                if f"{cls}.{a}" in tab:
                    out.add(f"{cls}.{a}")
                else:
                    out |= _resolve_inherited(cls, a)
        refs[q] = out

    def _value_names(n: ast.Assign | ast.AnnAssign) -> set[str]:
        """Names on the VALUE side only — targets rebind, they don't use, so
        'config = 5' must not pull a top-level function named config (gate-1)."""
        if n.value is None:
            return set()
        names, _ = _names_in(n.value)
        return names

    for n in tree.body:
        if isinstance(n, (ast.Assign, ast.AnnAssign)):
            refs["<module-assigns>"] |= {x for x in _value_names(n) if x in top}
        elif isinstance(n, ast.ClassDef):
            # gate-1 BLOCKER: same-file base classes are load-bearing for a kept
            # subclass — super().m() guard bodies must not elide away. Only bare
            # Name bases resolve; attribute bases (module.Cls) stay unresolved by
            # design and degrade to signature-visible. MRO precision (which base
            # actually wins) is explicitly out of scope — over-pull accepted.
            bases = bases_by_class[n.name]
            refs[n.name] |= bases
            for m in n.body:
                if isinstance(m, _FUNC):
                    if "super" in _names_in(m)[0]:
                        # selecting ONLY this method must still pull the base:
                        # the structural method->class edge lands in `seen`, not
                        # `work`, so the class's base edge alone never traverses
                        refs[f"{n.name}.{m.name}"] |= bases
                elif isinstance(m, (ast.Assign, ast.AnnAssign)):
                    # class bodies are always rendered whole, so a function ref
                    # bound here (validator = _strict_check) is visible in the
                    # slice — same rationale as module-level assigns (gate-1)
                    refs["<module-assigns>"] |= {x for x in _value_names(m) if x in top}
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
    Kept code is verbatim source. Always prepends SLICE_HEADER. Symbol spans start
    at `def`, so decorator lines sit outside every elide span and survive; a
    shadowed duplicate `def` has no span and stays whole (safe over-inclusion)."""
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
