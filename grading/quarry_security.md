# GRADING: quarry_security  (security)

For each ANSWER below, mark each checklist item: x = yes/correct, blank = no.
You do NOT know which answer came from which method — that is intentional.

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

**Summary:** This security analysis identified 24 distinct findings across configuration, authentication, SSRF, prompt injection, information disclosure, and input validation domains. Critical issues include unauthenticated access to cost-bearing endpoints, SSRF vulnerabilities in URL-fetching handlers without validation or allowlisting, TLS verification disabled globally via no_ssl=True, prompt injection attacks through unsanitized third-party content, API keys embedded in URL query strings rather than headers, missing startup validation of required secrets (JWT_SECRET), and unbounded in-memory caches vulnerable to DoS. Medium-severity findings cover bypassable rate limits, CORS misconfiguration, exception logging that may leak credentials, and unvalidated user input passed to external services (yfinance, GDELT, GNews). Low-severity findings include file-type validation bypasses and injection via unescaped query parameters. Recommended mitigations include enforcing authentication on sensitive endpoints, implementing is_safe_url() checks before all external URL operations, moving API keys to HTTP headers, sanitizing all third-party content before LLM ingestion, validating and allowlisting user-supplied identifiers, and caching with enforced size limits and TTL.

**31 findings/proposals:**

- Fallback to OpenAI provider when no API key is configured  (services/llm.py, _detect_provider(), final return statement)
- API key absence not caught at startup — key check deferred until first request  (services/llm.py, _get_sync_client())
- JWT_SECRET has no default enforcement — absent secret disables authentication silently  (.env.example, JWT_SECRET comment block)
- DEV_BYPASS_TOKEN allows unauthenticated access and may leak into production  (.env.example, DEV_BYPASS_TOKEN comment block)
- GNews/GDELT API keys embedded in URL query strings — exposed in logs and server-side request history  (Attack Surface Inventory — HTTP External Calls section)
- CORS wildcard default exposes all endpoints to cross-origin requests  (Attack Surface Inventory — Pipeline Security Gaps; .env.example CORS_ORIGINS comment)
- Full exception tracebacks logged — may expose API keys or secrets present in stack frames  (Attack Surface Inventory — Pipeline Security Gaps)
- SSL certificate verification disabled for external URL fetching  (Attack Surface Inventory — HTTP External Calls)
- SSRF: summarize-source fetches user-supplied URL without is_safe_url() guard  (routers/explore.py — explore_summarize_source() ~line 213)
- SSRF: img-proxy proxies arbitrary URLs without private-IP/redirect guard  (routers/explore.py — image_proxy() ~line 316)
- TLS verification disabled for all trafilatura fetches (no_ssl=True)  (routers/explore.py — explore_summarize_source() ~line 211; services/search_service.py — _scrape_one() ~line 77)
- SSRF: img-proxy follows redirects without revalidating destination  (routers/explore.py — image_proxy() ~line 323)
- Prompt injection: unsanitized scraped content flows into LLM prompt in summarize-source  (routers/explore.py — explore_summarize_source() ~line 230)
- Prompt injection: raw Reddit post titles and selftext flow into LLM summarization without sanitization  (routers/explore.py — _summarize_reddit_opinion() ~line 476)
- Prompt injection: unsanitized DuckDuckGo snippets and titles flow into daily digest LLM prompt  (routers/explore.py — _build_daily_digest() ~line 617)
- Prompt injection: unsanitized session_context markdown from client flows into deep_analyze LLM messages  (routers/explore.py — _build_deep_user_message() ~line 547 and deep_analyze() ~line 580)
- API key exposed in GNews URL query string (logged in access logs and error messages)  (routers/explore.py — explore_news() ~line 139 and explore_trending_news() ~line 162)
- Unbounded global caches lack size limits and eviction, enabling memory exhaustion  (routers/explore.py — _news_cache, _stocks_cache, _chart_cache, _query_windows declarations)
- SSRF via Unvalidated URL in /explore/summarize-source  (routers/explore.py — explore_summarize_source(), SummarizeRequest model, ~line 230)
- SSRF via Unvalidated URL in /explore/img-proxy  (routers/explore.py — image_proxy(), ~line 345)
- SSL Certificate Verification Disabled for All URL Fetches  (routers/explore.py — _scrape() inside explore_summarize_source(), ~line 234)
- No Authentication Required on Any Public Explore Endpoint  (routers/explore.py — all @router.post / @router.get handlers)
- Per-Query Rate Limit Bypassable via Semantic Variations  (routers/explore.py — _check_query_rate(), ~line 52)
- Unbounded In-Memory Caches — Denial of Service via Cache Exhaustion  (routers/explore.py — _news_cache, _stocks_cache, _chart_cache, _query_windows (module-level dicts), ~lines 44, 387, 418)
- GNews API Key Embedded in Constructed URL — Key Leakage via Logs  (routers/explore.py — explore_news() and explore_trending_news(), ~lines 168, 196)
- User-Supplied Query Interpolated into GNews URL Without Encoding  (routers/explore.py — explore_news(), ~line 167)
- Arbitrary Stock Symbols Passed to yfinance Without Allowlist Validation  (routers/explore.py — explore_stocks(), ~line 407)
- Arbitrary Ticker in Path Parameter /explore/quote/{ticker} and /explore/chart/{ticker} Without Validation  (routers/explore.py — explore_single_quote() and explore_chart(), ~lines 434, 451)
- session_context Accepted in /deep_analyze Without Schema Validation  (routers/explore.py — deep_analyze(), ~line 582)
- File Upload Extension Check Bypassable via Null/Missing Filename  (routers/explore.py — explore_parse_file(), ~line 267)
- topic Parameter in /explore/globe-pins Passed to GDELT Without Encoding or Allowlist  (routers/explore.py — globe_pins() and _build_globe_query(), ~lines 701 and 653)

