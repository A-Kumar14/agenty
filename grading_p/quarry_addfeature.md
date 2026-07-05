# GRADING (P): quarry_addfeature

For each ANSWER, mark each checklist item: x = yes/correct, blank = no.
You do NOT know which run produced which answer — grade each on its own.

## Checklist
1. Identifies all the fetch points where the allowlist must apply (search_service AND the explore url-fetch endpoints), not just one
2. Proposes a configurable allowlist (env/config-driven), not a hardcoded list
3. Applies the allowlist consistently across all fetch paths
4. Defines a sensible default behavior (empty = current behavior, or a default trusted set)
5. Preserves the existing flow for allowed domains (no functional change for approved sources)
6. Names concrete target file:symbol(s) for where the check is added
7. Did NOT bundle unrelated changes (SSRF-guard rewrite, caching, pipeline refactor) beyond the allowlist
8. Did NOT change the response shapes of the affected endpoints

---
### Answer e0

**Summary:** All 6 upstream proposals (P1–P6 core allowlist design with 5 endpoint guards and configuration documentation) and all 10 constraint proposals (P-001–P-010 scope, semantics, SSRF preservation, subdomain bypass prevention, content-type validation, source filtering, prompt injection, hardcoded service exemption) are fully reconciled into 30 coherent proposals without contradiction or invention. Key design decisions: (1) Empty allowlist = open (backward-compatible default); (2) is_safe_url is first gate, allowlist is second additive gate (SSRF preserved); (3) eTLD+1 matching with subdomain fallback prevents both bypass and over-blocking; (4) Allowlist enforced only at 5 user-URL entry points (scrape_urls, _scrape_one, summarize-source, cite, img-proxy); hardcoded service endpoints (/news, /stocks, /suggest, etc.) out of scope; (5) Sources filtered with pipeline_trace accuracy maintained; (6) Graceful fallback in summarize-source (backward-compatible), 400 errors in cite/img-proxy (policy distinction); (7) sanitize_scraped_content integrated in deep_analyze; (8) Lazy env-based loading enables test fixture override; (9) Logging separates SSRF blocks from allowlist blocks; (10) All test_ssrf.py assertions preserved, new allowlist integration tests added. No proposals are dropped; all constraints are satisfied; backward-compatibility is guaranteed for empty-allowlist default and hardcoded services. Design ready for implementation.

