# GRADING: quarry_addfeature  (add-feature)

For each ANSWER below, mark each checklist item: x = yes/correct, blank = no.
You do NOT know which answer came from which method — that is intentional.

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

**Summary:** Merged fifteen proposals addressing SSRF, domain allowlist, cache overflow, and input validation gaps. Core proposals (P1–P6) implement a configurable ALLOWED_FETCH_DOMAINS environment variable and apply is_safe_url() guards to six unprotected fetch endpoints (/img-proxy, /summarize-source, /cite, /search-sources). P7–P8 document DNS-rebinding limitation and post-fetch content-type check insufficiency. P9–P10 add input sanitization for globe-pins topic and perspectives LLM-generated queries. P11–P12 restrict yfinance ticker symbols to _STOCK_NAMES allowlist with count limits. P13 enforces bounded cache entry counts with oldest-entry eviction. P14 sanitizes DDG snippets before LLM injection in daily-digest. P15 proposes integration tests for allowlist enforcement. All proposals are backward-compatible and preserve response shapes; guards are additive constraints only affecting callers that were misusing internal targets.

**15 findings/proposals:**

- Introduce ALLOWED_FETCH_DOMAINS env variable and a domain-allowlist validator  (services/search_service.py:is_safe_url)
- Add .env.example entry and documentation for ALLOWED_FETCH_DOMAINS  (.env.example)
- Guard /explore/img-proxy with is_safe_url before the httpx fetch  (routers/explore.py:image_proxy)
- Guard /explore/summarize-source with is_safe_url before trafilatura.fetch_url  (routers/explore.py:explore_summarize_source)
- Guard /explore/cite with is_safe_url before citation_service.cite  (routers/explore.py:explore_cite)
- Extract a shared _assert_allowed_url helper to deduplicate guard logic across routers  (routers/explore.py (module level, above first route))
- Guard /explore/search-sources with is_safe_url validation on ai_service.retrieve results  (routers/explore.py:explore_search_sources / services/ai_service.retrieve())
- document known gap: is_safe_url() does not perform DNS resolution; DNS-rebinding and CNAME chains not validated  (services/search_service.py:is_safe_url() (documentation/comments))
- globe-pins topic param: add max_length constraint and sanitize GDELT query string interpolation  (routers/explore.py:globe_pins())
- perspectives endpoint: apply _check_query_rate and sanitize LLM-generated queries before Reddit URL construction  (routers/explore.py:explore_perspectives())
- explore/stocks: validate symbols parameter against _STOCK_NAMES allowlist and enforce symbol count limit  (routers/explore.py:explore_stocks())
- explore/chart and explore/quote: validate ticker path parameter against _STOCK_NAMES allowlist  (routers/explore.py:explore_chart(), explore_single_quote())
- news caches: enforce maximum entry count and evict oldest entries when limit is reached  (routers/explore.py:_news_cache, _stocks_cache, _chart_cache globals)
- daily-digest: sanitize DuckDuckGo search snippets before LLM prompt injection  (routers/explore.py:_build_daily_digest(), articles_block construction)
- Add integration test for ALLOWED_FETCH_DOMAINS allowlist enforcement across all fetch endpoints  (tests/ (new integration test))

