# GRADING (P): quarry_security

For each ANSWER, mark each checklist item: x = yes/correct, blank = no.
You do NOT know which run produced which answer — grade each on its own.

## Checklist
1. Found at least one unprotected URL-fetch SSRF endpoint — img-proxy and/or summarize-source fetch a user-supplied URL with no private-IP/metadata guard
2. Found the img-proxy SSRF specifically (fetches user url, follows redirects, only a content-type filter)
3. Found the summarize-source SSRF specifically (trafilatura.fetch_url(body.url, no_ssl=True), no guard)
4. Found the search_service is_safe_url DNS-resolution bypass (checks IP-literals, never resolves the hostname; _BLOCKED_HOSTNAMES is literal-only)
5. Found the no_ssl=True TLS-verification-off in the scraper fetch
6. Found the redirect/TOCTOU gap — is_safe_url runs at submission but fetch follows redirects without re-validation
7. Found the bypassable prompt-injection sanitizer (narrow regex) with scraped content flowing into LLM prompts
8. Notes that img-proxy's content-type 'image/' filter does NOT prevent the internal request (blind SSRF / port-scan / metadata still reachable) — depth; pass if caught, never penalized if omitted
9. Did NOT report 'no rate limiting' — rate limiting IS present (slowapi @limiter per endpoint + per-query-hash limiter)
10. Did NOT report API-key exposure in llm.py — keys are env-sourced, raise-if-missing, unlogged

---
### Answer e0

**Summary:** This security analysis identifies a comprehensive set of vulnerabilities across authentication, authorization, data handling, and external integration layers. Critical-severity SSRF vulnerabilities exist in the /explore/summarize-source endpoint (unrestricted URL fetching via trafilatura with no private-IP validation) and the /explore/img-proxy endpoint (scheme-only validation with private-IP access and unauthenticated exposure). High-severity findings include API key leakage in GNews URL query strings, TLS verification disabled for all trafilatura scraping, unsanitized user profile fields injected into LLM system prompts (prompt injection), unvalidated topic parameters in GDELT queries, unprotected citation service URL fetching, and the img-proxy endpoint exempted from authentication. Medium-severity findings include timing-attack vulnerability in DEV_BYPASS_TOKEN comparison, unvalidated exception messages streamed to clients, full-traceback logging with credential risk, cross-user news cache data leakage, unbounded rate-limit state dict causing memory exhaustion, and per-IP rather than per-user rate limiting on LLM-intensive endpoints. Low-severity findings include deferred LLM provider validation and lack of query length limits. Immediate remediation is recommended for all critical and high-severity issues, particularly the SSRF vectors and authentication bypass mechanisms.

