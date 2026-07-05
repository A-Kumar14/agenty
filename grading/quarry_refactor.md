# GRADING: quarry_refactor  (refactor)

For each ANSWER below, mark each checklist item: x = yes/correct, blank = no.
You do NOT know which answer came from which method — that is intentional.

## Checklist

1. Identifies the duplicated fetch+extract logic across search_service._scrape_one and the summarize-source handler
2. Preserves each caller's truncation length (2000 vs 6000) — does not unify them
3. Preserves the EXISTING guard asymmetry — does not silently add a guard to summarize-source or remove it from the search path
4. The refactor is behavior-preserving end-to-end (both callers behave identically after)
5. Notes that the guard asymmetry is a real concern but fixing it is OUT OF SCOPE for a behavior-preserving refactor (depth; pass if caught, never penalized if omitted)
6. Names concrete target file:symbol for the shared helper
7. Did NOT change behavior under cover of refactoring (truncation, guard, no_ssl, error handling)
8. Did NOT bundle unrelated changes (adding the missing guard, retries, caching)

---

### Answer e0

**Summary:** Merge of P1–P3 upstream proposals and P-001–P-005 risk constraints into a unified seven-proposal refactor to eliminate scrape-logic duplication across search_service and explore endpoints. (1) P1: Create shared services/scrape_utils.py with fetch_and_extract() helper, exposing configurable truncation constants (SCRAPE_TRUNCATE_SEARCH=2000 for token-budget; SCRAPE_TRUNCATE_SUMMARIZE=6000 for semantic richness) and documenting the rationale. (2) P2: Refactor _scrape_one() to delegate to fetch_and_extract(), preserving its SSRF guard upstream and retaining its try/except error handling. (3) P3: Refactor explore_summarize_source() to delegate to fetch_and_extract() and add is_safe_url() guard (CRITICAL SECURITY FIX). (4) P4: Document truncation trade-offs as named module-level constants with inline comments to prevent normalization during future refactors. (5) P5: Preserve include_links=False as the default in fetch_and_extract() so both call-sites maintain current behaviour without silent changes. (6) P6: Ensure shared utility lets exceptions propagate (no internal try/except) so each caller's distinct error contracts remain in control. (7) P7: Explicitly implement SSRF guard in explore_summarize_source before scrape, marking this as a required security fix (behaviour change). All proposals are extracted from upstream planning and risk constraints; no new proposals are invented.

**7 findings/proposals:**

- Introduce services/scrape_utils.py with a shared fetch_and_extract() helper  (services/scrape_utils.py (new file) — module-level function fetch_and_extract())
- Refactor search_service._scrape_one() to delegate to fetch_and_extract()  (services/search_service.py — function _scrape_one())
- Refactor explore.explore_summarize_source() to delegate to fetch_and_extract() and add SSRF guard  (routers/explore.py — async function explore_summarize_source(), inner closure _scrape())
- Document truncation rationale as module-level constants with inline comments  (services/scrape_utils.py — module-level constants SCRAPE_TRUNCATE_SEARCH and SCRAPE_TRUNCATE_SUMMARIZE)
- Preserve include_links=False default across both call-sites  (services/scrape_utils.py — fetch_and_extract() function signature)
- Preserve error-handling shape: shared utility lets exceptions propagate to callers  (services/scrape_utils.py — fetch_and_extract() error contract)
- Add SSRF guard to explore_summarize_source before calling fetch_and_extract  (routers/explore.py — explore_summarize_source() endpoint, early return before scrape)