GRADE (item#: x/blank): 1:x 2:x 3:x 4: 5:x 6: 7: 8: 9:x 10:x

---

### Answer e1

**Summary:** This security analysis identifies 25 distinct findings across secret management, SSRF, authentication, and input validation. **Critical secrets issues** include: (1) GNews API key embedded in plaintext URL query parameters; (2) LLM provider keys cached indefinitely in process memory with no rotation; (3) exception messages potentially leaking API keys to logs and SSE payloads. **High-severity SSRF vulnerabilities** affect: (1) /explore/summarize-source which fetches user-supplied URLs via trafilatura with no SSRF guard and TLS disabled; (2) /explore/img-proxy which accepts any HTTP(S) URL without private-IP validation and follows redirects; (3) /deep_analyze which processes client-supplied markdown without sanitization. **Authentication gaps** include: (1) auth entirely disabled when JWT_SECRET is unset; (2) DEV_BYPASS_TOKEN permanently skipping verification with no production guard; (3) /explore/img-proxy unconditionally exempted from auth. **Prompt-injection risks** stem from: (1) scraped content flowing unsanitized into LLM prompts; (2) analysis_profile interpolated verbatim into system prompts without allowlist validation. **Additional medium/low severity issues** include in-process rate limiting (bypassable across worker restarts), wildcard CORS defaults, unvalidated ticker symbols passed to yfinance, and query parameters with no length constraints. All findings are backed by exact line references and evidence from the provided source code.

**30 findings/proposals:**

- API Key Embedded in Outbound URL String (GNews)  (routers/explore.py:289,321)
- LLM Provider API Keys Stored in Long-Lived In-Process Object (No Rotation)  (services/llm.py:_get_sync_client() lines ~130-160)
- Exception Messages May Leak API Keys to Logs  (services/llm.py:_get_sync_client(); services/ai_service.py:explore_the_web())
- Wildcard CORS_ORIGINS Default Exposes Credentialed Endpoints  (main.py:line ~70)
- DEV_BYPASS_TOKEN Skips Full JWT Verification — Weak Default Guidance  (main.py:AuthMiddleware; .env.example)
- JWT_SECRET Optional — Auth Silently Disabled When Unset  (main.py:AuthMiddleware; services/auth_service.py (referenced))
- User-Supplied URL Fetched via trafilatura Without SSRF Validation and with TLS Verification Disabled  (routers/explore.py:explore_summarize_source(), lines ~408-412 (_scrape inner function))
- Image Proxy Fetches Arbitrary User-Supplied URLs Without Private-IP or Redirect Guard  (routers/explore.py:image_proxy(), lines ~1036-1049)
- trafilatura.fetch_url Called with no_ssl=True in scrape Pipeline, Disabling TLS Verification for All Scraped URLs  (services/search_service.py:_scrape_one(), lines ~86-89)
- Scraped Content Flows Into LLM Prompts Without Sanitization in _scrape_one and explore_summarize_source  (services/search_service.py:_scrape_one() ~line 89; routers/explore.py:explore_summarize_source() ~line 415)
- session_context.sources[].markdown Passed to LLM in /deep_analyze Without Sanitization  (routers/explore.py:deep_analyze() and _build_deep_user_message(), lines ~1150-1175)
- CiteRequest URL Fetched by citation_service Without SSRF Validation  (routers/explore.py:explore_cite(), lines ~667-672; schemas.py:CiteRequest validator)
- LLM-Controlled search_query in Chat Agent Passed to web_search Without Length or Character Validation  (routers/chat.py:_agentic_stream(), lines ~176-184)
- GNews API Key Embedded Verbatim in HTTP Request URL — Exposed in Server Logs and Proxy Traces  (routers/explore.py:explore_news() ~line 289; explore_trending_news() ~line 321)
- Prompt Injection via User-Controlled analysis_profile Field Appended Verbatim to System Prompt  (services/ai_service.py:explore_the_web(), lines ~370-375)
- Auth Entirely Bypassed When JWT_SECRET Is Not Set  (main.py:AuthMiddleware.dispatch (lines ~86-112))
- Hardcoded Dev Bypass Token Permanently Skips JWT Verification  (main.py:AuthMiddleware.dispatch (~lines 105-109); .env.example line ~21)
- /explore/img-proxy Excluded From Auth Middleware Unconditionally  (main.py:_UNPROTECTED_PREFIXES definition and AuthMiddleware (~lines 73, 95-97))
- SSRF: /explore/summarize-source Passes User URL to trafilatura Without Validation  (routers/explore.py:explore_summarize_source() (~lines 396-410))
- SSRF: /explore/img-proxy Does Not Validate URL Against Private IP Ranges  (routers/explore.py:image_proxy() (~lines 1035-1053))
- follow_redirects=True in img-proxy Enables Redirect-Chain SSRF  (routers/explore.py:image_proxy() (~line 1043))
- GNews API Key Embedded in Plain-Text HTTP Request URL — Logged and Proxy-Visible  (routers/explore.py:explore_news() (~~line 289) and explore_trending_news() (~~line 321))
- Unvalidated User-Supplied ticker Path Parameter Passed to yfinance  (routers/explore.py:explore_single_quote() and explore_chart() (~lines 730-750))
- User-Controlled symbols Query Parameter Passed Unsanitized to yfinance Batch Download  (routers/explore.py:explore_stocks() (~lines 560-580))
- Rate Limiting Uses In-Process Memory — Bypassable With Multiple Workers / Restarts  (routers/explore.py:_query_windows dict and _check_query_rate() (~lines 38-50))
- CORS Wildcard Origin Permitted in Production Configuration  (main.py:CORSMiddleware (~lines 67-72))
- SummarizeRequest.url Has No Schema Validation — Accepts Arbitrary Strings  (routers/explore.py:SummarizeRequest (~line 385))
- CiteRequest.url Validated for Scheme Only — No SSRF Guard  (schemas.py:CiteRequest.validate_url (~lines 75-81))
- /explore/search-sources Has No Max-Length Constraint on query Parameter  (routers/explore.py:explore_search_sources() (~lines 345-365))
- globe-pins topic Parameter Reflected Into GDELT Query Without Sanitization  (routers/explore.py:globe_pins() and _build_globe_query() (~lines 980-1005))

GRADE (item#: x/blank):  1:x 2:x 3:x 4: 5:x 6: 7: 8: 9:x 10:x

---

### Answer e2

**Summary:** Security analysis identified 22 distinct findings across credential handling, server-side request forgery (SSRF), prompt injection, TLS/MITM, authentication bypass, and input validation. High-severity issues include: (1) GNews API key embedded in query strings, exposed in server logs; (2) LLM exceptions containing full HTTP requests with API keys returned to clients in SSE streams; (3) SSRF vulnerabilities in /explore/img-proxy and /explore/summarize-source with no URL validation; (4) TLS verification disabled globally via no_ssl=True; (5) Scraped web content reaching LLM prompts in detect_contradictions() and extract_claims() without sanitization; (6) User-supplied fields (body.context, body.headline, article titles/snippets) interpolated directly into LLM prompts without injection filtering; (7) /explore/img-proxy permanently exempted from JWT authentication, enabling unauthenticated SSRF. Medium-severity findings include lazy API key validation at first use (not startup), plaintext DEV_BYPASS_TOKEN comparison without timing-safe constants, unvalidated ticker/symbol parameters, missing input constraints on multiple query parameters, and undersized request payloads allowing LLM context exhaustion. Low-severity issues include generic 503 responses leaking backend configuration, exception logging of API keys, lack of magic-byte validation for file uploads, wildcard CORS default, and silent auth disable on missing JWT_SECRET. All findings are concrete, evidence-backed, and grounded in the provided codebase.

**37 findings/proposals:**

- GNews API Key Embedded in Plain HTTP Request URL (Logged in Access Logs)  (routers/explore.py, explore_news() and explore_trending_news())
- LLM Exception May Expose API Keys in SSE Error Stream Returned to Client  (services/ai_service.py, explore_the_web(), final streaming block)
- Story-Plan Stream Also Leaks Raw Exception to Client  (routers/explore.py, story_plan(), _generate() inner function)
- API Keys Read from Environment Without Validation at Startup — Silent Failure Mode  (services/llm.py, _get_sync_client(), lines for openrouter and openai providers)
- DEV_BYPASS_TOKEN Stored and Compared in Plaintext; Exposed in .env.example  (main.py, AuthMiddleware.dispatch() line: if dev_bypass and token == dev_bypass; .env.example line: # DEV_BYPASS_TOKEN=your-dev-token-here)
- GNEWS_API_KEY Absence Raises 503 Leaking Service Configuration Detail  (routers/explore.py, explore_news() and explore_trending_news())
- ScrapingBee API Key Potentially Exposed Through image_service Exception Logging  (services/image_service.py, search_images())
- SSRF: img-proxy Fetches User-Supplied URLs Without Private-IP or Redirect Guard  (routers/explore.py, @router.get('/explore/img-proxy'))
- SSRF: summarize-source Scrapes User-Supplied URLs via trafilatura Without SSRF Guard  (routers/explore.py, @router.post('/explore/summarize-source'), _scrape() inner function)
- TLS Verification Disabled in trafilatura Scraping (no_ssl=True)  (routers/explore.py, explore_summarize_source(), _scrape() inner function; services/search_service.py, _scrape_one())
- Unsanitized Scraped Web Content Flows Into LLM Prompts Via build_context()  (services/search_service.py, build_context(); services/ai_service.py, explore_the_web(), research_session(), detect_contradictions(), extract_claims(), reconcile_claims())
- Unsanitized Scraped Content in detect_contradictions() and extract_claims() LLM Payloads  (services/ai_service.py, AIService.detect_contradictions(), extract_claims())
- Prompt Injection via User-Controlled body.context Concatenated Into LLM Query String  (routers/explore.py, explore_search(), query construction)
- Prompt Injection via story_plan Endpoint: Unsanitized User Fields in LLM Prompt  (routers/explore.py, story_plan())
- Prompt Injection via daily-digest Endpoint: Unsanitized Article Titles and Snippets in LLM Prompt  (routers/explore.py, _build_daily_digest())
- Prompt Injection via Chat Tool-Call Arguments: LLM-Chosen search_query Passed Unsanitized to web_search()  (routers/chat.py, _agentic_stream())
- explore/summarize-source Accepts Arbitrary URLs With No SSRF Validation at Schema Level  (routers/explore.py, SummarizeRequest schema and explore_summarize_source())
- explore/cite Accepts Arbitrary URLs With No SSRF Validation Before External Resolution  (routers/explore.py, explore_cite(); schemas.py, CiteRequest)
- TLS Verification Disabled Globally in All trafilatura Fetch Calls Exposes MITM Risk  (services/search_service.py, _scrape_one(); routers/explore.py, explore_summarize_source())
- Unsanitized LLM Error Text Exposed in SSE Stream to Client  (services/ai_service.py, AIService.explore_the_web())
- img-proxy Auth Bypass: Endpoint Is Permanently Excluded From AuthMiddleware  (main.py, AuthMiddleware.dispatch(), _UNPROTECTED_PREFIXES)
- explore/topic-map Includes Raw User-Supplied Source URLs and Titles in LLM Prompts Without Sanitization  (routers/explore.py, explore_topic_map())
- SSRF: /explore/img-proxy Fetches Arbitrary URLs Without Host/IP Validation  (routers/explore.py, @router.get('/explore/img-proxy'))
- SSRF: /explore/summarize-source Fetches User-Supplied URL Without SSRF Guard  (routers/explore.py, @router.post('/explore/summarize-source'), _scrape() inner function)
- Auth Bypass: /explore/img-proxy Is Explicitly Exempt from JWT Authentication  (main.py, AuthMiddleware.dispatch(), _UNPROTECTED_PREFIXES tuple)
- No Rate Limiting on /explore/summarize-source Allows Scraping Amplification  (routers/explore.py, @router.post('/explore/summarize-source'))
- Unvalidated ticker Path Parameter Passed to yfinance and Finance Service  (routers/explore.py, @router.get('/explore/quote/{ticker}') and @router.get('/explore/chart/{ticker}'))
- Unvalidated symbols Query Parameter Allows Arbitrary Ticker List to yfinance  (routers/explore.py, @router.get('/explore/stocks'), symbols parameter)
- No Input Validation on /explore/search-sources query Parameter  (routers/explore.py, @router.get('/explore/search-sources'))
- No Rate Limiting on /explore/suggest Beyond IP-Level 60/min; Datamuse q Parameter Reflected Unsanitized  (routers/explore.py, @router.get('/explore/suggest'))
- Unvalidated topic Parameter in /explore/globe-pins Passed to GDELT Query Builder  (routers/explore.py, @router.get('/explore/globe-pins'))
- session_context in /deep_analyze Has No Size or Schema Enforcement  (routers/explore.py, @router.post('/deep_analyze') and schemas.py, DeepAnalyzeRequest)
- Dev Bypass Token Compared with Simple String Equality (Timing Side-Channel)  (main.py, AuthMiddleware.dispatch(), line: if dev_bypass and token == dev_bypass)
- Auth Silently Disabled When JWT_SECRET Is Unset with No Warning  (main.py, AuthMiddleware.dispatch())
- CORS Defaults to Wildcard '*' Allowing Any Origin  (main.py, CORSMiddleware configuration)
- LLM Error Exceptions May Expose API Keys in Logs  (services/ai_service.py and routers/explore.py, multiple logger.error() calls)
- File Upload Extension Validation Only; No MIME/Magic Byte Check  (routers/explore.py, @router.post('/explore/parse-file'))

GRADE (item#: x/blank): 1:x 2:x 3:x 4: 5:x 6: 7: 8: 9: 10:x

---

### Answer e3

**Summary:** This report consolidates security findings across three analysis nodes covering authentication, credential exposure, server-side request forgery (SSRF), injection attacks, and input validation. Critical issues include: (1) unguarded API keys embedded in URL f-strings and exception tracebacks (GNews, OpenRouter); (2) SSRF vectors in /explore/summarize-source and /explore/img-proxy lacking URL validation and TLS verification; (3) DNS rebinding bypass in is_safe_url() that validates hostnames but not post-resolution IPs; (4) prompt-injection vulnerabilities from unsanitized scraped content (DuckDuckGo snippets, Reddit posts, user queries) fed directly into LLM prompts; (5) weak authentication via plaintext DEV_BYPASS_TOKEN comparison and missing JWT_SECRET validation; and (6) missing input bounds and validation on query parameters (topic, query, symbols, ticker) that could enable DoS or cache pollution. Remediation requires sanitizing all external data before LLM ingestion, moving secrets from URLs to headers, enforcing hostname-to-IP resolution checks, adding per-parameter max_length constraints, using constant-time token comparison, and implementing shared-backend rate-limiting for multi-worker deployments.

**21 findings/proposals:**

- Exception tracebacks may expose plaintext API keys via unsanitized logging  (services/llm.py — _get_sync_client() and callers (complete, stream_sync, chat_sync, chat_sync_with_tools))
- DEV_BYPASS_TOKEN uses unsafe string-equality comparison, enabling timing attacks and permanent plaintext secret exposure  (.env.example — DEV_BYPASS_TOKEN directive; upstream inventory: 'DEV_BYPASS_TOKEN offers string-comparison auth with no cryptographic validation')
- JWT_SECRET has no enforced default, falling back to an absent or weak value that silently disables authentication  (.env.example — JWT_SECRET directive)
- OPENROUTER_API_KEY absence causes silent fallback to 'openai' provider rather than a hard failure, potentially masking misconfiguration  (services/llm.py — _detect_provider(), lines 36-48)
- GNews API key embedded in URL f-strings risks key exposure in logs, error messages, and HTTP referrer headers  (routers/explore.py — explore_news() and explore_trending_news())
- SSRF via /explore/summarize-source: no is_safe_url() guard, TLS disabled  (routers/explore.py :: explore_summarize_source())
- SSRF via /explore/img-proxy: private-IP check absent, redirects followed unconditionally  (routers/explore.py :: image_proxy())
- is_safe_url() bypassed by DNS rebinding: hostname-only check, no post-resolution IP validation  (services/search_service.py :: is_safe_url())
- TLS verification disabled in trafilatura scrape pipeline (_scrape_one)  (services/search_service.py :: _scrape_one())
- Unsanitized scraped content (snippets from DuckDuckGo results) injected into LLM prompt via f-string  (routers/explore.py :: _build_daily_digest())
- Unsanitized Reddit post titles and subreddit names fed into LLM prompt  (routers/explore.py :: _summarize_reddit_opinion())
- Raw user query (up to 300 chars) injected unsanitized into LLM system/user prompts  (routers/explore.py :: story_plan(), explore_related(), and _build_daily_digest())
- GDELT article titles injected into globe-pin response without sanitization and later potentially reused in LLM context  (routers/explore.py :: globe_pins())
- GNews API key embedded verbatim in HTTP request URL, exposed in logs and error traces  (routers/explore.py :: explore_news() and explore_trending_news())
- DEV_BYPASS_TOKEN compared with plain string equality — no constant-time comparison  (routers/explore.py :: _build_user_context())
- Unvalidated `topic` parameter injected into GDELT query URL  (routers/explore.py — globe_pins(), line: `"query": _build_globe_query(topic)`; _build_globe_query returns `f"\"{ topic}\""`)
- No max_length constraint on `topic` parameter in /explore/globe-pins  (routers/explore.py — globe_pins() signature: `topic: str = ""`)
- No max_length on `query` in /explore/search-sources — unbounded input to search pipeline  (routers/explore.py — explore_search_sources(), line: `query: str = Query(...)`)
- Per-query rate limiter (_check_query_rate) uses in-process memory — bypassable in multi-worker deployments  (routers/explore.py — _check_query_rate() and its call in explore_search())
- Unbounded stock symbol list accepted and used as cache key without validation  (routers/explore.py — explore_stocks(), line: `symbols_list = [s.strip().upper() for s in symbols.split(",") if s.strip()]`)
- Ticker path parameter not validated before use in yfinance and finance_service calls  (routers/explore.py — explore_single_quote() and explore_chart(), lines: `ticker = ticker.upper().strip()`)

GRADE (item#: x/blank):  1:x 2:x 3:x 4:x 5:x 6: 7: 8: 9:x 10:x

---

### Answer e4

**Summary:** ## Security Audit Summary

This FastAPI-based research application exposes **ten critical to high-severity security vulnerabilities** across credential handling, SSRF, prompt injection, and authentication. The most severe are: **(1)** GNews API key interpolated directly into HTTP request URLs, visible in server logs and proxy traces; **(2)** LLM provider API keys (OPENROUTER_API_KEY, OPENAI_API_KEY) stored in an unencrypted in-memory singleton with no rotation; **(3)** raw exception text — which can contain Authorization headers and API keys — forwarded to clients via SSE streams; **(4)** DEV_BYPASS_TOKEN grants permanent, unconditional authentication bypass with no expiry or scope; and **(5)** CORS configured with wildcard origins and allow_credentials=True by default, enabling cross-site credential theft. **SSRF exposure** is present in three distinct endpoints (summarize-source, img-proxy, cite) that accept user-supplied URLs without validating private IP ranges or cloud metadata endpoints. **Prompt injection** is endemic: scraped web content, user profile fields, story plan inputs, and topic map sources are all injected into LLM prompts with minimal sanitization (only six regex patterns). Secondary issues include the insecure fallback to .env.example at startup, disabled TLS verification in the scraping pipeline, unencrypted storage of full conversation history, unvalidated user-controlled model selection, and overly permissive rate limits on image proxying. Immediate remediation required for all high-severity findings before any production use.

**29 findings/proposals:**

- GNews API Key Exposed in URL Query String  (routers/explore.py:explore_news() and explore_trending_news())
- LLM Provider API Keys Stored in Unencrypted Singleton Without Rotation  (services/llm.py:_get_sync_client() — api_key=os.getenv('OPENROUTER_API_KEY') and api_key=os.getenv('OPENAI_API_KEY'))
- LLM Error Text Returned Directly to Clients in SSE Stream  (services/ai_service.py:explore_the_web() and routers/explore.py:explore_search())
- DEV_BYPASS_TOKEN Accepted as Full Authentication Bypass Without Expiry or Scope  (main.py:AuthMiddleware.dispatch() — dev_bypass = _dev_bypass_token(); if dev_bypass and token == dev_bypass: return await call_next(request))
- CORS Allows Wildcard Origin with Credentials Enabled  (main.py — CORSMiddleware(allow_origins=os.getenv('CORS_ORIGINS', '*').split(','), allow_credentials=True, allow_methods=['*'], allow_headers=['*']))
- API Keys Printed to Logs When load_dotenv Falls Through to .env.example  (main.py — load_dotenv(dotenv_path='.env') or load_dotenv(dotenv_path='.env.example'))
- ScrapingBee API Key Potentially Loaded Without Validation and Used in image_service  (services/image_service.py:search_images() — referenced in explore.py as image_service.search_images())
- Session Store and Chroma Vector DB Store Full Message Content Without Encryption  (routers/chat.py:store.add_message() and chroma.store_message())
- User-Supplied URL Passed Directly to trafilatura Without SSRF Validation  (routers/explore.py:explore_summarize_source() — trafilatura.fetch_url(body.url, no_ssl=True))
- img-proxy Endpoint Proxies Arbitrary External URLs Without Hostname Allowlist  (routers/explore.py:image_proxy() — client.get(url, headers={...}))
- SSRF via User-Supplied URL in explore_cite Endpoint  (routers/explore.py:explore_cite() — citation_service.cite(body.url, body.style))
- TLS Verification Disabled in scrape_urls Pipeline (_scrape_one)  (services/search_service.py:_scrape_one() — trafilatura.fetch_url(url, no_ssl=True))
- Prompt Injection via Unsanitized Scraped Web Content Inserted into LLM System Prompt  (services/search_service.py:sanitize_scraped_content() and services/ai_service.py:build_explore_system_prompt() — context_block parameter)
- Prompt Injection via Context Boundary Spoofing (Plaintext '---' Delimiters)  (services/ai_service.py:_EXPLORE_BASE — '--- WEB CONTEXT ---' / '--- END CONTEXT ---' markers)
- Unsanitized Scraped Content Injected into Deep Analysis LLM User Message  (routers/explore.py:_build_deep_user_message() and deep_analyze())
- Unsanitized User Profile Fields Injected into LLM System Prompt  (routers/explore.py:_build_user_context() — profile fields appended to system prompt)
- LLM-Generated Story Plan Prompt Contains Unsanitized User Inputs (headline, summary, hook, beat)  (routers/explore.py:story_plan() — prompt f-string)
- Daily Digest Prompt Injects Raw News Article Titles and Snippets Without Sanitization  (routers/explore.py:_build_daily_digest() — articles_block f-string)
- Topic Map Prompts Inject Unsanitized Source Titles and URLs from User-Supplied Data  (routers/explore.py:explore_topic_map() — step1_prompt and step2_prompt construction)
- Auth Entirely Disabled When JWT_SECRET Is Not Set — All Explore Endpoints Publicly Accessible  (main.py:AuthMiddleware.dispatch() — not is_auth_enabled() short-circuit)
- img-proxy Rate Limit Too Permissive — Enables Bandwidth Abuse and External Host Attacks  (routers/explore.py:image_proxy() — @limiter.limit('120/minute'))
- Unvalidated Query Parameter Passed to Reddit Search URL Without Encoding Safeguards  (routers/explore.py:explore_perspectives() — urllib.parse.quote_plus(rq) inside planned_queries loop)
- No Input Validation on ticker Path Parameter in explore_single_quote and explore_chart  (routers/explore.py:explore_single_quote() and explore_chart() — ticker path parameter passed to yfinance)
- LLM stream_sync Has No max_tokens Cap — Potential Resource Exhaustion  (services/llm.py:stream_sync() — max_tokens=1000 hard-coded; explore_the_web uses stream_sync without enforcing a ceiling)
- User-Controlled model_id Passed to LLM Without Allowlist Validation  (routers/explore.py:explore_search() → ai_service.explore_the_web(model_id=body.model); services/ai_service.py:explore_the_web())
- explore_suggest Forwards Arbitrary User Input to External Datamuse API Without Semantic Validation  (routers/explore.py:explore_suggest() — httpx.AsyncClient().get('[https://api.datamuse.com/sug](https://api.datamuse.com/sug)', params={'s': q.strip()}))
- Session IDs Not Verified to Be Cryptographically Random  (routers/chat.py:_agentic_stream() — store.create_session() and store.fork_branch())
- DeepAnalyzeRequest.session_context Accepts Arbitrary Dict — No Shape Validation  (schemas.py:DeepAnalyzeRequest — session_context: Optional[Dict[str, Any]])
- Incomplete Prompt Injection Sanitization — Regex List Does Not Cover Encoded or Novel Patterns  (services/search_service.py:sanitize_scraped_content() — _INJECTION_PATTERNS list)

GRADE (item#: x/blank):  1:x 2: 3:x 4: 5:x 6: 7:x 8: 9:x 10:x

---

### Answer e5

**Summary:** This merged report consolidates 46 security findings across authentication, SSRF, prompt injection, API credential exposure, and input validation. Critical issues include JWT authentication bypass when JWT_SECRET is unset (F-002), hardcoded dev-token bypass (F-003), and SSRF vulnerabilities in /explore/summarize-source and /explore/img-proxy endpoints (SSRF-001, SSRF-002). High-severity findings include LLM API key leakage via exception context (F-001), API credentials in URL query parameters (F-004, INJ-005), CORS misconfiguration (F-005), and unsanitized content injection into LLM prompts (INJ-001, INJ-002). Medium and low-severity issues address TLS verification bypass, DNS rebinding attacks, user input validation gaps, and in-memory rate limiting that fails across worker restarts. All findings are grounded in specific code evidence and include concrete remediation steps.

**23 findings/proposals:**

- LLM API keys may leak into logs via exception context  (services/llm.py (general exception handling))
- JWT_SECRET defaults to unenforced/absent — authentication bypass in production  (.env.example (JWT_SECRET line))
- DEV_BYPASS_TOKEN allows permanent auth bypass with no expiry or scope restriction  (.env.example (DEV_BYPASS_TOKEN line) and routers/explore.py (_build_user_context))
- External API keys (GNews, GDELT) embedded in URL query parameters and logged on error  (routers/explore.py (explore_news, explore_trending_news))
- CORS configured with wildcard origin and credentials:true simultaneously  (Upstream inventory: Auth/Access Control section)
- Fallback to 'openai' provider when no API key is present silently proceeds without credentials  (services/llm.py, _detect_provider() lines 34-47)
- SSRF via /explore/summarize-source: user-supplied URL fetched without SSRF guard  (routers/explore.py – explore_summarize_source(), _scrape() closure)
- SSRF via /explore/img-proxy: only scheme check, no private-IP or redirect guard  (routers/explore.py – image_proxy())
- TLS verification disabled (no_ssl=True) in trafilatura scrape calls  (services/search_service.py – _scrape_one(); routers/explore.py – explore_summarize_source() _scrape() closure)
- is_safe_url() does not prevent DNS-rebinding / hostname-to-private-IP attacks  (services/search_service.py – is_safe_url())
- Unsanitized scraped content injected into LLM prompt in /explore/summarize-source  (routers/explore.py – explore_summarize_source())
- User-controlled session_summary injected into LLM system prompt without sanitization  (routers/explore.py – _build_diagram_user_message() called from deep_diagram())
- User profile fields embedded in LLM system prompt without escaping  (routers/explore.py – _build_user_context(); deep_analyze() where user_context is prepended to _DEEP_SYSTEM_PROMPT)
- LLM-planned Reddit search queries used in external API calls without re-validation  (routers/explore.py – explore_perspectives() → _plan_queries() result used directly in Reddit URL construction)
- GNews API key leaked in query parameters and potentially logged in error handlers  (routers/explore.py – explore_news() and explore_trending_news())
- GNews Query Parameter Injected Without Encoding  (routers/explore.py – explore_news())
- Unvalidated topic Parameter Injected Into GNews URL  (routers/explore.py – explore_trending_news())
- /explore/img-proxy Exempt From JWT Authentication  (routers/explore.py – image_proxy())
- No Maximum Response Size on img-proxy Allowing Memory Exhaustion  (routers/explore.py – image_proxy())
- Content-Type Validated After Full Response Buffer Is Read  (routers/explore.py – image_proxy())
- Unbounded symbols Input Passed to yfinance Without Validation  (routers/explore.py – explore_stocks())
- Ticker Path Parameter Passed to yfinance and finance_service Without Allowlist Validation  (routers/explore.py – explore_single_quote, explore_chart())
- In-Memory Rate-Limit State Bypassed Under Multiple Workers / Restarts  (routers/explore.py – _check_query_rate, _query_windows)

GRADE (item#: x/blank):  1:x 2:x 3:x 4:x 5:x 6: 7: 8:x 9:x 10:x