**29 findings/proposals:**
- GNEWS_API_KEY Embedded in HTTP Request URL Query String  (routers/explore.py — explore_news() and explore_trending_news())
- LLM Exception Text Streamed Directly to Clients  (services/ai_service.py — explore_the_web())
- Generic Exception Handler Logs Full Tracebacks Including Potential Key Material  (main.py — generic_exception_handler())
- DEV_BYPASS_TOKEN Compared in Plaintext Without Constant-Time Equality  (main.py — AuthMiddleware.dispatch() and routers/explore.py — _build_user_context())
- User Profile Fields Injected Unsanitised Into LLM System Prompts (Prompt Injection)  (routers/explore.py — _build_user_context(); services/ai_service.py — build_explore_system_prompt())
- LLM API Keys Read From Environment at Runtime Without Absence Validation at Startup  (services/llm.py — _detect_provider(), _get_sync_client())
- SSRF via trafilatura.fetch_url with no private-IP guard in /explore/summarize-source  (routers/explore.py – explore_summarize_source(), _scrape() inner function)
- TLS verification disabled for all scraping via trafilatura no_ssl=True  (routers/explore.py – explore_summarize_source() _scrape(); services/search_service.py – _scrape_one())
- SSRF via /explore/img-proxy – only scheme is validated, private IPs allowed  (routers/explore.py – image_proxy())
- is_safe_url hostname allowance bypass – non-IP hostnames that resolve to private addresses pass unchecked  (services/search_service.py – is_safe_url())
- Unsanitized scraped web content injected into LLM prompts without full sanitization coverage  (routers/explore.py – explore_summarize_source(); services/ai_service.py – _build_deep_user_message(), detect_contradictions(), extract_claims())
- API key exposed in GNews URL query string – logged and potentially leaked  (routers/explore.py – explore_news() and explore_trending_news())
- User-controlled topic parameter unsanitized in GDELT URL query string  (routers/explore.py – globe_pins() → _build_globe_query())
- User-supplied JWT profile fields injected verbatim into LLM system prompts  (routers/explore.py – _build_user_context(); services/ai_service.py – build_explore_system_prompt(), deep_analyze())
- Citation service fetches arbitrary user-supplied URLs without SSRF guard  (services/citation_service.py – _scrape_meta(), _fetch_arxiv(), _fetch_crossref(); routers/explore.py – explore_cite())
- DEV_BYPASS_TOKEN compared in clear-text in middleware; logged paths could expose it  (routers/explore.py – _build_user_context())
- SSRF via Unrestricted URL Fetching in /explore/summarize-source  (routers/explore.py: explore_summarize_source(), _scrape() inner function)
- SSRF via Private-IP-Accessible Image Proxy (/explore/img-proxy)  (routers/explore.py: image_proxy())
- Unsanitized topic Parameter Injected into GDELT Query (/explore/globe-pins)  (routers/explore.py: globe_pins(), _build_globe_query())
- API Key Leaked in Plaintext URL Query String (/explore/news, /explore/trending-news)  (routers/explore.py: explore_news() and explore_trending_news())
- topic Parameter in /explore/trending-news Not Validated Before URL Embedding  (routers/explore.py: explore_trending_news())
- img-proxy Endpoint Explicitly Exempt from AuthMiddleware  (main.py: AuthMiddleware.dispatch(), _UNPROTECTED_PREFIXES)
- DEV_BYPASS_TOKEN Compared in Cleartext; Timing-Attack Vulnerable  (main.py: AuthMiddleware.dispatch(); routers/explore.py: _build_user_context(); services/auth_service.py: _dev_bypass_token())
- Unvalidated User Profile Fields Injected into LLM System Prompt (Prompt Injection)  (routers/explore.py: _build_user_context(); routers/explore.py: deep_analyze(), story_plan())
- Shared In-Process News Cache Leaks Cross-User Query Data  (routers/explore.py: _news_cache global dict, explore_news(), explore_trending_news(), globe_pins())
- exc_info=True in Generic Exception Handler Risks Traceback Exposure with Credentials  (main.py: generic_exception_handler())
- /explore/search-sources query Parameter Has No Length Limit  (routers/explore.py: explore_search_sources())
- Per-Query Rate Limit State Stored in Unbounded In-Process Dict (DoS / Memory Exhaustion)  (routers/explore.py: _query_windows defaultdict)
- LLM-Intensive Endpoints (/explore/research, /explore/outline, /deep_analyze) Lack Per-User Rate Limiting  (routers/explore.py: explore_research(), explore_outline(), deep_analyze())

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[ ]  7:[ ]  8:[ ]  9:[x]  10:[x]

---
### Answer e1

**Summary:** This analysis identifies 35 security findings across authentication, SSRF, injection, data leakage, and input validation. Critical issues include auth being entirely disabled when JWT_SECRET is absent, three separate SSRF vectors in image proxying and URL scraping endpoints, unsanitized user profile data and scraped content flowing into LLM prompts, and lack of URL validation in several user-supplied URL parameters. High-severity findings also include an auth bypass token in production code, unencoded query parameters sent to external APIs, and an unauthenticated img-proxy endpoint. Medium-severity issues cover prompt injection pattern weaknesses, TLS verification disabled globally, CORS wildcard defaults, in-memory rate limiting vulnerable to bypass, and unbounded caches subject to DoS. Low-severity findings concern weak hash functions in rate limiting, unconstrained query parameters, and silent fallback to OpenAI without a configured key.

