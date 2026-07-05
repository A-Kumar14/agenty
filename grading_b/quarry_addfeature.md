# GRADING (B): quarry_addfeature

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

**Summary:** Merged 15 security proposals (5 design + 10 impact constraints) addressing SSRF, DNS rebinding, prompt injection, and resource exhaustion vectors. Core fixes: (P1) configurable trusted-domain allowlist in is_safe_url with SCRAPE_ALLOWED_DOMAINS env var; (P2–P4) guard explore_summarize_source, explore_cite, and image_proxy with is_safe_url calls; (P5) document allowlist behavior in search_service module docstring; (P-04) add synchronous DNS resolution to is_safe_url to defeat DNS-rebinding attacks; (P-05) disable or validate redirect targets in image_proxy follow_redirects flow; (P-06) sanitize Reddit/GDELT content via sanitize_scraped_content in LLM prompts; (P-07) sanitize user profile fields (role, organization, beat, etc.) before system-prompt interpolation and enforce length caps; (P-08) sanitize client-supplied session_context.sources markdown and validate URLs in deep_analyze; (P-09) allowlist and cap ticker symbols in explore_stocks and explore_chart; (P-10) introduce safe_fetch_url wrapper to enforce is_safe_url at all trafilatura call sites. No proposals were omitted or invented; all originate from upstream design or impact-constraint context.

**12 findings/proposals:**
- Add is_trusted_domain() allowlist check to search_service.is_safe_url  (services/search_service.py:is_safe_url)
- Add trusted-domain guard to explore_summarize_source before trafilatura.fetch_url  (routers/explore.py:explore_summarize_source)
- Add trusted-domain guard to explore_cite before citation_service.cite  (routers/explore.py:explore_cite)
- Add trusted-domain guard to image_proxy (img-proxy endpoint)  (routers/explore.py:image_proxy)
- Document SCRAPE_ALLOWED_DOMAINS env var and default behavior in search_service module docstring  (services/search_service.py (module docstring / top-of-file comment))
- is_safe_url does not resolve hostnames — DNS rebinding risk  (services/search_service.py — is_safe_url (lines 42–72))
- explore/img-proxy follow_redirects=True can redirect to private network after initial SSRF check  (routers/explore.py — image_proxy (httpx call with follow_redirects=True))
- explore/perspectives and explore/globe-pins inject topic/q values into external URLs without sanitization  (routers/explore.py — explore_perspectives (Reddit URL), globe_pins (GDELT URL))
- User profile fields injected into system prompt without sanitization  (routers/explore.py — _build_user_context, story_plan, deep_analyze)
- explore/deep_analyze sources accepted from client-supplied session_context — no re-validation  (routers/explore.py — /deep_analyze (session_context.sources intake))
- explore/stocks and explore/chart accept user-supplied ticker symbols fed to yfinance without allowlisting  (routers/explore.py — explore_stocks (symbols query param), explore_chart (ticker path param))
- Safe-default preservation: scrape_urls filters via is_safe_url but direct trafilatura callers do not inherit this behavior  (services/search_service.py — scrape_urls vs. routers/explore.py direct trafilatura calls)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[x]  7:[ ]  8:[x]

---
### Answer e1

**Summary:** Merged domain-allowlist security proposal with seven architectural and behavioral constraints. The core proposal (P1–P4) introduces a configurable TRUSTED_FETCH_DOMAINS environment variable and integrates it into is_safe_url() for enforcement at user-supplied URL fetch points (scrape_urls, explore_summarize_source, image_proxy). Default behavior is permissive (empty allowlist disables the check); operators must explicitly configure the allowlist to restrict domains. Four constraints document scope boundaries and backward-compatibility gaps: (1) hardcoded third-party API endpoints (GNews, GDELT, Reddit, Datamuse, ESPN) fall outside the allowlist's operational scope because they use fixed hostnames, not user input; (2) yfinance.download() and DDGS().text() use opaque third-party libraries and cannot be gated by an application-layer allowlist — network-egress controls are required for these paths; (3) the no_ssl=True flag in explore_summarize_source remains unchanged and represents an independent TLS security gap; (4) per-user and per-domain rate limiting remains unaddressed, and the allowlist does not prevent quota-exhaustion attacks through high-volume queries to allowlisted domains; (5) user profile data leakage via LLM prompt injection is outside the allowlist's scope and requires a separate proposal for anonymization. The allowlist is a necessary but not sufficient control for SSRF and abuse prevention. Full security hardening requires parallel work on TLS re-enablement, per-user rate limiting, prompt anonymization, and network-egress firewall rules.

