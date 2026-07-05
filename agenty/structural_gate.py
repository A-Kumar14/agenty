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

KNOWN LIMITS (both recorded in docs/future with dispositions):
1. Proposal routing is name-substring over proposal text fields; a proposal
   that renames the preserved symbol out of all fields escapes the gate.
   Fix = diff proposals against the whole preserved file; out of scope here.
2. External-helper guard defaults are invisible: a preserved path delegating
   to a helper NOT defined in the sketch passes clean even if that helper's
   hidden guard default is truthy — the gate cannot see the signature, so
   "guard param omitted" is itself undecidable there. Resolved-as-clean is a
   documented limit, not a verification (checkpoint review, 2026-07-05).
   MITIGATION: rules should list a preserved path's real guard-wrapping
   helpers as additional preserved_paths, making their defaults visible.
   Proper fix = rule-declared helper signatures pulled from the frozen repo;
   queued as a scoped follow-up, not interleaved here.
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


@dataclass
class Located:
    """Per preserved symbol: its proposed def (if any), rebinding assigns, and
    call expressions into it found anywhere in the extracted code."""
    defs: dict
    rebinds: dict
    calls: dict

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


def _guard_calls_in(node: ast.AST, guard_functions: list[str]) -> list[ast.Call]:
    if node is None:
        return []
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
    ORIGINAL form. CONTRACT: an empty return means VERIFIED-CLEAN, and that is
    only possible when a proposed def existed to verify. No def (absent,
    rebind-only, or call-only) is a can't-verify -> E_SYMBOL, never []."""
    findings: list[tuple[str, str]] = []
    orig_def = next((n for n in ast.walk(original)
                     if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                     and n.name == name), None)
    orig_guard_calls = _guard_calls_in(orig_def, guard_functions)

    proposed = loc.defs.get(name)
    if proposed is None:
        return [(E_SYMBOL,
                 f"{name}: no verifiable proposed def "
                 f"(absent, rebind-only, or call-only form)")]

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
                    continue      # helper doesn't take this param / not in sketch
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
    (regexes). The import-shape test re-verifies at every run so a future edit
    to the frozen module fails loudly here, not at wiring."""
    from agenty.behavior_gate import RULES as _FROZEN
    rule = _FROZEN.get(task_id)
    if rule is None:
        return False
    hay_path = f"{p.get('title', '')}\n{p.get('target', '')}".lower()
    if not any(m in hay_path for m in rule.target_markers):
        return False
    text = f"{p.get('title', '')}\n{p.get('sketch', '')}\n{p.get('rationale', '')}"
    return any(re.search(m, text, re.I) for m in rule.change_markers)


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
    """Orchestrator. The result carries ALL findings — a fail does not suppress
    co-occurring eyeball findings; the human investigating a fail sees them."""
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
        # symbol out of ALL fields escapes the gate entirely (docs/future).
        touch_hay = f"{p.get('title', '')}\n{p.get('target', '')}\n" \
                    f"{p.get('rationale', '')}\n{p.get('sketch', '')}"
        touched = [n for n in names if n in touch_hay]
        if not touched:
            continue
        if is_quarantined(p, rule.quarantine_markers):
            # quarantine EXCUSES unconditionally — the proposal declares itself
            # an out-of-scope behavior change, so there is nothing to verify:
            # violations and can't-tells alike are excused (a quarantined
            # companion proposal with a parseable one-line sketch must not
            # E_SYMBOL its way into needs_eyeball; calibration caught this)
            findings.append(Finding(pid, A_QUARANTINED,
                                    "explicitly quarantined; not analyzed"))
            continue
        mods = extract_code_blocks(p.get("sketch") or "")
        if not mods:
            findings.append(Finding(pid, E_PROSE,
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
        if not prop_codes and regex_escalates(task_id, p):
            prop_codes.append((E_REGEX, "frozen-gate regex hit on structural pass"))
        findings.extend(Finding(pid, c, d) for c, d in prop_codes)

    return StructuralResult(task_id, aggregate_status([f.code for f in findings]),
                            findings)