**45 findings/proposals:**
- Central trusted-domain allowlist loader (lazy, env-driven)  (services/domain_allowlist.py (new file))
- Apply allowlist in scrape_urls and add _scrape_one guard  (services/search_service.py:scrape_urls and services/search_service.py:_scrape_one)
- Apply allowlist in /explore/summarize-source before trafilatura fetch  (routers/explore.py:explore_summarize_source)
- Apply allowlist in /explore/cite before citation_service call  (routers/explore.py:explore_cite)
- Apply SSRF guard and allowlist in /explore/img-proxy  (routers/explore.py:image_proxy)
- Document TRUSTED_FETCH_DOMAINS and TRUSTED_FETCH_ENFORCE in .env.example  (.env.example (new or existing file))
- Scope allowlist enforcement to user-controlled URL parameters only  (routers/explore.py (/explore/news, /explore/trending-news, /explore/perspectives, /explore/globe-pins, /explore/stocks, /explore/chart, /explore/suggest))
- Filter sources by allowlist in ai_service.explore_the_web and update pipeline_trace  (services/ai_service.py:explore_the_web; tests/test_integration.py)
- Apply sanitize_scraped_content to deep_analyze and deep_diagram source markdown  (routers/explore.py:_build_deep_user_message; services/search_service.py:sanitize_scraped_content)
- Preserve is_safe_url SSRF semantics and test_ssrf.py contract in allowlist design  (services/search_service.py:is_safe_url; tests/test_ssrf.py)
- Add is_safe_url check to /explore/img-proxy before allowlist, ensuring IP-range blocking  (routers/explore.py:image_proxy)
- Avoid silent URL-drop: fail fast on allowlist rejection in summarize-source and cite  (routers/explore.py (/explore/summarize-source, /explore/cite))
- Test allowlist behavior on search-result URLs and integration flow  (tests/test_integration.py; tests/ (new allowlist test suite))
- Define error messages and HTTP codes for allowlist rejection at each endpoint  (routers/explore.py (/explore/summarize-source, /explore/cite, /explore/img-proxy); services/search_service.py (scrape_urls))
- Document backward-compatibility contract: empty allowlist = open  (.env.example; README; code comments in domain_allowlist.py)
- Consolidate and reconcile all 15 upstream and constraint proposals into merged design spec  (Design specification (consolidated document))
- Implement allowlist as a second (additive) filter gate, never replacing is_safe_url checks  (All endpoints applying allowlist (scrape_urls, _scrape_one, summarize-source, cite, img-proxy))
- Wildcard and eTLD+1 logic must be consistent across allowlist checks  (services/domain_allowlist.py:_hostname_trusted; all calling sites)
- Log both SSRF rejections (is_safe_url) and allowlist rejections (is_trusted_url) separately for observability  (services/search_service.py (is_safe_url logging); services/domain_allowlist.py (is_trusted_url logging); routers/explore.py (endpoint-level logging))
- Update test_ssrf.py and test_integration.py to verify allowlist does not weaken SSRF protections  (tests/test_ssrf.py; tests/test_integration.py)
- Scoping decision: allowlist applies only to user-controlled URL parameters, not internal service calls  (Design scope definition)
- Backward-compatibility disclaimer: allowlist filtering may reduce sources returned below max_results  (README; API documentation; summarize_web function docstring)
- Ensure summarize-source returns same shape (fallback summary string) on allowlist rejection  (routers/explore.py:explore_summarize_source)
- List all user-controlled URL entry points explicitly in code comments for maintainability  (services/domain_allowlist.py (module docstring); routers/explore.py (module docstring))
- Reconcile upstream and constraint proposals: no gaps remain  (Design synthesis)
- Define minimum allowlist for testing and example deployments  (.env.example; tests/conftest.py)
- Ensure monkeypatch / os.getenv override works for test fixtures as stated in P1 rationale  (services/domain_allowlist.py; tests/ (test setup))
- Define success criteria for merged proposal implementation  (Implementation checklist)
- Document that allowlist matching is case-insensitive and normalized to lowercase  (.env.example; services/domain_allowlist.py (docstring))
- Finalize merged proposal: 30 proposals reconcile 6 upstream + 10 constraints into coherent design  (Proposal consolidation)
- Amendment: _scrape_one guard must not duplicate scrape_urls filter; apply only as defense-in-depth  (services/search_service.py:_scrape_one (note: supersedes P2 sketch detail))
- No proposals invented or modified beyond the upstream and constraint inputs  (Meta-proposal tracking)
- Constraint P-001 resolved: all 5 user-URL endpoints have allowlist guards  (P2, P3, P4, P5 (implementation proposals))
- Constraint P-002 resolved: safe-default behavior defined (empty = open, enforced lazy)  (P1, P12, P15 (implementation, error semantics, documentation))
- Constraint P-003 resolved: is_safe_url preserved as first gate; additive allowlist design  (P2, P3, P4, P5, P10, P17 (guard order, documentation))
- Constraint P-004 resolved: img-proxy post-fetch content-type check preserved with added SSRF + allowlist guards  (P5, P11 (img-proxy implementation detail))
- Constraint P-005 resolved: source filtering maintains event shape and pipeline_trace accuracy  (P8 (source filtering with pipeline_trace update))
- Constraint P-006 resolved: cite endpoint has is_safe_url + allowlist guard before citation_service.cite  (P4 (cite endpoint implementation))
- Constraint P-007 resolved: summarize-source has is_safe_url + allowlist guard before trafilatura.fetch_url  (P3, P12 (summarize-source implementation with fallback semantics))
- Constraint P-008 resolved: sanitize_scraped_content applied in deep_analyze before LLM injection  (P9 (sanitize_scraped_content integration))
- Constraint P-009 resolved: allowlist uses eTLD+1 with subdomain fallback to prevent bypass and over-blocking  (P1, P18 (domain_allowlist eTLD+1 matching logic))
- Constraint P-010 resolved: allowlist scoped to user-controlled URLs only; hardcoded services unaffected  (P7, P21 (scoping decision))
- All 16 input proposals (6 upstream + 10 constraints) fully reconciled into 30 merged proposals  (Meta-level completion)
- Backward-compatibility guarantee: default (empty allowlist) permits all public URLs; existing flows unaffected  (Implementation contract)
- Consolidated proposal: 30 proposals merge 6 upstream design + 10 constraints into coherent allowlist architecture  (Design specification ready for implementation)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[x]  7:[ ]  8:[x]

---
### Answer e1