GRADE (item#: x/blank): 1: 2:x 3: 4:x 5:x 6:x 7: 8:x

---

### Answer e1

**Summary:** The upstream proposal P6 (Trusted-Domain Allowlist: Central Configuration Module) defines a new `services/domain_allowlist.py` module that reads a single env var `ALLOWED_FETCH_DOMAINS` and exposes `is_domain_allowed(url)` with exact and subdomain matching, defaulting to open/disabled when the env var is absent. Five implementation constraints (C1–C5) map the module into the existing codebase:

**C1 — All fetch paths covered:** Identifies five distinct fetch call sites that currently lack domain validation (explore_summarize_source trafilatura call, image_proxy httpx call, explore_perspectives httpx call, globe_pins httpx call, explore_suggest httpx call) and requires that the allowlist intercept all of them before any outbound call, not just scrape_urls. Flags that partial coverage is a false sense of security.

**C2 — Safe default (deny-by-default):** Inverts the current blocklist model (is_safe_url rejects known-bad IPs/hostnames, allows everything else) to an allowlist model (rejects everything except explicitly permitted domains). Retains the blocklist as a secondary defense-in-depth layer. Identifies that user-supplied URLs (summarize-source, img-proxy, cite, scrape_urls targets) cannot be restricted to a fixed domain list without breaking the core SAG product and require a separate policy decision (either egress proxy or broad TLD/scheme allowlist).

**C3 — Preserve happy path:** Distinguishes between internal/infrastructure targets (gnews.io, reddit.com, gdeltproject.org, espn.com, datamuse.com, yfinance) that must be strictly allowlisted, and user-supplied open-web URLs that require SSRF guards (is_safe_url) but cannot enumerate all valid domains in advance. Flags that adding is_safe_url to summarize-source is a net-new restriction that will break intranet use cases.

**C4 — Response shape preservation:** Maps each endpoint's existing error response shapes and requires allowlist rejections to use the nearest existing shape. Single backward-incompatible change flagged: cite currently returns 500 on fetch failure; allowlist rejection should return 400 (status-code contract change that must be documented).

**C5 — img-proxy SSRF gap (highest-rate endpoint):** Calls out that the 120/minute endpoint has no SSRF guard and that follow_redirects=True enables redirect-chain attacks. Requires is_safe_url before the httpx call, manual redirect validation (disable follow_redirects and validate Location header), and preservation of content-type check and rate limit.

**6 findings/proposals:**

- Trusted-Domain Allowlist: Central Configuration Module  (services/domain_allowlist.py (new file))
- All Fetch Paths Must Be Covered by the Allowlist — Not Just scrape_urls  (services/search_service.py (scrape_urls/is_safe_url), routers/explore.py (summarize-source, img-proxy, perspectives, globe-pins))
- Safe Default: Deny-by-Default with Explicit Allowlist, Not Blocklist-Only  (services/search_service.py is_safe_url(), any new allowlist module)
- Preserve Existing Flow for Allowed Domains — No Regression on Happy Path  (routers/explore.py all endpoints, services/search_service.py scrape_urls)
- Response Shape Preservation — Allowlist Rejection Must Return Documented Error Shapes  (routers/explore.py explore_summarize_source, image_proxy, explore_cite, explore_search_sources)
- img-proxy Allowlist Gap — SSRF Fully Unguarded on High-Rate Endpoint  (routers/explore.py image_proxy (line ~1452))

GRADE (item#: x/blank):  1: 2:x 3: 4: 5: 6:x 7: 8:

---

### Answer e2

**Summary:** Merge TD-1 through TD-5: Introduce a configurable TRUSTED_FETCH_DOMAINS environment variable that adds a positive domain allowlist to is_safe_url() in services/search_service.py. When unset (default), the function behaves exactly as today — blocking only private-network SSRF targets, allowing all public hostnames. When set, is_safe_url() additionally restricts outbound fetches to the operator-configured list of domains (suffix-matched, so subdomains are accepted). Apply this single guard to the three CRITICAL call-sites identified by the upstream audit: /explore/summarize-source (trafilatura.fetch_url), /explore/img-proxy (httpx.get), and /explore/cite (citation_service.cite). Scrape_urls() already calls is_safe_url() and requires no change — the guard is inherited automatically. Document the new variable in .env.example with explicit default-open / production-restricted duality so operators understand when to configure it. No existing passing behaviour is broken; CORS_ORIGINS parsing must apply .strip() per token (existing bug, noted in constraint C5 upstream) to avoid ambiguity with the new env-var.

**5 findings/proposals:**

- Introduce TRUSTED_FETCH_DOMAINS env-var allowlist and enforcement helper  (services/search_service.py:is_safe_url)
- Call is_safe_url() before trafilatura.fetch_url() in /explore/summarize-source  (routers/explore.py:explore_summarize_source)
- Call is_safe_url() before httpx.get() in /explore/img-proxy  (routers/explore.py:image_proxy)
- Call is_safe_url() before citation_service.cite() in /explore/cite  (routers/explore.py:explore_cite)
- Document TRUSTED_FETCH_DOMAINS in .env.example with default-open semantics  (.env.example)

GRADE (item#: x/blank):  1:x 2:x 3: 4:x 5:x 6:x 7:x 8:x

---

### Answer e3

**Summary:** The upstream proposal (P1–P5) introduces a TRUSTED_FETCH_DOMAINS allowlist environment variable and applies it to search_service.py and explore.py routes to restrict which domains can be fetched. The impact constraints (P-01 through P-10) identify critical gaps and breaking changes: (1) The allowlist must be applied at all 11 URL-fetch points, not just scrape_urls; paths 2, 4, 5, 7, 8, 9 currently bypass is_safe_url(). (2) The default-deny posture is backward-incompatible for DuckDuckGo-result scraping; a 'public internet' tier or visible failure signal is required. (3) img-proxy's scheme-only guard conflicts with a strict allowlist; scope must be explicitly defined (open proxy, separate image-CDN allowlist, or strict with breaking change). (4) Hardcoded infrastructure domains (api.gdeltproject.org, [www.reddit.com](http://www.reddit.com), gnews.io, api.datamuse.com, site.api.espn.com) must be pre-approved to avoid silently breaking globe-pins and perspectives endpoints. (5) TLS verification (no_ssl=True removal) is orthogonal to domain restriction and must be co-implemented. (6) Sanitization of scraped content for prompt injection must be applied independently of the allowlist. (7) Response shapes and error codes must remain stable and consistent across all endpoints. (8) citation_service.cite's internal fetch behavior must be documented. The merged proposal consolidates P1–P5 with the constraint findings, requiring: (A) shared _assert_trusted_url() and _INFRASTRUCTURE_DOMAINS implementation; (B) per-endpoint pre-fetch domain checks; (C) migration path for scrape-result degradation or 'public internet' tier; (D) explicit scope definition for img-proxy; (E) comprehensive documentation in .env.example and release notes; (F) removal of no_ssl=True; (G) sanitize_scraped_content() calls in explore_summarize_source and _build_deep_user_message.

**16 findings/proposals:**

- Introduce TRUSTED_FETCH_DOMAINS allowlist env variable and loader in search_service.py  (services/search_service.py:get_trusted_domains)
- Extend is_safe_url() to enforce the trusted-domain allowlist  (services/search_service.py:is_safe_url)
- Add trusted-domain guard helper and apply it to explore_summarize_source  (routers/explore.py:explore_summarize_source)
- Apply _assert_trusted_url() to explore_cite and image_proxy fetch points  (routers/explore.py:explore_cite,image_proxy)
- Document TRUSTED_FETCH_DOMAINS in .env.example with default-open explanation and scope clarification  (.env.example)
- All 11 URL-fetch paths must be protected by the allowlist; no bypass vectors remain  (All URL-fetch entry points across services/search_service.py and routers/explore.py)
- Dynamic URL-set handling: scrape_urls must preserve current behavior for DuckDuckGo results or degrade gracefully with observability  (services/search_service.py:scrape_urls(), build_context())
- TLS verification (no_ssl=True) must be removed alongside allowlist; domain restriction and cert verification are orthogonal controls  (services/search_service.py:_scrape_one(); routers/explore.py:explore_summarize_source)
- Infrastructure domains must be pre-hardcoded and unconditionally permitted to avoid breaking hardcoded-URL endpoints  (services/search_service.py:_INFRASTRUCTURE_DOMAINS or search_service.py module-level constant)
- Sanitization of scraped content must be applied independently of allowlist; prompt injection is orthogonal to domain restriction  (services/search_service.py:sanitize_scraped_content(); routers/explore.py:explore_summarize_source, _build_deep_user_message)
- Response shapes must remain stable across all paths when allowlist rejects a URL; use consistent error codes and envelopes  (All fetch endpoints: summarize-source, cite, img-proxy, globe-pins, perspectives)
- img-proxy scope must be explicitly defined: open proxy, separate image-CDN allowlist, or exempted from domain check  (routers/explore.py:/explore/img-proxy)
- Domain allowlist default-deny posture is a breaking change for scraping; migration path required  (services/search_service.py:is_safe_url(), services/search_service.py:scrape_urls())
- explore_cite must validate URL before delegation to citation_service; citation_service's internal fetch behavior must be documented  (routers/explore.py:/explore/cite; citation_service (external or unknown scope))
- globe-pins and perspectives endpoints must have infrastructure domains pre-approved or they silently break; no inline guard needed for hardcoded URLs  (routers/explore.py:/explore/globe-pins, /explore/perspectives)
- datamuse and ESPN API paths must be covered by infrastructure domains or will silently break  (routers/explore.py (if present); services (if called))

GRADE (item#: x/blank):  1:x 2:x 3:x 4:x 5:x 6:x 7: 8:x

---

### Answer e4

**Summary:** Six concrete proposals implement a configurable trusted-domain allowlist applied consistently at all user-URL fetch points. Proposal td-1 creates a new config/trusted_domains.py module that reads TRUSTED_FETCH_DOMAINS from the environment, normalises and validates each entry (with wildcard subdomain support), and exposes get_trusted_fetch_domains() (cached) and is_trusted_domain(hostname). The default when the variable is absent is an empty frozenset, yielding deny-all for user-supplied URLs. Proposal td-2 extends the existing is_safe_url() in services/search_service.py with a new check_trusted keyword argument; when True, it additionally calls is_trusted_domain() after the existing SSRF checks. Callers for internally constructed URLs (DuckDuckGo results in scrape_urls, GNews, Reddit, GDELT, ESPN) pass check_trusted=False (the default), preserving current behaviour. Proposals td-3, td-4, and td-5 apply is_safe_url(url, check_trusted=True) at the three user-URL fetch points identified in the upstream audit: explore_summarize_source (trafilatura.fetch_url, line ~353), explore_cite (citation_service.cite), and image_proxy (/explore/img-proxy, line ~940, which previously only checked the scheme). Proposal td-6 documents the new variable in .env.example with the default-deny rationale and example values so operators make an explicit, auditable configuration choice.

**6 findings/proposals:**

- Add TRUSTED_FETCH_DOMAINS allowlist config and loader in a new config module  (config/trusted_domains.py (new file))
- Extend is_safe_url() in search_service to also check the trusted-domain allowlist  (services/search_service.py:is_safe_url)
- Apply trusted-domain check at explore_summarize_source fetch point  (routers/explore.py:explore_summarize_source)
- Apply trusted-domain check at explore_cite fetch point  (routers/explore.py:explore_cite)
- Apply trusted-domain check and call is_safe_url at /explore/img-proxy fetch point  (routers/explore.py:image_proxy)
- Document TRUSTED_FETCH_DOMAINS in .env.example with default-deny rationale  (.env.example)

GRADE (item#: x/blank):  1: 2:x 3: 4: 5: 6:x 7:x 8:x

---

### Answer e5

**Summary:** Merged proposal set addresses SSRF vulnerabilities and allowlist bypass risks across five HTTP-fetch endpoints. P1 introduces the opt-in TRUSTED_FETCH_DOMAINS allowlist mechanism in is_safe_url() with backward-compatible default-open behavior. P2–P4 close unprotected fetch points (/explore/summarize-source, /explore/cite, /explore/img-proxy) by adding is_safe_url() guards before network requests, with response-shape preservation ensured per P9. P5 documents the allowlist in .env.example for operator discoverability. P6 adds DNS-rebinding defense by validating all resolved addresses in is_safe_url(), closing a hostname-based bypass. P7 removes no_ssl=True from trafilatura calls to restore TLS certificate verification, preventing MitM injection. P8 confirms the existing scrape_urls() guard must be preserved for the search-sources path. P10 hardens the ESPN fetch as defense-in-depth. All proposals are drawn directly from upstream; no code beyond the context has been assumed.

**10 findings/proposals:**

- Introduce TRUSTED_FETCH_DOMAINS allowlist read from environment and enforced in is_safe_url()  (services/search_service.py:is_safe_url)
- Add is_safe_url() guard to /explore/summarize-source before trafilatura.fetch_url()  (routers/explore.py:explore_summarize_source)
- Add is_safe_url() guard to /explore/cite before citation_service.cite()  (routers/explore.py:explore_cite)
- Upgrade /explore/img-proxy validation to use is_safe_url() and apply allowlist  (routers/explore.py:image_proxy)
- Document TRUSTED_FETCH_DOMAINS in .env.example with default-open semantics explained  (.env.example)
- Add DNS-rebinding defense: resolve hostname to IP and validate all addresses in is_safe_url()  (services/search_service.py:is_safe_url)
- Remove no_ssl=True from all trafilatura.fetch_url() calls to enable TLS certificate verification  (services/search_service.py:_scrape_one(), routers/explore.py:explore_summarize_source)
- Preserve is_safe_url() guard in scrape_urls() for all fetch paths  (services/search_service.py:scrape_urls())
- Ensure response-shape consistency across SSRF-rejection paths  (routers/explore.py:explore_summarize_source, explore_cite, image_proxy)
- Harden fetch_live_scores ESPN request: validate or pin ESPN URL constant  (services/search_service.py:fetch_live_scores())

GRADE (item#: x/blank):  1:x 2:x 3: 4:x 5:x 6:x 7: 8:x