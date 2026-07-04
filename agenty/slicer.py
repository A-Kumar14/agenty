"""M2 slicer — deterministic core (spec: docs/superpowers/specs/
2026-07-02-m2-symbol-slicing-design.md).

Everything here is pure stdlib-ast + text splicing. NO type inference, NO Jedi:
references the AST can't resolve (getattr, dict dispatch, string names) degrade to
signature-visible under the elide rendering — that degradation is a design decision,
not a gap to fix with a resolver that's right 90% of the time and silently wrong 10%.
"""
from __future__ import annotations

import ast
import json as _json
from dataclasses import dataclass
from pathlib import Path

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
        # MODULE-LEVEL only (t.body, not ast.walk): body-level lazy imports
        # legitimately vanish with elided bodies — counting them force-failed
        # every quarry explore.py slice in round-2 sampling (17-21 lazy imports
        # per file). Module-level nodes sit outside every elide span, so their
        # loss can only be a splicing bug — that's the invariant worth checking.
        imps = sum(isinstance(n, (ast.Import, ast.ImportFrom)) for n in t.body)
        top_assigns = sum(isinstance(n, (ast.Assign, ast.AnnAssign)) for n in t.body)
        return imps, top_assigns

    si, sa = _counts(src_tree)
    ri, ra = _counts(out_tree)
    if ri < si:
        errors.append(f"imports-lost: {si - ri}")
    if ra < sa:
        errors.append(f"module-assigns-lost: {sa - ra}")
    return errors


def _est_tokens(text: str) -> int:
    return int(len(text) * _TOKENS_PER_CHAR)


def enforce_slices(tree_p: dict, choices: dict[str, list[dict]], repo_root,
                   task_type: str) -> tuple[dict, list[dict]]:
    """Deterministic Stage-2 enforcement (pure; fully testable without an LLM).
    The tree_p FILE SET IS FROZEN — choices can only narrow within it, never add
    or remove files (the confound-isolation invariant). Fallback-to-whole triggers
    fire in spec order; every decision is logged (which trigger, which file, kept
    vs whole tokens) so the pre-run arithmetic appendix is checkable post-run.

    Log-audit notes (gate-2): the outcome key is `action` (whole/slice/drop-*),
    present on every entry — `trigger` is None on slice entries, so don't key on
    it. `kept_fraction` includes the slice header and elide markers in kept_tokens
    (can exceed 1.0 on stub-heavy files); it biases toward whole (fail-safe) and
    is NOT a clean fraction-of-file-kept — don't read it as one."""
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

    # Refactor backstop (round-3 sampling): the LLM mislabeled edit_target=false
    # on the very files plan/risk propose edits in; trusting the flag alone let
    # the edit site get sliced. Files NAMED IN THE GOAL of a refactor task are
    # edit targets by construction — forced whole in every non-root node, no LLM
    # opinion consulted. Root nodes analyze rather than propose and may slice
    # (spec appendix blessed recon-slicing explicitly). Stem match >= 6 chars
    # mirrors usage_context()'s convention.
    goal = tree.get("goal", "")
    roots = {sg["id"] for sg in tree["subgoals"] if not sg["depends_on"]}

    def _goal_named(rel: str) -> bool:
        stem = rel.rsplit("/", 1)[-1][:-3]
        return rel in goal or (len(stem) >= 6 and stem in goal)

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
        for extra in sorted(set(node_choices) - tree_paths):
            log.append({"action": "drop-file-not-in-tree",
                        "trigger": "drop-file-not-in-tree",
                        "node": sg["id"], "file": extra})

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
            if task_type == "refactor" and sg["id"] not in roots and _goal_named(rel):
                ref["symbols"] = []
                log.append({**whole, "trigger": "refactor-goal-named"})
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
            for s in sorted(selected - set(tab)):
                log.append({"action": "drop-hallucinated-symbol",
                            "trigger": "drop-hallucinated-symbol",
                            "node": sg["id"], "file": rel, "symbol": s})
            selected &= set(tab)
            if choice.get("mode") == "whole" or not selected:
                ref["symbols"] = []
                log.append({**whole, "trigger": "empty-selection"})
                continue
            keep = closure(selected, src)
            rendered = render_slice(src, keep)
            kept_tok = _est_tokens(rendered)
            # Keep-fraction is the TOKEN ratio kept/whole — the trigger's job is
            # cost: block slices whose token saving is too small to justify slice
            # risk. A file dominated by module-level content (always preserved
            # verbatim) therefore correctly forces whole: slicing it saves ~nothing.
            # Being a ratio of two same-biased estimates, the chars×0.25 bias
            # cancels to first order (unlike the size-floor comparison).
            frac = kept_tok / whole_tok if whole_tok else 1.0
            adjacent = SLICE_KEEP_FRACTION / _EST_BIAS < frac < SLICE_KEEP_FRACTION * _EST_BIAS
            if frac > SLICE_KEEP_FRACTION:
                # selected (raw LLM choice) vs kept (post-closure) is the
                # Cause-A/B discriminator on a trip: small selected + large kept
                # = genuine entanglement (closure balloon, honest not-sliceable);
                # large selected = the LLM wants most of the file
                entry = {**whole, "trigger": "keep-fraction",
                         "selected": sorted(selected), "kept": sorted(keep),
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
            entry = {"action": "slice", "trigger": None,
                     "node": sg["id"], "file": rel,
                     "selected": sorted(selected), "kept": sorted(keep),
                     "kept_tokens": kept_tok, "whole_tokens": whole_tok,
                     "kept_fraction": round(frac, 3)}
            if adjacent:
                entry["threshold_adjacent"] = True
            log.append(entry)
    return tree, log