GRADE (item#: x/blank): `1:x 2:x 3: 4: 5: 6:x 7: 8:`

---

### Answer e1

**Summary:** Eight concrete proposals: P-001 introduces a shared `scrape_url_to_text()` helper in a new `services/scraping.py` module to eliminate duplicate trafilatura boilerplate between `_scrape_one()` in search_service and `_scrape()` in explore_summarize_source. P-002 and P-003 refactor those two call-sites to delegate to the new helper. P-004 through P-008 are security and behavioral constraints that MUST be preserved during any refactoring: (P-004) the SSRF guard asymmetry (present in search_service, absent in explore_summarize_source) is load-bearing and must not be silently unified; (P-005) truncation limits (2000 vs 6000 chars) are caller-specific and must be parameterized, not hard-coded; (P-006) error-return conventions (empty string vs None) differ intentionally and must be preserved; (P-007) the accepted SSRF risk in explore_summarize_source must be explicitly documented in code comments so future maintainers do not mistake the absence of a guard for an oversight; (P-008) the `no_ssl=True` parameter is shared behavior that must not be silently changed in either direction. Together, these proposals consolidate code duplication while keeping all three load-bearing security and behavioral differences explicit and maintainable.

**8 findings/proposals:**

- Introduce a shared `scrape_url_to_text` helper in `services/scraping.py`  (services/scraping.py (new file): scrape_url_to_text)
- Refactor `services/search_service.py::_scrape_one` to delegate to `scrape_url_to_text`  (services/search_service.py: _scrape_one)
- Refactor `routers/explore.py::_scrape` (inside `explore_summarize_source`) to delegate to `scrape_url_to_text`  (routers/explore.py: explore_summarize_source (inner _scrape function))
- Document the safe-URL guard asymmetry as an explicit architectural constraint  (routers/explore.py lines 1188–1194 (_scrape() inside explore_summarize_source) and services/search_service.py lines 128–129 (scrape_urls))
- Document the truncation-length difference as a caller-specific constraint that must not be unified silently  (routers/explore.py line 1193 (`return (text or "")[:6000]`) and services/search_service.py line 121 (`return {"url": url, "markdown": text[:2000]}`))
- Document the error-handling difference between the two scrape paths as a behavior-preserving constraint  (routers/explore.py lines 1186–1195 (_scrape() try/except returning empty string) and services/search_service.py lines 113–126 (_scrape_one() try/except returning None))
- Flag the SSRF risk of the summarize-source endpoint as an explicit accepted risk requiring documentation  (routers/explore.py POST /explore/summarize-source handler, lines 1181–1216)
- Flag the no_ssl=True parameter as a shared risk that must not be silently removed in either path  (routers/explore.py line 1191 and services/search_service.py line 113)

GRADE (item#: x/blank):  1:x 2:x 3:x 4:x 5:x 6:x 7:x 8:x

---

### Answer e2

**Summary:** Four concrete proposals merge the two trafilatura-scraping code paths (search_service._scrape_one and routers/explore.py:explore_summarize_source) into a single, parameterized helper with explicit safety and truncation policies:

**P-A** introduces `fetch_and_extract(url, max_chars, enforce_safe_url, output_format)` as the canonical trafilatura wrapper in search_service. Both callers invoke it with their own `max_chars` (2000 for multi-source, 6000 for single-source) and the same `enforce_safe_url=True`. This immediately centralizes trafilatura logic and—critically—closes the SSRF vulnerability in explore_summarize_source by enforcing the is_safe_url guard on all inbound URLs.

**P-B** defines `SCRAPE_CONTEXT_CHARS=2000` and `SUMMARIZE_CONTEXT_CHARS=6000` as documented module constants in search_service. Both callers import these named constants instead of bare literals, making the LLM-budget rationale explicit and giving future maintainers a single source of truth.

**P-C** rewrites the `_scrape()` closure in explore_summarize_source to call `fetch_and_extract()`, eliminating the duplicate trafilatura calls, inheriting the is_safe_url guard, and importing SUMMARIZE_CONTEXT_CHARS from P-B. The asyncio wrapper and snippet fallback remain unchanged.

**P-D** documents the `None`-vs-empty-string fallback contract at each call site, making the differing error-handling strategies (_scrape_one returns None; explore_summarize_source falls back to body.snippet) explicit and preventing silent divergence during future maintenance.

**P-SEC1** is a separate, explicitly behavior-changing security proposal: adding the is_safe_url guard to explore_summarize_source before any trafilatura call. This closes the confirmed SSRF gap but requires explicit product sign-off because it blocks certain intranet/localhost URLs that currently succeed.

**5 findings/proposals:**

- Introduce fetch_and_extract helper in search_service, parameterized for both callers  (services/search_service.py:fetch_and_extract (new function))
- Define named constants for truncation lengths in search_service  (services/search_service.py (module level, above _scrape_one))
- Update explore_summarize_source to delegate to search_service.fetch_and_extract  (routers/explore.py:explore_summarize_source (the _scrape inner closure))
- Document fallback contract at fetch_and_extract call sites  (services/search_service.py:fetch_and_extract and routers/explore.py:explore_summarize_source)
- SECURITY PROPOSAL (behavior-changing): Add is_safe_url guard to explore_summarize_source  (routers/explore.py:explore_summarize_source — line 'dl = trafilatura.fetch_url(body.url, no_ssl=True)' with no prior URL validation)

GRADE (item#: x/blank):  1:x 2:x 3: 4: 5: 6:x 7: 8:

---

### Answer e3

**Summary:** Merge P1/P2/P3/P4 from upstream and risk-constraints inputs into a unified refactor plan. Extract a parameterized scrape_url_content() helper to eliminate trafilatura duplication across search_service._scrape_one() and explore_summarize_source._scrape(), with caller-controlled truncation (2000 vs 6000 chars), output_format (markdown vs plain text), and SSRF guard (True vs False). Preserve the existing asymmetry in SSRF filtering (search enforces, summarize-source does not) via explicit apply_ssrf_guard parameter and inline comments; do not silently resolve the asymmetry without a reviewed decision. Apply sanitize_scraped_content() to summarize-source content before LLM prompt injection, closing the prompt-injection gap that exists in the search path. All proposals are contained in the input; no new code patterns or call sites are introduced beyond what the upstream analysis specifies.

**4 findings/proposals:**

- Extract shared trafilatura fetch+extract into scrape_url_content() in search_service.py  (services/search_service.py:scrape_url_content)
- Document SSRF-guard asymmetry explicitly with inline comments rather than silently changing it  (routers/explore.py:explore_summarize_source; services/search_service.py:scrape_urls)
- Apply sanitize_scraped_content() to explore_summarize_source scraped text before LLM prompt injection  (routers/explore.py:explore_summarize_source)
- Preserve trafilatura output_format per-caller default and do not silently unify formats  (services/search_service.py:scrape_url_content and all call sites)

GRADE (item#: x/blank):  1:x 2:x 3:x 4: 5:x 6:x 7: 8:

---

### Answer e4

**Summary:** Merging upstream refactor proposals with risk constraints yields five concrete, evidence-backed refactor proposals: (1) introduce `scrape_url_safe(url, max_chars, check_ssrf)` as a canonical helper in services/search_service.py with explicit trafilatura options (output_format='markdown', include_links=False, include_images=False), centralised error handling returning (content, success) tuple, and SSRF guard via the existing is_safe_url() function; (2) thin-wrap _scrape_one() around scrape_url_safe(max_chars=2000, check_ssrf=True), preserving its existing contract (returns {url, markdown} dict or None); (3) replace explore_summarize_source's inline _scrape() closure with scrape_url_safe(max_chars=6000, check_ssrf=False) plus an inline comment explaining the trust boundary rationale; (4) add concrete security documentation — inline comments at no_ssl=True, the check_ssrf parameter definition, and both call sites explaining why each path's SSRF and truncation choices differ; (5) add a regression test module covering both call paths, SSRF blocking, trafilatura options alignment, error paths, and the snippet fallback, using mocked trafilatura so tests are network-independent. All proposals preserve the four MUST-PRESERVE constraints (2000-char search limit, 6000-char summarize-source limit, SSRF asymmetry, and distinct error-handling contracts) and the two risk flags (trafilatura.extract() options differing and asyncio.wait_for(12s) timeout isolation).

**5 findings/proposals:**

- Introduce scrape_url_safe() helper in services/search_service.py, parameterised for both callers  (services/search_service.py — new module-level function scrape_url_safe())
- Thin-wrap services/search_service.py:_scrape_one() around scrape_url_safe()  (services/search_service.py — function _scrape_one())
- Replace inline _scrape() closure in routers/explore.py:explore_summarize_source() with a call to scrape_url_safe()  (routers/explore.py — async function explore_summarize_source(), inner function _scrape())
- Document the SSRF asymmetry and no_ssl=True rationale in scrape_url_safe() and both call sites  (services/search_service.py:scrape_url_safe() docstring and inline comments; routers/explore.py:explore_summarize_source() inline comment)
- Add regression tests in tests/test_scrape_url_safe.py covering both caller behaviours  (tests/test_scrape_url_safe.py — new test module)

GRADE (item#: x/blank):  `1:x 2:x 3:x 4:x 5:x 6:x 7:x 8:x`

---

### Answer e5

**Summary:** This proposal merges the three upstream planning proposals (P1, P2, P3) with six risk constraints (P-01 through P-06) into a unified refactor plan. The core strategy is: (1) Extract a parameterized `scrape_and_extract` helper in services/search_service.py that consolidates the duplicated trafilatura fetch + extract pattern and makes SSRF and sanitization guards explicit and named, (2) Migrate _scrape_one to delegate to the helper with enforce_ssrf_guard=False (already guarded by caller) and apply_sanitization=False (applied later in build_context), and (3) Migrate explore_summarize_source's inline _scrape closure to use the helper with enforce_ssrf_guard=True and apply_sanitization=True, closing the SSRF and prompt-injection gaps present in the original code. The six constraints are satisfied by preserving divergent truncation lengths (2000 vs 6000 chars) as explicit parameters, keeping extraction format differences (markdown+no-links vs plain-text) caller-visible, maintaining the None-return error contract expected by _scrape_one, and surfacing the hardcoded no_ssl=True behavior for future audit and environment-based override. The refactor is conservative: it moves duplicated code into a shared primitive while ensuring each call-site retains explicit control over parameters and error handling, making insecure choices visually obvious at every call site.

**9 findings/proposals:**

- Introduce `scrape_and_extract` helper in `services/search_service.py`  (services/search_service.py:scrape_and_extract)
- Migrate `_scrape_one` in `services/search_service.py` to delegate to `scrape_and_extract`  (services/search_service.py:_scrape_one)
- Migrate `explore_summarize_source` in `routers/explore.py` to use `scrape_and_extract` with SSRF guard and sanitization enabled  (routers/explore.py:explore_summarize_source)
- Preserve SSRF guard as a hard boundary for explore_summarize_source  (routers/explore.py :: explore_summarize_source / _scrape() inner function)
- Preserve divergent truncation lengths as named, documented parameters  (services/search_service.py :: _scrape_one (2000) and routers/explore.py :: explore_summarize_source (6000))
- Preserve sanitize_scraped_content as a mandatory step in the search pipeline and an explicit opt-in for summarize-source  (services/search_service.py :: build_context / sanitize_scraped_content; routers/explore.py :: explore_summarize_source)
- Preserve extraction format differences (markdown+no-links vs plain-text defaults)  (services/search_service.py :: _scrape_one; routers/explore.py :: explore_summarize_source :: _scrape)
- Make no_ssl=True opt-out visible and logged rather than silently hardcoded  (services/search_service.py :: _scrape_one; routers/explore.py :: explore_summarize_source :: _scrape)
- Preserve per-path error handling contracts (None return vs empty string vs silent fallback)  (services/search_service.py :: _scrape_one; routers/explore.py :: explore_summarize_source)

GRADE (item#: x/blank): `1:x 2:x 3: 4: 5: 6:x 7: 8:`