# GRADING (B): quarry_security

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

**Summary:** This security assessment consolidates findings from three analysis nodes covering credentials, server-side request forgery (SSRF), transport layer security, and prompt injection vulnerabilities. Critical issues include: API keys embedded in URLs and exception logs (SEC-004, F-002), unguarded SSRF endpoints accepting arbitrary URLs without validation (SSRF-001, SSRF-002, SSRF-004, F-001, F-006), DNS rebinding bypass in hostname validation (SSRF-003), disabled TLS verification during web scraping (TLS-001), and multiple injection vectors allowing untrusted content into LLM prompts (INJ-001 through INJ-004, F-010). Additional medium-severity risks include bypassable rate-limiting, missing parameter validation on third-party API forwarding, unbounded request objects enabling prompt injection, and unauthenticated sensitive endpoints. The application requires immediate remediation of all high-severity SSRF and credential-handling issues before further deployment.

**27 findings/proposals:**
- LLM API key logged in full on ValueError exceptions  (services/llm.py — _get_sync_client())
- API key accepted from environment with no validation, stored as long-lived instance attribute  (services/llm.py — _get_sync_client(), line: self._client = openai.OpenAI(base_url=..., api_key=api_key))
- Fallback to 'openai' provider silently proceeds without any key present  (services/llm.py — _detect_provider(), line: return 'openai')
- GNEWS_API_KEY embedded in external HTTP request URL (credential in URL)  (Attack surface inventory — /explore/news, /explore/trending-news (GNews API))
- No masking or redaction of LLM provider keys in log output  (services/llm.py — logger instantiation and generic error handler (attack surface note))
- AI_PROVIDER env var accepts attacker-influenced value that selects credential path  (services/llm.py — _detect_provider(), line: explicit = (os.getenv('AI_PROVIDER') or '').strip().lower())
- Image proxy fetches user-supplied URLs without SSRF guard  (routers/explore.py — /explore/img-proxy endpoint)
- Auth middleware explicitly skips SSRF-guarded proxy, leaving it open to internal network access  (routers/explore.py — /explore/img-proxy (auth skip noted in attack surface))
- is_safe_url() does not resolve hostnames — DNS rebinding and aliased hostnames bypass the guard  (services/search_service.py — is_safe_url(), lines: `except ValueError: pass  # Not an IP address — hostname is allowed`)
- summarize-source endpoint fetches caller-supplied URL without any SSRF guard  (routers/explore.py — /explore/summarize-source, _scrape() inner function)
- TLS verification disabled for all trafilatura scraping calls  (services/search_service.py — _scrape_one(); routers/explore.py — explore_summarize_source())
- Unsanitized scraped content from summarize-source flows directly into LLM prompt  (routers/explore.py — explore_summarize_source(), prompt construction)
- DuckDuckGo search snippets injected into LLM prompt without sanitization  (services/search_service.py — build_context(), snippet branch)
- Live ESPN score data injected into LLM context without sanitization  (services/search_service.py — fetch_live_scores(), lines building the output string)
- User-controlled profile fields concatenated verbatim into LLM system prompts  (routers/explore.py — _build_user_context(); story_plan() and deep_analyze() callers)
- GNews API key appended directly to constructed URL, exposed in logs on error  (routers/explore.py — explore_news() and explore_trending_news())
- SSRF via /explore/img-proxy — no private-IP guard, auth skipped by middleware  (routers/explore.py — image_proxy(), Attack Surface Inventory item 5)
- GNEWS_API_KEY leaked via URL construction and error logs  (routers/explore.py — explore_news() lines: url = ... &apikey={gnews_key}; explore_trending_news() lines: url = ... &apikey={gnews_key})
- Unvalidated topic/q parameters forwarded to GDELT and Reddit without sanitisation  (routers/explore.py — globe_pins() topic parameter; explore_perspectives() q parameter)
- explore/search-sources query parameter has no max_length or auth guard  (routers/explore.py — explore_search_sources())
- In-process _check_query_rate is bypassable — not shared across workers and uses MD5  (routers/explore.py — _check_query_rate() and _query_windows dict)
- explore/summarize-source fetches arbitrary user-supplied URLs without SSRF validation  (routers/explore.py — explore_summarize_source(), SummarizeRequest model)
- explore/cite accepts and fetches arbitrary URLs with no SSRF guard  (routers/explore.py — explore_cite())
- explore/stocks accepts arbitrary comma-separated symbols forwarded to yfinance without allowlist validation  (routers/explore.py — explore_stocks())
- explore/chart/{ticker} and explore/quote/{ticker} path parameters have no allowlist or format validation  (routers/explore.py — explore_chart(), explore_single_quote())
- explore/perspectives and explore/daily-digest accept unbounded profile/beats/session_context objects enabling prompt injection  (routers/explore.py — DailyBriefRequest, StoryPlanRequest, DeepAnalyzeRequest)
- explore/research has no authentication requirement and forwards raw message history and file_context to LLM  (routers/explore.py — explore_research())

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[ ]  7:[ ]  8:[ ]  9:[x]  10:[ ]

