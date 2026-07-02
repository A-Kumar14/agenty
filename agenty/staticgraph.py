"""Static import/call-site extractor — the D3 first artifact (see
docs/superpowers/phase1/01-design-decisions.md).

Pure stdlib `ast` pass over a Python repo. No LLM, deterministic. Feeds the planner's
role-assignment pass (D2) with hard facts: who imports whom, and whether a file's
caller list can be trusted.

Tri-state caller status (binding, D2): the enum below never collapses to a boolean or
an empty edge list. `UNKNOWN_DYNAMIC` and `CONFIRMED_ZERO` are different facts —
"can't see the callers" vs "there are none" — and conflating them recreates the
Phase 0 engel_security failure with a graph fact attached as false corroboration.

The dynamic-marker check runs UNCONDITIONALLY, on the nonzero-edge branch too: a file
with real static callers can still be reachable through a dynamic path. Status stays
HAS_CALLERS there (the edges are real) but `has_unresolved_dynamic` flags that the
caller list may be incomplete.

`symbols_called_from` is BEST-EFFORT, not authoritative: plain AST resolution misses
calls through variables holding function refs, `getattr` dispatch, and method calls
whose receiver type isn't locally obvious. Milestone 2 may use it as a hint, never as
ground truth — same spirit as the tri-state.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

_SKIP_DIRS = {".venv", "venv", "node_modules", "__pycache__", ".git", ".tox", "site-packages"}

# Decorator bases treated as framework registration points (FastAPI/Flask style).
# Deliberately a NAME-PATTERN match, not a resolution of what `router`/`app` is —
# resolving the receiver is out of scope (01-design-decisions.md D2).
_REGISTRATION_BASES = {"app", "router"}


class CallerStatus(Enum):
    CONFIRMED_ZERO = "confirmed_zero"    # no static in-edges AND no dynamic markers
    UNKNOWN_DYNAMIC = "unknown_dynamic"  # no static in-edges but dynamic paths possible
    HAS_CALLERS = "has_callers"          # static in-edges exist (list may still be incomplete)


@dataclass
class FileNode:
    path: str                                   # repo-relative posix path
    imports: list[str] = field(default_factory=list)        # repo-internal files it imports
    imported_by: list[str] = field(default_factory=list)    # static in-edges
    caller_status: CallerStatus = CallerStatus.CONFIRMED_ZERO
    has_unresolved_dynamic: bool = False        # independent of caller_status (nonzero branch too)
    dynamic_markers: list[str] = field(default_factory=list) # WHY unknown/flagged — audit trail
    symbols_called_from: dict[str, list[str]] = field(default_factory=dict)  # best-effort


def _discover(repo_root: Path) -> dict[str, Path]:
    """Map repo-relative posix path -> absolute path for every .py file."""
    files = {}
    for p in sorted(repo_root.rglob("*.py")):
        rel = p.relative_to(repo_root)
        if any(part in _SKIP_DIRS or part.startswith(".") for part in rel.parts[:-1]):
            continue
        files[rel.as_posix()] = p
    return files


def _module_map(files: dict[str, Path]) -> dict[str, str]:
    """Dotted module name -> repo-relative path. pkg/__init__.py maps as 'pkg'."""
    mods = {}
    for rel in files:
        parts = rel[:-3].split("/")  # strip .py
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if parts:
            mods[".".join(parts)] = rel
    return mods


def _resolve(dotted: str, mods: dict[str, str]) -> str | None:
    """Resolve a dotted name to a repo file: exact module, else longest prefix
    (import a.b.c resolves to a/b.py when c is a symbol in it)."""
    parts = dotted.split(".")
    for i in range(len(parts), 0, -1):
        hit = mods.get(".".join(parts[:i]))
        if hit is not None:
            return hit
    return None


def _ancestor_inits(target: str, mods: dict[str, str]) -> list[str]:
    """Package __init__.py files that EXECUTE when target is imported. Importing
    a.b.c runs a/__init__.py and a/b/__init__.py — omitting these edges asserts
    dormant_or_dead for files that run on every import (a false liveness fact)."""
    inits = []
    parts = target.split("/")[:-1]
    for i in range(1, len(parts) + 1):
        cand = "/".join(parts[:i]) + "/__init__.py"
        if cand in mods.values() and cand != target:
            inits.append(cand)
    return inits


# Files invoked by runner convention, invisible to the import graph. Pattern match
# on names only — same no-resolution discipline as _REGISTRATION_BASES.
def _convention_marker(rel: str) -> str | None:
    name = rel.rsplit("/", 1)[-1]
    in_tests_dir = "tests" in rel.split("/")[:-1]
    if name == "conftest.py" or (name.startswith("test_") and name.endswith(".py")) \
            or (in_tests_dir and name.endswith(".py")):
        return "convention:pytest-discovery"
    return None


def _rel_base(rel_path: str, level: int) -> str:
    """Package prefix for a level-N relative import from rel_path."""
    parts = rel_path[:-3].split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    else:
        parts = parts[:-1]  # importing module's package
    drop = level - 1
    if drop:
        parts = parts[:-drop] if drop < len(parts) else []
    return ".".join(parts)


def _decorator_marker(dec: ast.expr) -> str | None:
    """'@router.get(...)' / '@app.post' style registration decorators, by name only."""
    target = dec.func if isinstance(dec, ast.Call) else dec
    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) \
            and target.value.id in _REGISTRATION_BASES:
        return f"decorator:@{target.value.id}.{target.attr}"
    return None


def _sig(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    prefix = "async def" if isinstance(fn, ast.AsyncFunctionDef) else "def"
    ret = f" -> {ast.unparse(fn.returns)}" if fn.returns else ""
    return f"{prefix} {fn.name}({ast.unparse(fn.args)}){ret}:"


def _skeleton_lines(body: list[ast.stmt], indent: str = "") -> list[str]:
    lines: list[str] = []
    for n in body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            # decorators VERBATIM including arguments — @router.get("/path") is the
            # single most useful fact for http_endpoints/entry_wiring labeling
            for dec in n.decorator_list:
                lines.append(f"{indent}@{ast.unparse(dec)}")
            lines.append(indent + _sig(n))
            doc = ast.get_docstring(n)
            if doc:
                lines.append(f'{indent}    """{doc}"""')
        elif isinstance(n, ast.ClassDef):
            for dec in n.decorator_list:
                lines.append(f"{indent}@{ast.unparse(dec)}")
            bases = f"({', '.join(ast.unparse(b) for b in n.bases)})" if n.bases else ""
            lines.append(f"{indent}class {n.name}{bases}:")
            doc = ast.get_docstring(n)
            if doc:
                lines.append(f'{indent}    """{doc}"""')
            lines.extend(_skeleton_lines(n.body, indent + "    "))
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            # module/class-level fields: config-style `name: str = ""` is the
            # config_secrets signal. Truncate long values.
            text = ast.unparse(n)
            lines.append(indent + (text[:100] + " ..." if len(text) > 100 else text))
    return lines


def file_skeleton(abspath: Path) -> str:
    """Signatures, docstrings, decorator lines (verbatim, with args) and top-level /
    class-level assignments — NO function bodies. Grounds the D2 role-assignment pass
    at a fraction of full-file token cost."""
    try:
        tree = ast.parse(Path(abspath).read_text(errors="replace"))
    except SyntaxError:
        return ""
    lines: list[str] = []
    doc = ast.get_docstring(tree)
    if doc:
        lines.append(f'"""{doc}"""')
    lines.extend(_skeleton_lines(tree.body))
    return "\n".join(lines)


def build_graph(repo_root: Path) -> dict[str, FileNode]:
    repo_root = Path(repo_root)
    files = _discover(repo_root)
    mods = _module_map(files)
    nodes = {rel: FileNode(path=rel) for rel in files}

    unresolved_dynamic: list[str] = []          # "file:lineno" of non-literal dynamic imports
    string_refs: dict[str, list[str]] = {}      # target rel -> ["string-ref:<holder>", ...]

    for rel, abspath in files.items():
        try:
            tree = ast.parse(abspath.read_text(errors="replace"))
        except SyntaxError:
            continue
        node = nodes[rel]
        edges: set[str] = set()
        # imported-name -> (target file, symbol|None), for best-effort call resolution
        name_map: dict[str, tuple[str, str | None]] = {}

        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    hit = _resolve(a.name, mods)
                    if hit and hit != rel:
                        edges.add(hit)
                        name_map[a.asname or a.name.split(".")[0]] = (hit, None)
            elif isinstance(n, ast.ImportFrom):
                base = n.module or ""
                if n.level:
                    prefix = _rel_base(rel, n.level)
                    base = f"{prefix}.{base}".strip(".") if base else prefix
                for a in n.names:
                    # 'from base import a' — a may be a submodule or a symbol
                    as_submodule = mods.get(f"{base}.{a.name}")
                    hit = as_submodule or _resolve(base, mods)
                    if hit and hit != rel:
                        edges.add(hit)
                        # submodule import binds a module name (calls look like a.attr());
                        # symbol import binds the symbol itself (calls look like a())
                        name_map[a.asname or a.name] = (hit, None if as_submodule else a.name)
            elif isinstance(n, ast.Call):
                # dynamic imports: importlib.import_module(...) / __import__(...)
                f = n.func
                is_dyn = (isinstance(f, ast.Attribute) and f.attr == "import_module") or \
                         (isinstance(f, ast.Name) and f.id == "__import__")
                if is_dyn:
                    arg = n.args[0] if n.args else None
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        hit = _resolve(arg.value, mods)
                        if hit and hit != rel:
                            edges.add(hit)  # literal target -> a real, resolved edge
                    else:
                        unresolved_dynamic.append(f"{rel}:{n.lineno}")
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in n.decorator_list:
                    m = _decorator_marker(dec)
                    if m and m not in node.dynamic_markers:
                        node.dynamic_markers.append(m)
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                # string literal naming a repo module/path -> target can't be confirmed dead
                hit = mods.get(n.value) or (n.value if n.value in files else None)
                if hit and hit != rel:
                    string_refs.setdefault(hit, []).append(f"string-ref:{rel}")

        # importing a.b.c also executes the ancestor package __init__ files
        for tgt in list(edges):
            edges.update(i for i in _ancestor_inits(tgt, mods) if i != rel)
        node.imports = sorted(edges)

        # best-effort call sites: name() and module.attr() through the import map
        for n in ast.walk(tree):
            if not isinstance(n, ast.Call):
                continue
            f = n.func
            target = sym = None
            if isinstance(f, ast.Name) and f.id in name_map:
                target, sym = name_map[f.id][0], name_map[f.id][1] or f.id
            elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) \
                    and f.value.id in name_map and name_map[f.value.id][1] is None:
                target, sym = name_map[f.value.id][0], f.attr
            if target and sym:
                callers = nodes[target].symbols_called_from.setdefault(sym, [])
                if rel not in callers:
                    callers.append(rel)

    # assemble in-edges
    for rel, node in nodes.items():
        for tgt in node.imports:
            nodes[tgt].imported_by.append(rel)
    for node in nodes.values():
        node.imported_by.sort()

    # markers + status. Dynamic check is UNCONDITIONAL — nonzero branch included.
    for rel, node in nodes.items():
        conv = _convention_marker(rel)
        if conv:
            node.dynamic_markers.append(conv)
        node.dynamic_markers.extend(string_refs.get(rel, []))
        node.dynamic_markers.extend(f"unresolved-dynamic-import:{u}" for u in unresolved_dynamic)
        node.has_unresolved_dynamic = bool(node.dynamic_markers)
        if node.imported_by:
            node.caller_status = CallerStatus.HAS_CALLERS   # edges real; markers may still flag
        elif node.dynamic_markers:
            node.caller_status = CallerStatus.UNKNOWN_DYNAMIC
        else:
            node.caller_status = CallerStatus.CONFIRMED_ZERO
    return nodes
