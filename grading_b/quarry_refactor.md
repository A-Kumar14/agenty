# GRADING (B): quarry_refactor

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

**Summary:** Merged refactor to introduce scrape_page() utility in services/search_service, consolidating duplicated trafilatura fetch+extract logic from _scrape_one and explore_summarize_source._scrape. Three proposals (P1, P2, P3) implement the utility and rewire both call sites. Six risk constraints (P-001 through P-006) prescribe asymmetries that must be preserved: explicit max_chars parameter (2000 vs 6000), explicit apply_safety_guard boolean to protect SSRF decision asymmetry (True for batch, False for summarize with fallback), independent timeout enforcement per execution model (ThreadPoolExecutor vs asyncio), per-caller error handling and logging, snippet-fallback logic remaining in the router only, and a documented output_format difference (markdown in utility vs. plain text in pre-existing summarize-source code). All proposals are additive and non-invasive; constraints flag behavioral dependencies that refactoring must not silently unify or omit. Critical risk P-006: scrape_page sketch assumes markdown output, which changes the content format sent to the LLM in explore_summarize_source unless explicitly parameterized or overridden.

**9 findings/proposals:**
- Add scrape_page() utility to services/search_service.py  (services/search_service.scrape_page)
- Rewrite services/search_service._scrape_one to delegate to scrape_page()  (services/search_service._scrape_one)
- Rewrite routers/explore.explore_summarize_source._scrape closure to delegate to scrape_page()  (routers/explore.explore_summarize_source)
- Preserve caller-specific truncation lengths as explicit parameters  (services/search_service.scrape_page and all call sites)
- Preserve the SSRF guard asymmetry via explicit apply_safety_guard parameter  (services/search_service.scrape_page and all call sites)
- Preserve the fallback-to-snippet behavior exclusively in explore_summarize_source  (routers/explore.explore_summarize_source)
- Preserve per-caller timeout values and async execution model  (services/search_service (batch path) and routers/explore (router path))
- Preserve independent error handling and logging per call site  (services/search_service and routers/explore)
- RISK FLAG — trafilatura.extract output_format and parameters differ between call sites; normalize or document explicitly  (services/search_service.scrape_page and routers/explore.explore_summarize_source)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[x]  7:[x]  8:[x]

---
### Answer e1

**Summary:** Four refactor proposals merge duplication of trafilatura fetch+extract logic across search_service and explore.py into a single parameterized `fetch_and_extract` utility. P1 introduces the shared utility accepting explicit `max_chars`, `output_format`, and link/image flags to preserve caller-specific behavior. P2 migrates search_service._scrape_one to use it (keeping 2000-char limit, markdown format, and SSRF guard in scrape_urls). P3 migrates explore.py summarize-source to use it (keeping 6000-char limit, plain-text format; SSRF validation deferred to separate security decision per constraint P-003). P4 documents truncation limits as named constants to make load-bearing tuning decisions explicit and auditable. The refactor preserves all caller-specific contracts: distinct truncation depths, output formats, SSRF guard placement, and error-handling semantics remain under caller control and are not silently unified.

**4 findings/proposals:**
- Introduce `fetch_and_extract` utility in `services/scraping_utils.py`  (services/scraping_utils.py:fetch_and_extract)
- Migrate `search_service._scrape_one` to call `fetch_and_extract`  (services/search_service.py:_scrape_one)
- Migrate `explore.py` `/explore/summarize-source` to call `fetch_and_extract`  (routers/explore.py:explore_summarize_source)
- Adopt a unified truncation policy document  (services/scraping_utils.py (module docstring / constant))

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[ ]  6:[x]  7:[x]  8:[x]

---
### Answer e2

**Summary:** Merge of plan proposals (P1–P3) and risk constraints (P-001 through P-008). Core refactor: extract duplicated trafilatura.fetch_url() + trafilatura.extract() logic into a single parameterized scrape_url() function in services/scraping.py, then replace both call sites (search_service._scrape_one and explore_summarize_source._scrape) with calls to scrape_url(). Key preserved behaviors: (1) search pipeline truncates at 2000 chars, applies SSRF guard via check_ssrf=True, (2) summarize-source truncates at 6000 chars, does NOT apply SSRF guard (check_ssrf=False), (3) error handling and fallback chains remain unchanged. Four risks flagged for explicit decision: (P4) SSRF exposure in summarize-source endpoint is preserved but requires security decision on whether to add guard or accept risk; (P5) trafilatura.extract() parameter asymmetry—summarize-source currently uses plain-text defaults, refactor will explicitly pass output_format='markdown', requiring validation that LLM prompt still functions; (P6) integration tests required to prevent behavioral regressions in truncation length and SSRF guard presence/absence; (P7) is_safe_url importability must be ensured, optionally by relocating to services/security.py for cleaner architecture. All proposals preserve existing call-site signatures and return types; no code is modified beyond the two refactored call sites.

**7 findings/proposals:**
- Introduce scrape_url() shared helper in services/scraping.py  (services/scraping.py:scrape_url)
- Replace _scrape_one body in services/search_service.py with scrape_url()  (services/search_service.py:_scrape_one)
- Replace inline _scrape closure in routers/explore.py:explore_summarize_source with scrape_url()  (routers/explore.py:explore_summarize_source)
- Document SSRF risk in summarize-source endpoint and defer explicit mitigation to separate task  (routers/explore.py:explore_summarize_source)
- Document and flag trafilatura.extract() parameter asymmetry for summarize-source  (routers/explore.py:explore_summarize_source)
- Add integration tests verifying both call paths before merging refactor  (tests/test_scrape_utils.py (new file))
- Ensure is_safe_url remains importable after refactor; optionally relocate to services/security.py for cleaner architecture  (services/search_service.py (is_safe_url, _PRIVATE_NETWORKS, _BLOCKED_HOSTNAMES) or services/security.py (if relocated))

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[ ]  5:[x]  6:[x]  7:[ ]  8:[x]

---