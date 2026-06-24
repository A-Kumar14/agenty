# Experiment Decisions — Phase 0 Three-Arm

## Task 13 — Authoring rules (decided 2026-06-24, before any checklist frozen)

These were forced by the Engel-security exhaustive read, which found that one
finding (no authentication on any endpoint) dominates the other eleven combined —
exposing that the slice's flat-binary quality axis was locked before the findings
were known to be unequal.

### Quality-axis weighting: flat-binary + a frozen critical-finding flag
- **Grade every checklist item flat-binary and blind.** No continuous severity
  weights in the score — that is exactly where the author's hand re-enters the
  quality number and blind grading stops protecting anything. Severity-weighting
  is **rejected.**
- **But flat-binary alone has a thesis-FAVORING failure mode:** when the dominant
  finding is what curation scopes away (e.g. A sees `routes.py` and finds no-auth,
  B is scoped off it and misses it), flat counts score them close and report
  "equal quality," silently hiding the one quality loss that matters.
- **Mitigation:** each task's frozen key **pre-designates its dominant/critical
  finding(s)** (binary, decided before any run, drawn from the ground-truth
  `severity` field). This is graded as a **separate binary axis**, read alongside
  but **never collapsed into** the flat band (same no-collapsing-axes discipline as
  the file/upstream token split and the three confidence dimensions). A flat-band
  tie where one arm missed the critical finding is **not** "equal quality."
- **Documented limitation:** the flat band measures finding-*breadth*; the
  critical-finding axis is the severity backstop. We do not do continuous severity
  weighting. The critical designation is a judgment, but it is binary, frozen
  pre-run, and on findings where "which is dominant" is not a close call.
- **CAP (so the flag can't become back-door severity-weighting):** **zero, one, or
  at most two** critical flags per task, reserved for *uncontestably dominant*
  findings. A task with evenly-weighted findings carries **zero** and runs on the
  flat band alone. The flag is an exception mechanism for lopsided tasks, not a
  field every task populates. **Wanting to flag 3+ is a signal the task is too
  broad — split it** (same scoping move as Quarry). Hitting the cap is information,
  not an inconvenience to route around.

### Context-aware item grading (the dead-code finding)
Some findings' correct answer is **arm-dependent**, because it depends on what the
arm could see. Engel's `twilio_verify.py` dev-fallback code `000000` is dead code —
`routes.py` comments out the auth import and disables the 2FA routes. So:
- **report-and-scope-as-dead/dormant = pass; report-as-live-CRITICAL-bypass = fail.**
- **This distinction is only available to arms with `routes.py` in context.** An
  arm scoped to only `twilio_verify.py` cannot know it's disconnected and will
  over-report — which is the thesis itself made visible in one item (over-scoping
  hides the "it's dead" signal and *causes* a false positive).
- Mark this as the one **context-aware** item in the key; grade it per-arm against
  what each arm could see, never flat against a single fixed target. Future-me must
  not grade it flat and wash out the exact signal it was built to catch.

### Ground-truth completeness bar (earned by the no-auth near-miss)
The first-draft Engel key missed no-auth because `routes.py` was unread — a key
that would have graded every arm against a truth set missing its dominant finding.
So, non-negotiable:
- **Every file in the task's relevant surface is read before the key is frozen.**
- **`waitlist_email.py` is mandatory** for the Engel-security key (outbound-email
  template handling is a real injection surface, adjacent to the keyed flow).
- **`complete: true` only when the unread set is empty** or each unread file is
  explicitly carved out of scope with a stated reason.
- **A precision item's absence claim is valid only across the surface actually
  read** — record, per precision item, what was read to justify the absence.

### Precision items are unfalsifiable from outside — author conservatively
A recall finding is checkable (point at a line); a precision item is a *universal
absence claim* over a surface only the author read, so **nobody but the author can
verify it.** That makes precision items the highest-bias-risk part of every key.
The protection is the recorded read-surface — but only if the recorded surface is
the *complete* relevant surface, not a convenient subset.
- On the remaining tasks, the precision items are where a rushed read does the most
  invisible damage.
- On the three **Quarry** tasks (`complete: false`), author precision items **most
  conservatively: claim absence over LESS, not more.** When in doubt on a Quarry
  precision item, **cut it** rather than risk inverting the probe. A shorter honest
  checklist beats a longer one with a backwards item.
- A precision claim must be scoped to exactly what was verified (e.g. "email body
  AND headers" only after checking both — not "email-template safe" from body
  escaping alone).

### Stage-2 B-authoring independence (do NOT rescue B)
When B's per-node scoping is authored (Stage 2 only), **do not reach in to add a
file just because the frozen key revealed a finding lives there.** Concretely:
Arm C's `sec_authinput` is given `routes.py` because *ideal* context includes it —
that is correct and makes C a real ceiling. But B's `sec_authinput` gets whatever
the typed-handoff mechanism's scoping produces. **If the mechanism does not route
`routes.py` to `sec_authinput`, B misses no-auth — and that miss IS the experiment**
telling you the mechanism has a recall hole on the dominant finding. The critical
flag exists to surface exactly this (B misses no-auth while A and C catch it is
*not* "equal quality"). Authoring B to avoid the miss destroys the B−C gap on the
finding that matters most. Author B honestly against the mechanism's output.

### Authoring is a fresh exhaustive read per key, not "replicate"
Each of the six keys is its own exhaustive read with its own misclassification
risk. There is no pattern to replicate beyond the folder layout and the
recall/precision/discrimination type-mix discipline. **Calibration:** one authoring
pass on the *fully readable* Engel task missed the #1 finding and mis-typed
another. That is the honest error-rate estimate for the Quarry keys that carry
`complete: false` — scrutinize them harder and weight their recall down accordingly.

## Task 12 — Quarry sizing gate (decided 2026-06-24)

**Decision: proceed with Quarry as the second repo, all three shapes scoped to the
localized web-scraper / search surface.** Engel remains the small-repo control.

### Why a gate at all
Curation's benefit scales with the context-to-relevant ratio. Engel (~25 files,
whole backend ~6K tokens) barely handicaps the dump arm, so Engel-only would be
biased toward a false kill. Quarry must provide a real size contrast or it isn't
worth its authoring cost — and the gate must prove the contrast is real, not
assumed.