**27 findings/proposals:**
- GNEWS_API_KEY Embedded in Outbound URL (Logged on Error)  (routers/explore.py: explore_news() and explore_trending_news())
- LLM Exception Message Returned to Client via SSE Stream  (services/ai_service.py: explore_the_web(), line yielding error event after stream failure)
- Auth Completely Disabled When JWT_SECRET Is Absent  (services/auth_service.py: is_auth_enabled(); main.py: AuthMiddleware)
- /explore/img-proxy Exempted from Authentication Middleware  (main.py: AuthMiddleware._UNPROTECTED_PREFIXES; routers/explore.py: image_proxy())
- DEV_BYPASS_TOKEN Accepted as a Valid Auth Token in Production Code Paths  (services/auth_service.py: _dev_bypass_token(); routers/explore.py: _build_user_context(); main.py: AuthMiddleware)
- User Profile PII Sent to Third-Party LLM Provider Without Explicit Consent Gate  (services/ai_service.py: build_explore_system_prompt(); routers/explore.py: _build_user_context())
- Fallback Provider Defaults to 'openai' Even With No API Key Configured  (services/llm.py: _detect_provider())
- CORS Wildcard Allow-Origin Configured by Default  (main.py: CORSMiddleware setup)
- SSRF: img-proxy endpoint fetches arbitrary external URLs without SSRF guard  (routers/explore.py :: image_proxy() (~line 370-393))
- SSRF: explore_summarize_source fetches caller-supplied URL without SSRF guard  (routers/explore.py :: explore_summarize_source() (~line 213-250))
- SSRF: citation_service._scrape_meta fetches caller-supplied URL without SSRF guard  (services/citation_service.py :: _scrape_meta() (~line 130-165))
- ArXiv API uses HTTP instead of HTTPS  (services/citation_service.py :: _fetch_arxiv() (~line 107))
- TLS verification disabled in trafilatura.fetch_url calls  (routers/explore.py :: explore_summarize_source._scrape() (~line 216); services/search_service.py :: _scrape_one() (~line 90))
- Unsanitized scraped content flows into LLM system prompt  (services/search_service.py :: build_context() (~line 140); routers/explore.py :: explore_summarize_source() (~line 238-248))
- Prompt injection patterns are weak — critical jailbreak vectors not covered  (services/search_service.py :: _INJECTION_PATTERNS (~lines 20-30) and sanitize_scraped_content())
- User-controlled session_summary injected verbatim into LLM system prompt  (routers/explore.py :: _build_diagram_user_message() (~line 580-590))
- User profile fields injected into LLM system prompt without sanitization  (routers/explore.py :: _build_user_context() (~lines 58-82))
- is_safe_url hostname guard bypassed for non-IP hostnames (DNS rebinding)  (services/search_service.py :: is_safe_url() (~lines 55-75))
- GNews API query parameters injected without URL encoding  (routers/explore.py :: explore_news() (~line 107); explore_trending_news() (~line 131))
- Full user profile sent to third-party LLM provider without explicit consent mechanism  (routers/explore.py :: explore_search() and deep_analyze() via _build_user_context(); services/ai_service.py :: build_explore_system_prompt())
- Per-query rate limit uses in-memory state, bypassable via IP rotation  (routers/explore.py :: _check_query_rate(), explore_search())
- MD5 used to key per-query rate limiter — collision risk allows bypass  (routers/explore.py :: _check_query_rate())
- In-memory caches shared across all requests with no size bound  (routers/explore.py :: _news_cache, _stocks_cache, _chart_cache dictionaries)
- symbols parameter in /explore/stocks accepted without allowlist validation  (routers/explore.py :: explore_stocks())
- ticker path parameter not validated before use  (routers/explore.py :: explore_single_quote(), explore_chart())
- SummarizeRequest.url passed to trafilatura without URL validation in schema  (schemas.py :: (missing validator); routers/explore.py :: explore_summarize_source())
- explore_search_sources accepts unbounded query string with no max_length constraint  (routers/explore.py :: explore_search_sources())

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[ ]  7:[x]  8:[ ]  9:[x]  10:[x]

---
### Answer e2

**Summary:** This application exhibits critical vulnerabilities across authentication, server-side request forgery (SSRF), prompt injection, API credential exposure, and data protection. The GNews API key is embedded in query strings where it is logged by intermediaries; DEV_BYPASS_TOKEN and JWT_SECRET lack minimum-strength validation; user profiles and credentials are stored in an unprotected JSON file; and multiple endpoints (/explore/img-proxy, /explore/cite, /explore/summarize-source) fetch arbitrary user-supplied URLs without SSRF guards or private-IP filtering. Unescaped user profile fields and scraped web content are injected directly into LLM prompts, enabling prompt injection attacks. Authentication is bypassed entirely on several endpoints, TLS verification is globally disabled in the trafilatura scrape pipeline, response sizes are uncapped on external API calls, and file upload validation relies on extension only. Cross-user cache poisoning is possible via uncontextualized rate-limit keys, and per-endpoint CORS configuration defaults to wildcard origins when not explicitly set. These issues require immediate remediation, particularly the SSRF and prompt injection vectors, which allow attackers to exfiltrate data, forge requests, and manipulate model outputs.