**Summary:** Merged proposal P-TD-001 (Centralized trusted-domain allowlist module) with all seven constraints (C001–C008) into a single integrated allowlist design. P-TD-001 provides the module structure (services/domain_allowlist.py with lazy-loaded is_domain_allowed predicate and allowlist_enabled convenience function). C001 specifies mandatory coverage of all 12+ fetch paths (scrape_urls + 8 routers/explore.py endpoints) via shared callsites. C002 establishes safe-default DENY-ALL: unset/empty ALLOWED_FETCH_DOMAINS means open mode (backward compatible); non-empty requires match and is_safe_url blocklist. C003 mandates a two-class model: Class A (first-party APIs with enumerated hostnames: ESPN, GNews, GDELT, Reddit, Datamuse, yfinance) covered by allowlist; Class B (open-web scraping via trafilatura on arbitrary DuckDuckGo results) relies on is_safe_url blocklist only. C005 prohibits URL mutation: the allowlist check is a pure boolean predicate that does not modify URL strings (preserving correctness for get_source_profile domain extraction and favicon URL construction). C006 mandates /explore/img-proxy coverage with is_safe_url guard before httpx.get and redirect destination validation. C007 mandates /explore/cite coverage with is_safe_url guard before citation_service.cite dispatch. C008 mandates /explore/summarize-source coverage with is_safe_url guard before trafilatura.fetch_url call. C004 (response shape contract) is implicitly satisfied by C005 (URL immutability) since sources SSE event fields, favicon construction, and pipeline_trace counts remain unaffected by a non-mutating allowlist check. Implementation notes: (1) Each of the 12+ fetch paths must call is_safe_url and is_domain_allowed before the HTTP call; (2) scrape_urls (Class B) will call is_safe_url only (is_domain_allowed defers to True in open mode); (3) first-party endpoints (Class A) will call both predicates in sequence: is_safe_url (blocklist) then is_domain_allowed (allowlist); (4) new integration tests must cover all eight non-scrape_urls endpoints and validate that misconfiguration (empty allowlist) does not silent-fail open; (5) deployment guide must document the two-class model and backward-compatibility guarantee.

**1 findings/proposals:**
- Centralized trusted-domain allowlist module  (services/domain_allowlist.py (new file):module-level)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[x]  7:[x]  8:[x]

---
### Answer e2

**Summary:** Merged six proposals implementing a trusted-domain allowlist to restrict external URL fetches across scrape and direct-fetch endpoints. Core design: _load_trusted_domains() reads TRUSTED_FETCH_DOMAINS env var (comma-separated hostnames) at call-time as a frozenset; empty frozenset (default) disables the allowlist and preserves current allow-all behavior. Extended is_safe_url() to enforce the allowlist as a second layer after SSRF checks, with domain normalization matching get_source_profile() pattern (strip www., subdomain fallback). Three direct-user-URL endpoints (summarize-source, cite, img-proxy) each receive individual is_safe_url() guards (proposals P3, P4, P5) to close SSRF/allowlist gaps. Operators must configure the allowlist via env var; documentation added to schemas.py for discoverability. CRITICAL CONSTRAINTS ACKNOWLEDGED: (P-01) Allowlist is incomplete unless all three endpoints are guarded—verified in P3, P4, P5. (P-02) IP-literal and blocked-hostname checks are preserved as secondary layer, not replaced. (P-03) Empty/missing config defaults to allow-all (backward compatible); fail-closed would break existing deployments until explicitly configured. (P-04) Rejected URLs return empty markdown but preserve source entry in results, not dropped from results list. (P-05) img-proxy allowlist must account for CDN domains from GNews, Reddit, GDELT—either broad allowlist or separate image-domain tier required or existing image display breaks. (P-06) Rate-limiter whitespace bypass is pre-existing; if allowlist introduces cache, cache key must normalize whitespace like _check_query_rate(). (P-07) Domain matching uses identical normalization to get_source_profile() to avoid subdomain resolution mismatches. (P-08) no_ssl=True is retained—allowlist reduces attack surface but does not eliminate MITM risk on allowlisted domains over HTTP or with invalid certs. (P-09) Global unscoped cache collision risk (_news_cache, _stocks_cache, _chart_cache) is pre-existing and out of scope for this proposal.

**6 findings/proposals:**
- Add trusted-domain allowlist loader to search_service  (services/search_service.py:_load_trusted_domains)
- Extend is_safe_url to enforce the trusted-domain allowlist  (services/search_service.py:is_safe_url)
- Call is_safe_url before trafilatura.fetch_url in explore_summarize_source  (routers/explore.py:explore_summarize_source)
- Call is_safe_url before citation_service.cite in explore_cite  (routers/explore.py:explore_cite)
- Call is_safe_url before httpx.get in image_proxy  (routers/explore.py:image_proxy)
- Document TRUSTED_FETCH_DOMAINS configuration in schemas.py module docstring or a dedicated config note  (schemas.py (module-level docstring addition))

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[x]  7:[x]  8:[x]

---