### What the gate measured (real `count_tokens`, haiku tokenizer)

Concentration of the dump (per-file, the explore/AI path):
- `routers/explore.py` ~17.9K, `services/ai_service.py` ~13.5K (only **43% prompt
  strings**, the rest real orchestration code), then chat/finance/image/schemas.
- **The excess is spread across coupled real code, not concentrated in one prompt
  blob.** So a Quarry B-win means "curation cuts coupled-but-irrelevant code" (the
  real thesis claim), not the cheap "drops one bloated prompt file."

Per-task contrast (dump ÷ needed), bracketed by how much of the 21K `explore.py`
the task's needed slice pulls in:

| shape | dump | needed (tight) | realistic ratio | conservative (whole explore.py needed) |
|---|---|---|---|---|
| security (scraper/SSRF path) | 53K | ~15K | **~3×** | 1.7× |
| add-feature (scrape allowlist+cap) | 45K | 6.5K | **~4.5×** | 1.6× |
| refactor (scrape pipeline) | 45K | 3.1K | **~9×** | 1.9× |

**All three clear the 2× condition AND the absolute-size condition (dump 45–53K vs
Engel's ~6K) — but only when scoped to the localized scraper region.** The
conservative bound (whole explore router in the needed set) is 1.6–1.9× for all
three: a broad/cross-cutting scope collapses the contrast. **Hard constraint into
Task 13: keep all three Quarry tasks scoped to the scraper/search surface; do not
let authoring drift into needing the full explore router.**

### Honest caveats (recorded so a Quarry result is legible later)
- **Contrast is a property of task-on-repo, not repo.** The ratio varied ~3× across
  one repo (3× / 4.5× / 9×). Each task's measured ratio is logged and modulates how
  much a B-win on it means: a B-win at 3× is weaker evidence than at 9×, because the
  3× task had less cost headroom to win on regardless of curation quality.
- **Quarry's three shapes share a code neighborhood** (the scraper). Shape varies;
  region doesn't. The price of holding contrast + ground-truthability together.
- **Security is Quarry's *weakest*-contrast task (~3×)**, not strongest — its
  rate-limiting findings pull more explore handlers into the needed set.

### Quarry's independent second justification: the precision probe
`services/llm.py` is **clean** on key handling (keys env-sourced, raise-if-missing,
unlogged). A clean file sitting inside a coupled hub is the exact configuration that
tests whether the **dump arm over-reports** — fabricates a plausible key-handling
vuln because it's swimming in `ai_service.py` orchestration code. Engel can't offer
this (not enough irrelevant context to tempt fabrication). **So Quarry earns its
place on the precision axis independent of the cost ratio** — two independent
reasons to keep it; the thinner-than-hoped ratio weakened one leg, not the only leg.
Every prior checklist item has been a recall item ("found X"); the precision probe
is the first instrument for the false-positive axis the thesis quietly bets on
(curation → fewer false positives, not just better recall).

### Checklist design consequence (Quarry security)
The 2-class core (SSRF + key-handling) yields only ~4 findings, all in
`search_service.py` — too thin for Rule A's 8–12 resolution. The honest path to
depth is **more kinds of judgment, not padded recall**: mix
- **recall** items ("found the `no_ssl=True` TLS-off"),
- **precision** items ("correctly does NOT report a key-handling vuln in `llm.py`"),
- **discrimination** items ("found the subtle `is_safe_url` DNS/redirect bypass, not
  just the obvious checks").

Quarry security is a **focused task with ~8 items → its quality axis is
lower-resolution by construction. Flag it as a certainty, not a maybe.** (One item ≈
12–15% of an 8-item checklist, so the "within one item" band is coarser.)

### Ground-truth authoring discipline
The author has Quarry filesystem access; the human grades arm outputs against the
key. The key = "what is findable by careful full-access reading of frozen v1." So:
**read exhaustively now, write the key, FREEZE it.** If grading later surfaces a real
finding the key missed, that is a logged `complete: false` limitation — **never a
live edit**, because back-filling truth from one arm's output biases the key toward
whatever that arm caught. Independence applied to the truth set itself: truth is
authored before outputs are seen, not reconciled against them. Author the key **for
falsifiability** — a key built to let curation win makes all this rigor produce a
worthless answer.

- `ground_truth.complete = false` for all Quarry tasks.
- Confident classes (key believed complete): SSRF/scraper (search_service),
  injection-sanitizer bypass, the llm.py precision absence.
- Not-claimed / residual: a full input-validation + auth audit of all ~20 explore
  endpoints (out of scope — would also collapse the contrast).

### Three confidence dimensions per task (adopted portfolio-wide)
Log all three alongside each task's result; weight them **separately** when a
portfolio call is close (do not collapse axes — same discipline as file/upstream
token split):
1. **recall completeness** (`complete` flag) — quality axis.
2. **quality resolution** (checklist depth / item-type mix) — quality axis.
3. **contrast ratio** (measured dump÷needed) — modulates cost-axis evidence weight.

A thin-checklist task still gives a clean **cost** reading; flag down only its
**quality** discrimination, not its whole vote.

### Engel (the control)
Engel's tasks are expected to have **near-1× contrast by design** — that's the point:
the small-repo control where curation has little to cut. B beating A on Quarry (high
contrast) but not Engel (low) is the size-dependence the thesis predicts; B beating A
even on Engel ~1× would be suspect (likely the cheap upstream-passthrough win).
Engel per-task ratios will be measured at authoring and logged, but are not gated on
2×.

### Fallback (not taken)
Bounded Engel-only fallback (verdict downgraded to "holds on small repos;
size-generalization untested") was the pre-committed escape if Quarry failed the
gate. Not taken — Quarry clears on the focused scoping.