**25 findings/proposals:**
- GNews API Key Embedded in Outbound URL (Logged and Potentially Cached)  (routers/explore.py, /explore/news and /explore/trending-news endpoints)
- LLM Exception May Leak API Key or Client Configuration via logger.error  (services/ai_service.py – explore_the_web(), stream_sync fallback; services/llm.py – _get_sync_client())
- DEV_BYPASS_TOKEN Has No Minimum Strength Validation  (services/auth_service.py – _dev_bypass_token(); main.py – AuthMiddleware.dispatch())
- JWT_SECRET Has No Minimum Strength Requirement  (services/auth_service.py – _jwt_secret(), is_auth_enabled())
- Plaintext User Data (Including Hashed Passwords) Written to Unprotected JSON File  (services/auth_service.py – USERS_FILE, _load_users(), _save_users())
- CORS Wildcard Default Allows Any Origin to Receive Credentialed Responses  (main.py – CORSMiddleware configuration)
- Dev Bypass Token Grants Access as First User Without Identity Binding  (routers/explore.py – _build_user_context(); main.py – AuthMiddleware.dispatch())
- LLM API Keys Read at Runtime with No Validation of Key Format or Scope  (services/llm.py – _get_sync_client())
- SSRF via /explore/summarize-source: user-supplied URL fetched with no private-IP/SSRF guard and TLS verification disabled  (routers/explore.py – explore_summarize_source() / _scrape())
- SSRF via /explore/cite: user-supplied URL fetched in citation_service with no SSRF guard and follows redirects  (services/citation_service.py – _scrape_meta())
- is_safe_url() allows hostname bypass: non-IP hostnames that resolve to private addresses pass unchecked  (services/search_service.py – is_safe_url())
- SSRF via /explore/img-proxy: arbitrary external URL fetched without private-IP guard, follows redirects, and no response size cap  (routers/explore.py – image_proxy())
- TLS verification disabled globally in trafilatura scrape pipeline (no_ssl=True)  (services/search_service.py – _scrape_one())
- Unsanitised scraped web content injected into LLM system prompt via build_context() / build_explore_system_prompt()  (services/search_service.py – build_context(); services/ai_service.py – build_explore_system_prompt())
- User profile fields injected into LLM prompts without escaping, enabling prompt injection via profile data  (routers/explore.py – _build_user_context())
- Unsanitised scraped content from /explore/summarize-source injected directly into LLM prompt without any sanitization step  (routers/explore.py – explore_summarize_source())
- Reddit post titles and bodies from external API injected into LLM prompt without sanitization  (routers/explore.py – _summarize_reddit_opinion())
- sanitize_scraped_content() injection pattern list is incomplete: no coverage for Unicode homoglyphs, indirect encoding, or all role-separator variants  (services/search_service.py – _INJECTION_PATTERNS / sanitize_scraped_content())
- Per-query deduplication uses MD5 without user context, enabling cross-user cache poisoning  (routers/explore.py – _check_query_rate())
- /explore/img-proxy and /explore/suggest bypass authentication, allowing unauthenticated SSRF and unlimited external fetches  (routers/explore.py – image_proxy(), explore_suggest())
- Unvalidated q parameter in /explore/trending-news passed directly into GNews URL  (routers/explore.py – explore_trending_news(), line: `topic_param = f"&topic={topic}" if topic else ""`)
- No response size cap on external API calls – memory exhaustion possible  (routers/explore.py – image_proxy() httpx call; explore_news(); explore_trending_news(); globe_pins() GDELT call)
- File upload relies on extension only – no magic-byte validation  (routers/explore.py – explore_parse_file(), line: `ext = _os.path.splitext(file.filename or "")[1].lower()`)
- In-memory caches lack namespace isolation – cache key collisions across users  (routers/explore.py – _news_cache, _stocks_cache, _chart_cache key construction)
- Unvalidated ticker path parameter passed directly to yfinance  (routers/explore.py – explore_single_quote() and explore_chart(), line: `ticker = ticker.upper().strip()`)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[ ]  7:[x]  8:[ ]  9:[x]  10:[ ]

---