---
### Answer e1

**Summary:** This security analysis identified 26 findings across three primary threat categories: credential exposure (API keys embedded in exception messages, environment variables, URLs, and caches), server-side request forgery (SSRF) via unvalidated URLs across multiple endpoints with disabled TLS verification and missing authentication, and content injection attacks where user-supplied and scraped content is embedded directly into LLM prompts without sanitization. Additional findings include authentication bypasses (dev_bypass_token, missing auth on image proxy), CORS misconfiguration, missing input validation, cache poisoning via unsanitized keys, DNS rebinding bypass in SSRF guards, and in-process rate limiting that is bypassable and non-distributed. Critical-severity issues require immediate remediation including enforcement of SSRF guards on all URL-fetching endpoints, removal of development bypass tokens from production, proper secret management with header-based API key passing, and input validation on all user-supplied parameters.

**30 findings/proposals:**
- API keys embedded in ValueError exception messages may surface in logs or error responses  (services/llm.py, _get_sync_client())
- LLM API keys loaded with no validation, rotation, or secret management  (services/llm.py, _get_sync_client())
- GNews API key embedded in URL (confirmed anti-pattern referenced in attack surface)  (services/llm.py (upstream inventory: GNews API calls))
- CORS misconfiguration with wildcard origin and allow_credentials=True allows cross-origin credential theft  (Auth & CORS (upstream inventory))
- dev_bypass_token persists in production environment, effectively a hardcoded backdoor credential  (Auth & CORS (upstream inventory))
- Singleton LLM client caches API key at construction time; key rotation has no effect without restart  (services/llm.py, LLMService._get_sync_client())
- TLS verification disabled in trafilatura scraping (no_ssl=True)  (services/search_service.py:_scrape_one(), routers/explore.py:explore_summarize_source/_scrape())
- SSRF guard not enforced on /explore/summarize-source  (routers/explore.py:explore_summarize_source(), lines calling trafilatura.fetch_url directly)
- SSRF guard not enforced on /explore/img-proxy; no redirect limit or private-IP guard  (routers/explore.py:image_proxy())
- Hostname-only SSRF guard bypassable via DNS rebinding and non-IP hostnames  (services/search_service.py:is_safe_url())
- News cache keyed on unsanitized user input enabling cache poisoning  (routers/explore.py:explore_news())
- Unsanitized scraped content injected into LLM prompt in /explore/summarize-source  (routers/explore.py:explore_summarize_source())
- Client-supplied session_context markdown/content injected into LLM without server-side validation  (routers/explore.py:deep_analyze(), _build_deep_user_message())
- Reddit post titles and bodies from external API injected into LLM prompt without sanitization  (routers/explore.py:_summarize_reddit_opinion())
- GNews API key embedded as plain URL query parameter (logging/leakage risk)  (routers/explore.py:explore_news() and explore_trending_news())
- Search query embedded in GNews URL without encoding, allowing URL manipulation  (routers/explore.py:explore_news())
- topic parameter injected unsanitized into GNews URL for trending-news endpoint  (routers/explore.py:explore_trending_news())
- SSRF via Unvalidated URL in /explore/summarize-source  (routers/explore.py — explore_summarize_source(), line: dl = trafilatura.fetch_url(body.url, no_ssl=True))
- SSRF via Unvalidated URL in /explore/cite  (routers/explore.py — explore_cite(), line: result = await asyncio.to_thread(citation_service.cite, body.url, body.style))
- SSRF + No Auth + Unlimited Redirects on /explore/img-proxy  (routers/explore.py — image_proxy(), lines: if not url.startswith(("http://", "https://")): ... async with httpx.AsyncClient(timeout=8, follow_redirects=True) as client: resp = await client.get(url, ...))
- No Authentication on /explore/img-proxy — Auth Middleware Bypass  (routers/explore.py — image_proxy() decorator and upstream AuthMiddleware exemption: 'paths starting with /explore/img-proxy exempted from AuthMiddleware')
- No Content-Length / Response-Size Cap in Image Proxy — Memory Exhaustion  (routers/explore.py — image_proxy(), line: content=resp.content)
- GNews API Key Exposed in Outbound URL  (routers/explore.py — explore_news(), line: url = f"https://gnews.io/api/v4/search?q={short_q}&lang=en&max={max}&apikey={gnews_key}" and explore_trending_news())
- Unsanitized User Input Used as News Cache Key — Cache Poisoning  (routers/explore.py — explore_news(), line: cache_key = f"{short_q}:{max}")
- Unvalidated Client-Supplied session_context in /deep_analyze — Content Injection  (routers/explore.py — deep_analyze(), lines: raw_sources = body.session_context["sources"] ... markdown=s.get("markdown", ""))
- No Input Validation on /explore/search-sources query Parameter — Missing max_length  (routers/explore.py — explore_search_sources(), line: query: str = Query(...))
- Unvalidated topic Parameter Passed into GDELT URL in /explore/globe-pins  (routers/explore.py — globe_pins() and _build_globe_query(), line: return f"\"{topic}\"")
- dev_bypass_token Grants Persistent Elevated Access Without Expiry  (routers/explore.py — _build_user_context(), lines: dev = _dev_bypass_token() / if dev and token == dev:)
- CORS allows_origins='*' with allow_credentials=True — SOP Bypass  (Upstream inventory: 'CORS allows_origins="*" by default with allow_credentials=True')
- Per-Query Rate Limiter Uses In-Process Dict — Bypassable and Not Distributed  (routers/explore.py — _query_windows dict and _check_query_rate())

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[x]  7:[ ]  8:[ ]  9:[x]  10:[ ]

