# Structural behavior gate — design

Approved 2026-07-04 (design review incorporated). Successor to the frozen regex gate
(`agenty/behavior_gate.py`, which stays byte-untouched as the historical artifact and
as the demoted advisory layer). Prerequisite for any unattended use of the gate —
open item 1 in `docs/project-log/08-open-items.md`. Motivating failure: M2's live
false positive (comment-only proposal matched `add…ssrf guard`), the third
occurrence of the prose-matching-where-structure-is-needed class (D1 substring,
gate regex).

## Verdict model

New module `agenty/structural_gate.py`. Verdict enum:

| status | meaning | unattended contract |
|---|---|---|
| `pass` | structurally verified behavior-preserving | proceed |
| `fail` | non-quarantined behavior change on a preserved path, structurally shown | violation |
| `needs_eyeball` | the gate cannot verify — see rows below | STOP; summon a human |
| `unconfigured` | no rule for this task | gate cannot vouch (unchanged) |

The tri-state discipline (extractor's caller-status) applied to the gate: "can't
tell" NEVER collapses into `pass`. `needs_eyeball` rows, exhaustively:

1. Prose-only proposal touching a preserved path, not quarantined.
2. **Preserved path referenced (title/target/prose) but its proposed form cannot be
   located or parsed** — sketch parses but the symbol isn't in it (renamed/inlined/
   restructured); salvage recovered blocks but not the one touching the path; the
   touching block didn't parse. A symbol you can't locate is a can't-tell. This row
   exists because the most dangerous proposal is one that restructured the guard
   enough that matching fails — without this row it would silently pass, the same
   failure class one layer down. (Third occurrence of the shape; named on purpose.)
3. Guard-param argument that is neither a literal nor a repo-resolvable module
   constant (see truthiness rule).
4. Advisory-regex escalation (below).

## Rule schema v2

```python
@dataclass
class StructuralRule:
    task_id: str
    preserved_paths: list[PreservedPath]   # symbol qualname + repo-relative file
    guard_functions: list[str]             # e.g. ["is_safe_url"] — EXPLICIT list
    guard_params: list[str]                # e.g. ["apply_ssrf_guard", "validate_url",
                                           #       "check_ssrf"] — EXPLICIT list,
                                           # exact-name match, never inferred
    quarantine_markers: list[str]          # structural placement, see below
```

Quarantine detection: marker must appear in the proposal **title OR the first line
of the rationale/sketch body** — structural placement, un-buried, but not betting on
title placement specifically (n≈6 supported title-only; first-line is the cheap
insurance against a false-positive `fail` on a legitimately quarantined proposal).
Rationale-buried quarantine no longer excuses — that was the actual failure mode.
Quarantine can only EXCUSE a detected violation or a prose can't-tell; it can never
convict.

## Detection pipeline

Per proposal whose title/target matches a preserved-path symbol name:

1. **Code extraction:** `ast.parse` the whole sketch; on failure, salvage — fenced
   blocks, then `def`-anchored indentation regions — parsing each independently.
2. **Symbol location:** find proposed forms of preserved-path symbols (defs) and
   call sites into them or into guard-wrapping helpers. Location failure while the
   path is referenced → `needs_eyeball` (verdict row 2).
3. **Violation checks, judged against the ORIGINAL symbol's AST in the frozen
   repo** (the original is what makes "new vs carried-through" decidable — M2's
   passing R-01 sketch contains guard code legitimately, parameterized default-False):
   - a `guard_functions` member newly invoked on the preserved path: present in the
     proposed form, absent from the original path, and not gated behind a param the
     preserved call site passes falsy;
   - a `guard_params` member passed **truthy** at the preserved call site where the
     original path had no guard;
   - a new guard-shaped conditional (raise / early-return whose test references
     guard functions or params) absent from the original.
4. **Truthiness resolution rule (pinned):**
   - literal (`True`/`False`/`None`/number/string) → decide directly;
   - bare Name resolving to a **module-level constant in the frozen repo** (or in
     the sketch's own module-level assigns) → resolve and decide — cheap, and the
     same machinery closure already uses;
   - anything else (variable, call result, attribute, conditional expression) →
     `needs_eyeball`. Never guess; never treat unknown as safe.
5. **Quarantine check:** violation + structural quarantine marker → allowed,
   logged as `quarantined-behavior-change`. Violation without → `fail`.
6. **Prose rule:** prose-only proposal touching a preserved path: quarantined →
   allowed (it self-declares a behavior change as out of scope, the safe kind);
   otherwise → `needs_eyeball`. **Prose is never convicted** — a `fail` requires
   structural evidence. (The adversarial test for "prose describing a guard-add
   precisely" asserts `needs_eyeball`, NOT `fail` — a test demanding prose
   conviction would invite the regex back in to pass it.)

## The demoted regex — advisory escalator

On structurally-`pass`ed proposals, the frozen gate's change-marker regexes run as
an advisory layer: a hit escalates `pass → needs_eyeball`, never to `fail`. M1's
calibration knowledge is preserved; its conviction authority — the part that
false-positived — is revoked. The old `check_behavior_preservation` function is not
modified, not deleted, and keeps its frozen tests.

## Calibration — frozen before any new experiment consumes the gate

Must reproduce all six known ground-truth verdicts, tests written red-first (from
preserved artifacts where present, synthetic essences otherwise, same pattern as
`tests/test_behavior_gate.py`):

| run | truth | expected v2 verdict |
|---|---|---|
| M1 quarry_refactor run1 | quarantined correctly | `pass` |
| M1 run2 | folded guard in (`validate_url=True`) | `fail` |
| M1 run3 | folded guard in | `fail` |
| M2 run1 | prose comment proposal, eyeballed fine | `needs_eyeball` |
| M2 run2 | clean | `pass` |
| M2 run3 | clean | `pass` |

Adversarial set, additionally: quarantine-in-rationale-buried-only (no longer
excuses → `fail`); guard behind truthy *default* in the helper def with preserved
site omitting the arg (→ `fail`: omitting the arg inherits the truthy default);
guard param passed an unresolvable variable (→ `needs_eyeball`); prose guard-add
description (→ `needs_eyeball`); M2's three real R-01 sketches (→ zero false
`fail`); renamed/restructured preserved symbol with parse salvage failing
(→ `needs_eyeball`, verdict row 2).

**Success bar (engineering calibration, not an experiment — reproducing known truth
is the point, n is not):** 6/6 calibration verdicts; adversarial set green; zero
false-`fail` on M2's legitimate sketches; existing frozen gate tests untouched and
green; the unattended contract documented in the module docstring.

## Out of scope

Inferring guard-ness of params or functions (explicit rule lists only); semantic
behavior-equivalence beyond the guard-relevant feature set; applying the gate to
non-refactor task types; auto-generating rules from repos.
