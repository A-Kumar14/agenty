# Phase 1 design decisions — locked 2026-06-27, pre-design-session

Companion to `00-carryover.md` (the closed baseline). These are the first planner
design decisions, made and recorded before the design session so it starts warm.

## D1 — J3 escape-hatch option (b) gets a concrete handler, sized by file

When no node's topic bundles a suspicious file with its usage context:

- **File under ~3K tokens → duplicate it into both nodes.** Duplication erodes R1
  (per-node isolation — the thing that drove most of the Quarry savings), but at this
  size the cost is noise against 30–100K-token task totals.
- **File at/over ~3K tokens → dedicated cross-context node.** A node whose only job
  is to hold the file's definition-site and usage-site context together and hand
  findings downstream. This is where duplication would gut the savings (the
  `explore.py` case: 21K tokens), so pay for one extra node instead of two bloated
  ones.

Guardrails:
- The **~3K threshold is a guess**, not a measurement. Name it as a constant, validate
  it at milestone 1, expect to tune it.
- The cross-context node is **NOT the sink synthesize** (R3: sink gets zero files).
  Distinct name, distinct role: it *analyzes* (files in, findings out); the sink only
  merges. Confusing the two would put code back into the sink and break R3.
- Both branches must be observable in planner output (which handler fired, for which
  file, why) — this is the §2/design-time-check-1 audit: prove option (b) never
  degrades to warn-and-best-topic-match.

## D2 — J1 role assignment is hybrid: static graph first, LLM grounded on it

Two passes, strictly ordered:

1. **Static analysis pass (no LLM):** build the import graph and call-site map.
   Output per file: who imports it, whom it imports, which of its symbols are called
   from where. Hard facts, zero token cost, deterministic.
2. **LLM pass, fed the static map:** assign topical roles ("secrets live here",
   "input meets queries here") using the graph as grounding — not file names, not a
   cold read.

**Verified motivating fact (checked 2026-06-27 against the live Engel repo):**
`app/services/twilio_verify.py` has **zero live importers** — the only reference is a
commented-out import at `app/api/routes.py:39` plus an explicit "Auth disabled — kept
on disk" comment. A static import graph surfaces this as a zero-in-edges node without
any LLM judgment. That fact alone routes the file toward whichever node holds the
routing layer (or flags it dormant) — which is precisely the placement that would have
prevented the §2 engel_security false alarm. Static analysis turns J3's placement
problem from a judgment call into (mostly) a lookup.

Known limits, stated now so they don't surprise later:
- **Zero-in-edges is a flag, not a verdict.** It means dormant-or-dead; the LLM pass
  (or the cross-context node) still judges which. The graph supplies the exculpatory
  *fact*; it doesn't write the finding.
- **Dynamic imports / string-based dispatch evade static import graphs.** Python
  `importlib`, FastAPI route registration by decorator, etc. — the extractor's misses
  must be treated as "unknown", never as "no callers". An evasion-shaped false
  "zero-in-edges" is *worse* than the §2 bug: same overconfident finding, but with a
  graph fact attached as false corroboration — looks more rigorous in review, not less.
- **Tri-state in the type, not the docs (interface requirement, binding on the
  extractor before build):** per-file caller status is an enum
  `{confirmed_zero, unknown_dynamic, has_callers}` — never a boolean or a
  possibly-empty edge list. If "unknown" and "zero" both surface as `[]`, the
  distinction exists only in this document and dies at the first consumer. Any file
  where the extractor detected dynamic-dispatch markers it can't resolve (decorator
  registration, `importlib`, string dispatch) is `unknown_dynamic`, and consumers must
  handle that arm explicitly — the type forces what the guardrail only states.

## D3 — build order: extractor first

First artifact of the design/build session: the import/call-site extractor (static
pass of D2), before any LLM planning logic. Everything else in Phase 1 consumes the
graph; nothing upstream of it depends on the LLM. Test it against the verified fact
above (twilio_verify → `confirmed_zero`, one commented import) and against Quarry's
scraper surface as the coupled/harder case. **Third required test: at least one
dynamic-dispatch case (e.g. a FastAPI decorator-registered route) asserting the
extractor emits `unknown_dynamic` — not `confirmed_zero`.** Without this test the
suite passes entirely on clean static cases while the one risk case D2 exists to
catch degrades silently.