---
### Answer e2

**Summary:** Three upstream analysis nodes identified 28 distinct security findings across authentication, API key management, SSRF, prompt injection, and input validation. The most critical vulnerabilities are authentication bypass when JWT_SECRET is unset (AUTH-001, SEC-005, F-001), SSRF via multiple unvalidated URL parameters (SSRF-001, SSRF-003, SSRF-004, F-002, F-003), and prompt injection attacks via unsanitized user-controlled content in LLM prompts (SEC-006, INJ-001, INJ-003, F-005). Additional high-severity issues include the DEV_BYPASS_TOKEN allowing trivial JWT bypass without production guards (SEC-004, AUTH-002, F-006), unbounded image proxy responses causing OOM (SSRF-004, F-004), and missing injection sanitization in content embedded in LLM calls. Medium-severity findings include disabled TLS verification (SSRF-002), DNS-rebinding vulnerability in URL validation (SSRF-005), unvalidated query parameters to external APIs (F-007), unbounded stock symbol lists (F-008), unvalidated ticker parameters (F-009), in-process rate limiting (F-010), and API key exposure in logs (F-012).

**29 findings/proposals:**
- API keys logged without masking via Python logging  (services/llm.py (module-level and _get_sync_client))
- API keys stored in long-lived instance variable after first retrieval  (services/llm.py, LLMService._get_sync_client(), lines: self._client = openai.OpenAI(api_key=api_key))
- Silent fallback to 'openai' provider when no API key is present, masking misconfiguration  (services/llm.py, _detect_provider(), final return statement)
- DEV_BYPASS_TOKEN enables trivial JWT bypass with no production safety guard  (Upstream inventory: Auth section)
- Authentication entirely skipped when JWT_SECRET is unset, exposing all LLM key-consuming endpoints  (Upstream inventory: Auth section)
- User-controlled JWT profile context injected unsanitized into LLM prompts, enabling prompt injection that could exfiltrate provider keys  (Upstream inventory: Auth section)
- SSRF via user-supplied URL in /explore/summarize-source — no SSRF guard applied  (routers/explore.py — explore_summarize_source())
- TLS verification disabled in trafilatura.fetch_url calls  (routers/explore.py — explore_summarize_source(); services/search_service.py — _scrape_one())
- SSRF via user-supplied URL in /explore/cite — no SSRF guard  (routers/explore.py — explore_cite(); services/citation_service (called with body.url))
- SSRF via /explore/img-proxy — no private-IP guard, unbounded response body causes potential OOM  (routers/explore.py — image_proxy())
- DNS-rebinding bypass in is_safe_url — hostname-only check, no post-resolution guard  (services/search_service.py — is_safe_url())
- Unsanitized scraped content injected into LLM prompt in explore_summarize_source  (routers/explore.py — explore_summarize_source())
- Unsanitized snippet used as LLM prompt fallback in explore_summarize_source  (routers/explore.py — explore_summarize_source())
- User profile fields from JWT injected into LLM prompts without sanitization  (routers/explore.py — _build_user_context(); deep_analyze(); story_plan())
- search snippet content inserted into LLM prompt without sanitization in _build_daily_digest  (routers/explore.py — _build_daily_digest())
- Authentication entirely bypassed when JWT_SECRET is unset  (Attack Surface Inventory — Auth section (confirmed by _build_user_context referencing is_auth_enabled()))
- DEV_BYPASS_TOKEN grants full JWT bypass with no production guard  (routers/explore.py — _build_user_context())
- Missing authentication on all /explore/* public endpoints  (routers/explore.py — all @router endpoints)
- SSRF via unvalidated URL in POST /explore/summarize-source  (routers/explore.py — explore_summarize_source(), line: dl = trafilatura.fetch_url(body.url, no_ssl=True))
- SSRF via unvalidated URL in POST /explore/cite  (routers/explore.py — explore_cite(), line: result = await asyncio.to_thread(citation_service.cite, body.url, body.style))
- No Content-Length limit on /explore/img-proxy — potential OOM  (routers/explore.py — image_proxy(), lines: resp = await client.get(url, ...) … return FastAPIResponse(content=resp.content, ...))
- Prompt injection via unsanitized JWT profile fields injected into LLM system prompt  (routers/explore.py — _build_user_context(), lines: parts.append(f"Role: {p['role']}") etc.; used in deep_analyze() system_prompt = f"{user_context}\n\n{system_prompt}")
- DEV_BYPASS_TOKEN allows trivial JWT bypass with no production guard  (routers/explore.py — _build_user_context(), lines: dev = _dev_bypass_token() / if dev and token == dev:)
- Unvalidated `topic` and `q` query parameters forwarded to external APIs without sanitization  (routers/explore.py — globe_pins() line: params = {"query": _build_globe_query(topic), ...}; explore_news() line: url = f"https://gnews.io/api/v4/search?q={short_q}&lang=en&max={max}&apikey={gnews_key}")
- Unbounded user-controlled symbols list passed to yfinance without validation  (routers/explore.py — explore_stocks(), lines: symbols_list = [s.strip().upper() for s in symbols.split(",") if s.strip()] then _fetch_stocks_sync(symbols_list))
- Unvalidated ticker path parameter in /explore/quote/{ticker} and /explore/chart/{ticker}  (routers/explore.py — explore_single_quote() line: ticker = ticker.upper().strip(); explore_chart() line: ticker = ticker.upper().strip())
- Per-query rate limiter uses in-process dict — bypassable and non-persistent across workers  (routers/explore.py — _check_query_rate(), _query_windows dict)
- sanitize_scraped_content() not applied in explore_summarize_source — injection risk in LLM prompt  (routers/explore.py — explore_summarize_source(), line: prompt = ("Give a concise…\n\nARTICLE:\n" + content))
- GNews API key leaked in server-side URL construction — exposed in logs on error  (routers/explore.py — explore_news(), line: url = f"https://gnews.io/api/v4/search?q={short_q}&lang=en&max={max}&apikey={gnews_key}")

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[ ]  7:[ ]  8:[ ]  9:[x]  10:[ ]

---