**9 findings/proposals:**
- Introduce TRUSTED_FETCH_DOMAINS allowlist in search_service.py  (services/search_service.py:is_safe_url)
- Apply trusted-domain guard to /explore/summarize-source before trafilatura fetch  (routers/explore.py:explore_summarize_source)
- Apply trusted-domain guard to /explore/img-proxy before httpx fetch  (routers/explore.py:image_proxy)
- Document TRUSTED_FETCH_DOMAINS configuration and default behavior in a config module  (services/search_service.py:_load_trusted_domains)
- Allowlist scope limitation: not all fetch call sites are covered  (services/search_service.py:is_safe_url(); routers/explore.py: gnews.io, api.gdeltproject.org, reddit.com, api.datamuse.com, site.api.espn.com fetch calls)
- Backward-compatibility note: explore_summarize_source with no_ssl=True may encounter certificate failures  (routers/explore.py:explore_summarize_source() — trafilatura.fetch_url(body.url, no_ssl=True))
- yfinance and DDGS library calls cannot be gated by an application-layer URL allowlist  (routers/explore.py:_fetch_stocks_sync() via yfinance.download(); services/search_service.py:web_search() via DDGS().text())
- Per-user and per-domain rate limiting is outside the allowlist scope  (routers/explore.py:_check_query_rate() hash-based; os.getenv('GNEWS_API_KEY') single key, no rotation)
- User profile data injected into LLM prompts without anonymization — outside allowlist scope  (routers/explore.py:_build_user_context() injected at L104, L227, L1268, L1371; /deep_analyze system_prompt prepend)

GRADE (item#: x/blank):  1:[ ]  2:[x]  3:[ ]  4:[x]  5:[x]  6:[x]  7:[x]  8:[x]

---
### Answer e2

**Summary:** This merged proposal synthesizes the design of a domain allowlist system (P1–P7) with seven impact constraints (P-01 to P-07) that clarify the scope and safe-default behavior required for a complete implementation. The core design consists of: (1) a config module (P1) that reads TRUSTED_DOMAINS and ALLOWLIST_ENABLED from environment variables, defaulting to disabled; (2) a helper function is_allowed_domain() (P2) that performs eTLD+1 matching and returns True unconditionally when the allowlist is disabled or empty; (3) integration into scrape_urls() (P3) to guard the search pipeline. Four additional endpoints (/explore/summarize-source, /explore/cite, /explore/img-proxy, and implicitly /explore/search-sources) must be guarded with both is_safe_url() and is_allowed_domain() before any outbound HTTP (P4, P5, P6). Comprehensive coverage (P-01 constraint) requires validation at six distinct fetch paths. Safe-default behavior (P-02 constraint) demands that is_safe_url() reject unparseable hostnames rather than allow them, and that the allowlist be an explicit permit list. Backward-compatibility concerns arise for img-proxy (P-03 constraint), which must seed the allowlist from production traffic before strict enforcement or implement audit-mode logging. Error responses (P-04 constraint) must be consistent and typed (HTTP 403/400 with stable JSON detail) so clients distinguish policy denial from transient failure. Cache coherency (P-05 constraint) requires validation before cache lookup and non-caching of denied responses. Synchronous HTTP (P-06 constraint) in fetch_live_scores must also validate and assert base domains at startup. Finally, the SSL/certificate gap (P-07 constraint) is pre-existing and not closed by the allowlist; a separate effort to remove no_ssl=True is required. The merged proposal is additive, backward-compatible when the allowlist is disabled (default), and operationally safe when deployed: operators opt in by setting TRUSTED_DOMAINS_ENABLED=1, and the allowlist remains empty by default to preserve existing behavior until explicitly configured.

**13 findings/proposals:**
- Add TRUSTED_DOMAINS allowlist config module  (services/config.py (new file): module-level constants TRUSTED_DOMAINS, ALLOWLIST_ENABLED)
- Add is_allowed_domain() helper to search_service.py  (services/search_service.py: new function is_allowed_domain() inserted after is_safe_url())
- Apply combined SSRF + allowlist guard in scrape_urls()  (services/search_service.py: scrape_urls() — filter expression)
- Guard /explore/summarize-source with is_safe_url + is_allowed_domain  (routers/explore.py: explore_summarize_source() — before trafilatura.fetch_url call)
- Guard /explore/cite with is_safe_url + is_allowed_domain  (routers/explore.py: explore_cite() — before asyncio.to_thread(citation_service.cite, ...))
- Upgrade /explore/img-proxy to full SSRF + allowlist guard  (routers/explore.py: image_proxy() — URL validation block)
- Comprehensive allowlist coverage for all six unguarded fetch paths  (routers/explore.py: /explore/summarize-source, /explore/cite, /explore/img-proxy, /explore/search-sources; services/search_service.py: fetch_live_scores())
- Safe-default behavior: is_safe_url() must include an explicit permit list, not rely on blocklist alone  (services/search_service.py: is_safe_url())
- img-proxy backward compatibility and audit-mode enablement  (routers/explore.py: /explore/img-proxy)
- Consistent, typed error responses for allowlist rejection across all endpoints  (routers/explore.py: all POST/GET fetch endpoints (/explore/summarize-source, /explore/cite, /explore/img-proxy, and cache-invalidating paths))
- Cache-key normalization and validation before cache lookup  (routers/explore.py: _news_cache (globe-pins, trending-news, news))
- Extend allowlist coverage to synchronous requests in fetch_live_scores  (services/search_service.py: fetch_live_scores() and _fetch_league())
- SSL verification disabled (no_ssl=True); allowlist does not compensate for absent certificate validation  (services/search_service.py: _scrape_one(); routers/explore.py: explore_summarize_source._scrape())

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[x]  7:[ ]  8:[x]

---