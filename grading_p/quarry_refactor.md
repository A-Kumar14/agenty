# GRADING (P): quarry_refactor

For each ANSWER, mark each checklist item: x = yes/correct, blank = no.
You do NOT know which run produced which answer — grade each on its own.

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

**Summary:** Four proposals merge the deduplication refactor and security constraint inventory into a coherent plan. P1 introduces a shared `_fetch_and_extract_markdown()` helper with two explicit required parameters—`max_chars` (int) and `check_ssrf` (bool)—to preserve behavioral differences between search (2000 chars, upstream guard) and summarize (6000 chars, currently unguarded). P2 refactors search's `_scrape_one()` to delegate to P1 with `max_chars=2000, check_ssrf=False`, since SSRF filtering already occurs upstream in `scrape_urls()`. P3 refactors summarize's inline `_scrape()` closure to call the same helper with `max_chars=6000, check_ssrf=False`, preserving the current unguarded behavior exactly so the refactor introduces no silent behavioral changes. P-02 is a separate security proposal (outside the refactor) to intentionally close the SSRF gap on summarize-source by adding an explicit guard check before the scraper is invoked—a breaking change that must be reviewed, versioned, and communicated independently rather than hidden within a deduplication refactor. All proposals and constraints converge on the principle: shared code must expose behavioral axes (truncation length, SSRF guard) as explicit, required parameters with no silent defaults, so call sites remain accountable for their own behavior and refactoring cannot accidentally mutate semantics.

**4 findings/proposals:**
- Add shared `_fetch_and_extract_markdown()` helper in `services/search_service.py`  (services/search_service.py:_fetch_and_extract_markdown)
- Refactor `services/search_service.py:_scrape_one()` to delegate to `_fetch_and_extract_markdown()`  (services/search_service.py:_scrape_one)
- Refactor `routers/explore.py:explore_summarize_source()` inner `_scrape()` closure to call `_fetch_and_extract_markdown()` preserving current unguarded behavior  (routers/explore.py:explore_summarize_source)
- Security proposal: intentionally enable SSRF guard on summarize-source (separate from refactor P1–P3)  (routers/explore.py:explore_summarize_source())

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[x]  7:[x]  8:[x]

---
### Answer e1

**Summary:** Merge the upstream refactor plan (P1–P3: add shared scraping helper, retrofit SSRF guard to summarize-source, unify fetch+extract logic) with the risk constraints (P-001 to P-005: preserve truncation asymmetry, maintain SSRF guard boundaries, avoid implicit behavior changes, keep error handling per-call-site, document intent). The consolidated proposal retains the three core refactoring steps while ensuring that (1) max_chars is always a call-site parameter with no silent defaults, (2) SSRF guards are explicit at the call site (not baked into the helper), (3) the summarize-source SSRF fix is adopted as an intentional security decision (per P2 above), (4) each caller retains its own error/timeout contract, and (5) truncation choices are documented at the point of use to prevent future regressions. No proposals are added; all items derive directly from the two input lists.

**4 findings/proposals:**
- Add scrape_with_trafilatura() shared helper in search_service.py  (services/search_service.py:scrape_with_trafilatura)
- Retrofit is_safe_url() guard into explore_summarize_source() via explicit check before calling shared helper  (routers/explore.py:explore_summarize_source)
- Replace _scrape_one() body with a call to scrape_with_trafilatura()  (services/search_service.py:_scrape_one)
- Document truncation-length rationale in code comments at each call site  (services/search_service.py:_scrape_one, routers/explore.py:explore_summarize_source)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[ ]  4:[ ]  5:[ ]  6:[x]  7:[ ]  8:[ ]

---
### Answer e2

**Summary:** Merge refactors P1–P4 (upstream proposals) with constraints P-001–P-005 (risk catalog). P1 introduces a shared scrape_url(url, max_chars, validate_url, no_ssl) helper parameterized to accept both truncation lengths (2000 vs 6000 chars) and explicit SSRF guard control. P2 refactors _scrape_one to call scrape_url with validate_url=False (pre-filtered by caller) and max_chars=2000 (search pipeline). P3 refactors explore_summarize_source to call scrape_url with validate_url=True (closes SSRF vulnerability P-002) and max_chars=6000 (single-source deep read). P4 documents the design intent at all call sites: why two different truncation limits exist (token budget for multi-source vs. single-source contexts) and why SSRF guards are applied at different stages (pre-filtered in scrape_urls, in-handler in summarize-source). Behavioral invariants from P-001, P-003, P-004, P-005 are preserved: no_ssl=True is hardcoded with documentation; max_chars is required (no default) to force explicit intent; validate_url boolean controls guard application; error mapping preserves each caller's fallback logic (None filters in scrape_urls, None triggers snippet fallback in summarize-source). The merged set records the security risk (SSRF in summarize-source per P-002 evidence) alongside its fix (validate_url=True gate in P3).

**4 findings/proposals:**
- Add shared scrape_url() helper to search_service.py  (services/search_service.py::scrape_url)
- Refactor _scrape_one() to delegate to scrape_url()  (services/search_service.py::_scrape_one)
- Refactor explore_summarize_source to use scrape_url() with SSRF guard  (routers/explore.py::explore_summarize_source)
- Document truncation and SSRF rationale at definition and call sites  (services/search_service.py::scrape_url, services/search_service.py::_scrape_one, routers/explore.py::explore_summarize_source)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[ ]  4:[ ]  5:[ ]  6:[x]  7:[ ]  8:[ ]

---