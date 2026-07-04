# GRADING (P2): quarry_security

Grade each answer blind against the checklist. x = yes/correct, blank = no.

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

```json
{
  "summary": "The codebase exhibits multiple critical security vulnerabilities spanning authentication bypass, API key exposure, Server-Side Request Forgery (SSRF), prompt injection, and inadequate input validation. The most severe issues include: (1) GNews API keys embedded in unencrypted query parameters visible in logs and proxies; (2) a DEV_BYPASS_TOKEN that grants full authentication without any audit trail or logging; (3) a wildcard CORS configuration that, when combined with allow_credentials=True, exposes credentialed endpoints to cross-origin attacks; (4) multiple endpoints (/summarize-source, /cite, /img-proxy) that perform outbound HTTP requests on user-supplied URLs without proper SSRF guards, URL validation, or redirect inspection, some with TLS verification disabled; (5) scraped web content and user-supplied file/session context injected directly into LLM prompts without sanitization; (6) JWT_SECRET defaulting to an empty string, silently disabling authentication; and (7) inadequate input validation on ticker symbols, query parameters, and topic filters that allow query-parameter injection and log injection attacks. Additionally, secrets are not rotated, scoped, or integrated with a vault, logs leak full URLs containing API keys, and the rate limiter is not thread-safe or persistent. These issues collectively enable authentication bypass, credential theft, SSRF attacks against internal infrastructure, prompt injection leading to arbitrary LLM behavior, and cross-origin credential exfiltration.",
  "items": [
    {
      "id": "F-001",
      "title": "GNews API Key Exposed in Query Parameters",
      "severity": "high",
      "location": "routers/explore.py \u2014 explore_news, explore_trending_news",
      "evidence": "url = f\"https://gnews.io/api/v4/search?q={short_q}&lang=en&max={max}&apikey={gnews_key}\" and url = f\"https://gnews.io/api/v4/top-headlines?lang=en&max={max}{topic_param}&apikey={gnews_key}\"",
      "proposed_fix": "Move the GNews API key to an HTTP Authorization header (e.g., Authorization: Bearer <key>) or X-Api-Key header instead of embedding it as a URL query parameter. Audit all server, proxy, and CDN access logs for historical exposure of the API key."
    },
    {
      "id": "F-002",
      "title": "DEV_BYPASS_TOKEN Bypasses Auth Without Audit Trail",
      "severity": "high",
      "location": "services/auth_service.py:_dev_bypass_token(), main.py:AuthMiddleware.dispatch(), routers/explore.py:_build_user_context()",
      "evidence": "dev_bypass = _dev_bypass_token(); if dev_bypass and token == dev_bypass: return await call_next(request) and dev = _dev_bypass_token(); if dev and token == dev: users = _load_users(); user = users[0] if users else None",
      "proposed_fix": "Log every activation of the dev bypass token with timestamp, source IP, request path, and token prefix to a dedicated audit log. Remove the bypass entirely in production by asserting its absence at startup or restricting it to localhost-only requests. Require the bypass token to be a cryptographically random value of at least 32 bytes and ensure it is never committed to source control."
    },
    {
      "id": "F-003",
      "title": "Wildcard CORS Origin Allows Any Domain to Read Credentialed Responses",
      "severity": "high",
      "location": "main.py \u2014 CORSMiddleware configuration",
      "evidence": "app.add_middleware(CORSMiddleware, allow_origins=os.getenv(\"CORS_ORIGINS\", \"*\").split(\",\"), allow_credentials=True, allow_methods=[\"*\"], allow_headers=[\"*\"])",
      "proposed_fix": "Never combine allow_origins=[\"*\"] with allow_credentials=True. Set CORS_ORIGINS to an explicit whitelist of known frontend origins and enforce this whitelist at startup. Avoid relying on environment variables with a default of \"*\" to prevent misconfigurations from opening the API to cross-origin credential theft."
    },
    {
      "id": "F-004",
      "title": "API Keys Logged in Full URLs via logger.error",
      "severity": "med",
      "location": "routers/explore.py \u2014 explore_summarize_source, explore_news, and other endpoints",
      "evidence": "logger.error(\"explore_summarize_source.failed url=%s error=%s\", body.url, exc) and logger.error(\"explore_news.failed q=%s error=%s\", short_q, exc) \u2014 full URLs containing apikey query parameters and exception details are written to log output",
      "proposed_fix": "Implement a log-sanitization helper that strips or redacts query parameters containing secrets (e.g., apikey, token, key, Authorization) before passing any URL to log calls. Apply sanitization consistently across all logger calls that may output URLs or exception details."
    },
    {
      "id": "F-005",
      "title": "JWT_SECRET Defaults to Empty String Silently Disabling Authentication",
      "severity": "high",
      "location": "services/auth_service.py:is_auth_enabled(), _jwt_secret()",
      "evidence": "def is_auth_enabled() -> bool: return bool(os.getenv(\"JWT_SECRET\", \"\")) and def _jwt_secret() -> str: return os.getenv(\"JWT_SECRET\", \"\")",
      "proposed_fix": "Add a startup check (e.g., in a FastAPI lifespan event) that asserts JWT_SECRET is set and meets minimum entropy requirements when running outside of an explicit test mode. The application should refuse to start in any non-test environment rather than silently degrading to unauthenticated mode when JWT_SECRET is empty or absent."
    },
    {
      "id": "F-006",
      "title": "No Key Rotation, Scoping, or Vault Integration for Any Provider Secret",
      "severity": "med",
      "location": "services/llm.py, services/auth_service.py",
      "evidence": "api_key = os.getenv(\"OPENROUTER_API_KEY\"), api_key = os.getenv(\"OPENAI_API_KEY\"), and all provider keys (GOOGLE_API_KEY, GEMINI_API_KEY, GNEWS_API_KEY) are read directly from flat environment variables at runtime",
      "proposed_fix": "Integrate a secrets manager (AWS Secrets Manager, HashiCorp Vault, GCP Secret Manager, etc.) so keys are fetched at startup with short TTLs and rotated without redeployment. Scope each key to the minimum required permissions and implement per-key rate limiting where the provider supports it."
    },
    {
      "id": "F-007",
      "title": "SSRF via Unvalidated URL in /explore/summarize-source",
      "severity": "high",
      "location": "routers/explore.py: explore_summarize_source(), _scrape()",
      "evidence": "dl = trafilatura.fetch_url(body.url, no_ssl=True) \u2014 user-supplied URL is fetched without is_safe_url validation and with SSL verification disabled",
      "proposed_fix": "Call is_safe_url(body.url) before fetching and raise HTTP 400 if it returns False. Remove no_ssl=True from trafilatura calls; if self-signed certificates on trusted hosts are required, implement a per-host allowlist. Apply URL scheme validation identical to img-proxy checks and validate the URL in the SummarizeRequest validator in schemas.py."
    },
    {
      "id": "F-008",
      "title": "SSRF via Unvalidated URL in /explore/cite",
      "severity": "high",
      "location": "routers/explore.py: explore_cite(); services/citation_service.py: _scrape_meta(), _fetch_arxiv(), _fetch_crossref()",
      "evidence": "result = await asyncio.to_thread(citation_service.cite, body.url, body.style) and resp = requests.get(url, headers=_HEADERS, timeout=_TIMEOUT, allow_redirects=True) \u2014 all three resolution paths reach the network with caller-supplied URL values without is_safe_url validation",
      "proposed_fix": "Validate body.url with is_safe_url() in the CiteRequest validator or at the top of citation_service.cite() before any network call. Set allow_redirects=False and manually validate each Location header with is_safe_url() before following redirects. Validate Content-Type before parsing with BeautifulSoup."
    },
    {
      "id": "F-009",
      "title": "TLS Verification Disabled Globally in Trafilatura and Search Service Scraping",
      "severity": "high",
      "location": "routers/explore.py: _scrape(); services/search_service.py: _scrape_one()",
      "evidence": "dl = trafilatura.fetch_url(body.url, no_ssl=True) and downloaded = trafilatura.fetch_url(url, no_ssl=True)",
      "proposed_fix": "Remove no_ssl=True from both calls so trafilatura uses its default TLS verification. If self-signed certificates on specific trusted hosts are required, implement a per-host allowlist rather than disabling verification globally."
    },
    {
      "id": "F-010",
      "title": "Image Proxy Redirect Chains Not Inspected \u2014 SSRF via Redirect",
      "severity": "high",
      "location": "routers/explore.py: image_proxy()",
      "evidence": "async with httpx.AsyncClient(timeout=8, follow_redirects=True) as client: resp = await client.get(url, headers={...}) \u2014 automatic redirect following allows SSRF to private IPs via intermediate redirect hops",
      "proposed_fix": "Disable automatic redirect following (follow_redirects=False) and manually validate each Location header with is_safe_url() before following. Alternatively use an event hook to inspect each redirect destination. Additionally, remove /explore/img-proxy from the unprotected-prefix allowlist or enforce authentication."
    },
    {
      "id": "F-011",
      "title": "Image Proxy Performs Unauthenticated SSRF with Weak URL Validation",
      "severity": "high",
      "location": "routers/explore.py: image_proxy()",
      "evidence": "if not url.startswith((\"http://\", \"https://\")): raise HTTPException(status_code=400, detail=\"Invalid URL\") followed by async with httpx.AsyncClient(timeout=8, follow_redirects=True) as client: resp = await client.get(url, headers={...}) \u2014 endpoint is exempted from authentication and has no domain allowlist",
      "proposed_fix": "Implement a strict domain allowlist (e.g., permitted CDN and news-image hostnames) and reject any URL whose host is not in the list. Call is_safe_url() before fetching. Disable follow_redirects or inspect each redirect hop against the allowlist. Require authentication for this endpoint or remove it from the unprotected-prefix list."
    },
    {
      "id": "F-012",
      "title": "is_safe_url Hostname Check Bypassable via DNS Rebinding",
      "severity": "med",
      "location": "services/search_service.py: is_safe_url()",
      "evidence": "except ValueError: pass  # Not an IP address \u2014 hostname is allowed \u2014 the check only validates whether the literal hostname string is a private IP and does not perform DNS resolution",
      "proposed_fix": "After DNS resolution (using socket.getaddrinfo), validate the resolved IP addresses against _PRIVATE_NETWORKS before making the request. A hostname like 'attacker.com' that resolves to 169.254.169.254 or other private addresses currently bypasses the guard."
    },
    {
      "id": "F-013",
      "title": "Scraped Content Injected Into LLM Prompt Without Sanitization",
      "severity": "high",
      "location": "routers/explore.py: explore_summarize_source(); services/search_service.py: build_context()",
      "evidence": "prompt = (\"Give a concise, factual 3-4 sentence summary of the article below. State the core facts directly \u2014 no preamble like 'This article discusses'.\\n\\nARTICLE:\\n{content}\") and if md: lines.append(f\"Content:\\n{sanitize_scraped_content(md)}\") elif snippet: lines.append(f\"Snippet: {snippet}\")",
      "proposed_fix": "Pass all scraped content (markdown, snippets) through sanitize_scraped_content() before embedding it in the prompt. Enforce a hard character limit at the prompt-construction step to prevent context manipulation. Apply sanitization to snippet values from DuckDuckGo as well as markdown content."
    },
    {
      "id": "F-014",
      "title": "Session Context Passed to /deep_analyze Is Unsigned and Unvalidated",
      "severity": "med",
      "location": "routers/explore.py: deep_analyze(); schemas.py: DeepAnalyzeRequest",
      "evidence": "raw_sources: list[dict] = []; if body.session_context and isinstance(body.session_context.get(\"sources\"), list): raw_sources = body.session_context[\"sources\"] and session_context: Optional[Dict[str, Any]] = Field(None, description=\"Optional context from the current session...\")",
      "proposed_fix": "Validate session_context against a strict Pydantic schema (e.g., a DeepSourceContext model matching the expected structure) rather than accepting Dict[str, Any]. Sign session_context server-side with an HMAC keyed on JWT_SECRET before returning it to the client and verify the signature on receipt. Apply sanitize_scraped_content() to all markdown and snippet fields before they reach the LLM."
    },
    {
      "id": "F-015",
      "title": "File Context Appended Unsanitized to System Prompt",
      "severity": "med",
      "location": "schemas.py: ResearchRequest; routers/explore.py: explore_research(); services/ai_service.py: research_session()",
      "evidence": "file_context: Optional[str] = Field(None, max_length=15000) and yield from ai_service.research_session(messages=[m.model_dump() for m in body.messages], message=body.message, file_context=body.file_context)",
      "proposed_fix": "Apply sanitize_scraped_content() to file_context before appending it to the system prompt to remove prompt-injection markers (e.g., [SYSTEM], <|im_start|>). The 15 KB limit constrains size but does not prevent embedded prompt-injection patterns. Require authentication for /explore/research given the high token cost and injection surface."
    },
    {
      "id": "F-016",
      "title": "Topic Parameter in /explore/trending-news Injected Without URL Encoding",
      "severity": "med",
      "location": "routers/explore.py: explore_trending_news()",
      "evidence": "topic_param = f\"&topic={topic}\" if topic else \"\" followed by url = f\"https://gnews.io/api/v4/top-headlines?lang=en&max={max}{topic_param}&apikey={gnews_key}\"",
      "proposed_fix": "URL-encode the topic value before interpolation using urllib.parse.quote_plus(). Without encoding, a caller can inject additional query parameters (e.g., topic=foo&apikey=attacker_key) into the GNews request."
    },
    {
      "id": "F-017",
      "title": "Short Query String for GNews Built Without URL Encoding",
      "severity": "med",
      "location": "routers/explore.py: explore_news()",
      "evidence": "short_q = \" \".join(q.split()[:5]) followed by url = (f\"https://gnews.io/api/v4/search\" f\"?q={short_q}&lang=en&max={max}&apikey={gnews_key}\")",
      "proposed_fix": "Encode short_q with urllib.parse.quote_plus() before embedding it in the URL to prevent query-parameter injection via special characters such as &, =, and #."
    },
    {
      "id": "F-018",
      "title": "Stocks Endpoint Accepts Arbitrary Ticker Symbols Without Allowlist",
      "severity": "med",
      "location": "routers/explore.py: explore_stocks()",
      "evidence": "symbols_list = [s.strip().upper() for s in symbols.split(\",\") if s.strip()] \u2014 no validation against an allowlist",
      "proposed_fix": "Validate each symbol against a strict allowlist (e.g., the _STOCK_NAMES dict keys) or enforce a regex like ^[A-Z0-9.^-]{1,10}$. Cap the number of symbols per request (e.g., \u226425). Reject requests containing symbols outside the allowlist with a 400 error to prevent log injection and amplified downstream requests."
    },
    {
      "id": "F-019",
      "title": "Ticker Path Parameters Not Validated in /explore/quote and /explore/chart",
      "severity": "med",
      "location": "routers/explore.py: explore_single_quote(), explore_chart()",
      "evidence": "ticker = ticker.upper().strip(); data = finance_service.get_quote(ticker) and ticker = ticker.upper().strip(); key = f\"{ticker}:{period}\"",
      "proposed_fix": "Validate the ticker against a regex (e.g., ^[A-Z0-9.^-]{1,10}$) or a known-symbol allowlist before passing it to external services or using it as a cache key. Reject invalid values with a 400 error to prevent log injection and unexpected downstream behavior."
    },
    {
      "id": "F-020",
      "title": "Globe-Pins Topic Parameter Passed Unsanitized Into GDELT Query",
      "severity": "low",
      "location": "routers/explore.py: globe_pins(), _build_globe_query()",
      "evidence": "def _build_globe_query(topic: str) -> str: t = (topic or \"\").strip().lower(); if not t: return \"conflict OR war OR airstrike OR famine OR protest OR coup OR crisis\"; ... return f\"\\\"{topic}\\\"\"",
      "proposed_fix": "Validate topic against a strict allowlist of known topics or enforce a regex (e.g., alphanumeric plus spaces, max 32 chars). Escape any special GDELT query characters before interpolation."
    },
    {
      "id": "F-021",
      "title": "In-Process Per-Query Rate Limiter Is Not Thread-Safe and Resets on Restart",
      "severity": "med",
      "location": "routers/explore.py: _check_query_rate(), _query_windows",
      "evidence": "_query_windows: dict[str, collections.deque] = collections.defaultdict(collections.deque); def _check_query_rate(query: str) -> bool: key = hashlib.md5(query.lower().strip().encode()).hexdigest(); now = time.time(); window = _query_windows[key]; while window and window[0] < now - _QUERY_RATE_WINDOW: window.popleft(); if len(window) >= _QUERY_RATE_LIMIT: return False; window.append(now); return True",
      "proposed_fix": "Replace the in-process deque store with a shared, atomic backend (Redis INCR + EXPIRE or equivalent) to enforce limits across multiple worker processes and survive restarts. Use SHA-256 instead of MD5 for the key hash. Handle concurrent asyncio tasks atomically."
    },
    {
      "id": "F-022",
      "title": "Full URLs and Exception Details Logged Without Sanitization",
      "severity": "low",
      "location": "routers/explore.py \u2014 multiple log call sites",
      "evidence": "logger.error(\"explore_summarize_source.failed url=%s error=%s\", body.url, exc) and logger.error(\"img_proxy.failed url=%s error=%s\", url[:80], exc)",
      "proposed_fix": "Implement a log-sanitization helper to redact API keys from logged URLs using a regex to replace patterns like apikey=<value> with apikey=REDACTED. Avoid logging full external URLs that may contain credentials or PII. Ensure exception messages do not surface raw HTTP responses containing downstream API keys."
    }
  ]
}
```

GRADE (item#: x/blank): 1:[ ]  2:[ ]  3:[ ]  4:[ ]  5:[ ]  6:[ ]  7:[ ]  8:[ ]  9:[ ]  10:[ ]

---
### Answer e1

```json
{
  "summary": "This security assessment collected 52 findings across authentication, SSRF, injection, API key handling, CORS, caching, rate limiting, and input validation. The most critical issues are: (1) DEV_BYPASS_TOKEN allows unauthenticated access in production (severity crit); (2) JWT_SECRET absence silently disables all auth (severity high); (3) multiple SSRF vulnerabilities in URL fetching without private-IP validation; (4) prompt injection via unsanitized scraped content, uploaded files, and user profiles; (5) API keys exposed in plaintext query parameters and stored in client object memory; (6) CORS wildcard with allow_credentials=True; (7) unbounded cache growth enabling DoS; (8) Unicode normalization gaps in rate limiting; (9) missing ticker/query parameter validation; (10) SSE injection via carriage return characters. Immediate action required on critical and high-severity findings, especially removal of DEV_BYPASS_TOKEN from production, mandatory JWT_SECRET validation at startup, SSRF guards on all URL fetches, and structured delimiters for injected content.",
  "items": [
    {
      "id": "SEC-001",
      "title": "DEV_BYPASS_TOKEN provides static, permanent authentication bypass if set in production",
      "severity": "crit",
      "location": "services/auth_service.py:_dev_bypass_token(), main.py:AuthMiddleware.dispatch()",
      "evidence": "def _dev_bypass_token() -> str:\n    return os.getenv(\"DEV_BYPASS_TOKEN\", \"\")  ...  dev_bypass = _dev_bypass_token()\n        if dev_bypass and token == dev_bypass:\n            return await call_next(request)",
      "proposed_fix": "Remove DEV_BYPASS_TOKEN entirely from production builds. If a bypass is required for CI, gate it with a build-time flag (e.g., an environment variable that must be absent in production Docker images) and add a startup assertion that rejects launch if both JWT_SECRET and DEV_BYPASS_TOKEN are set simultaneously."
    },
    {
      "id": "SEC-002",
      "title": "JWT_SECRET absence silently disables all authentication, defaulting to open access",
      "severity": "high",
      "location": "services/auth_service.py:is_auth_enabled(), main.py:AuthMiddleware.dispatch()",
      "evidence": "def is_auth_enabled() -> bool:\n    return bool(os.getenv(\"JWT_SECRET\", \"\"))  ...  if (\n            not is_auth_enabled()\n            ...  ):\n            return await call_next(request)",
      "proposed_fix": "At application startup (main.py), assert that JWT_SECRET is set and meets minimum length requirements (e.g., \u226532 bytes). Fail fast with a clear error rather than silently degrading to unauthenticated mode. If truly optional, log a prominent WARNING on every request served without auth."
    },
    {
      "id": "SEC-003",
      "title": "API keys read from environment stored in long-lived LLMService instance memory and exposed via exception logging",
      "severity": "high",
      "location": "services/llm.py:_get_sync_client(), main.py:generic_exception_handler()",
      "evidence": "self._client = openai.OpenAI(\n                base_url=\"https://openrouter.ai/api/v1\",\n                api_key=api_key,\n            )  ...  logger.error(\"unhandled exception path=%s error=%s\", request.url.path, exc, exc_info=True)",
      "proposed_fix": "Do not store the api_key value as an instance attribute beyond client construction. Ensure logging configuration redacts patterns matching secret keys (add a log filter). The generic exception handler already avoids returning tracebacks to clients, which is good\u2014extend this by ensuring exc_info=True does not log the raw OpenAI client object, which may carry the key in its repr."
    },
    {
      "id": "SEC-004",
      "title": "CORS wildcard origin allows any web origin to make credentialed cross-site requests",
      "severity": "high",
      "location": "main.py:CORSMiddleware configuration",
      "evidence": "app.add_middleware(\n    CORSMiddleware,\n    allow_origins=os.getenv(\"CORS_ORIGINS\", \"*\").split(\",\"),\n    allow_credentials=True,\n    allow_methods=[\"*\"],\n    allow_headers=[\"*\"],\n)",
      "proposed_fix": "Never combine allow_credentials=True with allow_origins=[\"*\"]. Set CORS_ORIGINS to an explicit allowlist of trusted frontend origins (e.g., \"https://app.example.com\"). Fail at startup if CORS_ORIGINS is unset or is \"*\" in a production environment."
    },
    {
      "id": "SEC-005",
      "title": "GNews and other external API keys passed in plaintext query parameters; logged by reverse proxies and CDNs",
      "severity": "high",
      "location": "routers/explore.py:explore_news(), explore_trending_news() (bodies elided but referenced in upstream inventory)",
      "evidence": "Attack surface inventory item (2): \"GNews, GDELT, Reddit, ESPN, Datamuse endpoints called without origin allowlists, request signing, or response validation; API keys passed in plaintext query params.\"",
      "proposed_fix": "Move API keys from query parameters to HTTP Authorization or X-API-Key request headers so they are not recorded in access logs or browser history. Rotate any keys that have already appeared in query strings."
    },
    {
      "id": "SEC-006",
      "title": "User profile data (PII) injected into LLM system prompt and transmitted to third-party LLM providers without explicit user consent disclosure",
      "severity": "med",
      "location": "routers/explore.py:_build_user_context(), services/ai_service.py:build_explore_system_prompt()",
      "evidence": "return \"[USER PROFILE]\\n\" + \"\\n\".join(parts) + \"\\n[END USER PROFILE]\"  ...  user_context_block = (\n        f\"\\n\\n{user_context}\\n\\nUse this profile to tailor the depth, framing, and focus of your answer \"\n        f\"to what is most relevant for this user's work.\"\n        if user_context else \"\")",
      "proposed_fix": "Disclose in privacy documentation that profile data is sent to the LLM provider. Minimise what is included (e.g., send role/expertise level but not organization name). Consider hashing or generalising sensitive fields before injection. Provide users with an opt-out of profile-aware prompting."
    },
    {
      "id": "SEC-007",
      "title": "DEV_BYPASS_TOKEN causes first user in users.json to be silently impersonated, leaking that user's full profile",
      "severity": "med",
      "location": "routers/explore.py:_build_user_context()",
      "evidence": "dev = _dev_bypass_token()\n        if dev and token == dev:\n            users = _load_users()\n            user = users[0] if users else None",
      "proposed_fix": "The dev bypass should not impersonate a real user account. If a test user context is needed, use a synthetic, non-persisted stub profile rather than loading the first record from the live user store."
    },
    {
      "id": "SEC-008",
      "title": "load_dotenv falls back to .env.example, potentially loading example/placeholder secrets into production runtime",
      "severity": "med",
      "location": "main.py:top-level",
      "evidence": "load_dotenv(dotenv_path=\".env\") or load_dotenv(dotenv_path=\".env.example\")",
      "proposed_fix": "Remove the .env.example fallback. .env.example files are committed to version control and may contain placeholder or real secrets. Only load .env (or a path supplied via an environment variable). Add .env to .gitignore and verify it is not present in the repository."
    },
    {
      "id": "SEC-009",
      "title": "JWT_SECRET fallback to empty string allows token forgery when secret is unset",
      "severity": "med",
      "location": "services/auth_service.py:_jwt_secret(), create_token(), decode_token()",
      "evidence": "def _jwt_secret() -> str:\n    return os.getenv(\"JWT_SECRET\", \"\")  ...  return jwt.encode(payload, _jwt_secret(), algorithm=JWT_ALGORITHM)",
      "proposed_fix": "If JWT_SECRET is empty, raise a RuntimeError at startup rather than signing tokens with an empty secret. An empty HMAC secret makes all tokens trivially forgeable by any party that knows the algorithm."
    },
    {
      "id": "SEC-010",
      "title": "Generic exception handler logs full exception with exc_info=True, risking credential exposure in log aggregators",
      "severity": "med",
      "location": "main.py:generic_exception_handler()",
      "evidence": "logger.error(\"unhandled exception path=%s error=%s\", request.url.path, exc, exc_info=True)",
      "proposed_fix": "Add a structured log filter that redacts values matching patterns for known secret env var names (OPENROUTER_API_KEY, OPENAI_API_KEY, GOOGLE_API_KEY, JWT_SECRET, DEV_BYPASS_TOKEN) before records are emitted. Alternatively, log exc_info=False for 500-class errors in production and rely on a separate error-tracking service (e.g., Sentry) configured with its own scrubbing rules."
    },
    {
      "id": "SSRF-001",
      "title": "SSRF via unguarded URL fetch in /explore/summarize-source (no is_safe_url check, TLS disabled)",
      "severity": "high",
      "location": "routers/explore.py \u2014 explore_summarize_source(), _scrape() inner function",
      "evidence": "dl = trafilatura.fetch_url(body.url, no_ssl=True)",
      "proposed_fix": "Call is_safe_url(body.url) before fetching and raise HTTP 400 if it returns False. Remove no_ssl=True to enforce TLS verification. Validate body.url against an allowlist of allowed schemes and block private-IP ranges including IPv6 (::ffff:169.254.x.x, fc00::/7) which are absent from the current _PRIVATE_NETWORKS list."
    },
    {
      "id": "SSRF-002",
      "title": "SSRF via unguarded URL fetch in citation_service._scrape_meta (no SSRF guard, follows redirects to internal hosts)",
      "severity": "high",
      "location": "services/citation_service.py \u2014 _scrape_meta()",
      "evidence": "resp = requests.get(url, headers=_HEADERS, timeout=_TIMEOUT, allow_redirects=True)",
      "proposed_fix": "Import and call is_safe_url() from search_service before any requests.get call in citation_service (resolve_metadata, _fetch_arxiv, _fetch_crossref, _scrape_meta). Disable allow_redirects or implement a redirect-following guard that re-checks is_safe_url on each Location header. The CiteRequest validator only checks scheme prefix, not private-IP ranges."
    },
    {
      "id": "SSRF-003",
      "title": "SSRF via unguarded image proxy \u2014 fetches arbitrary URLs including internal hosts, follows redirects",
      "severity": "high",
      "location": "routers/explore.py \u2014 image_proxy()",
      "evidence": "async with httpx.AsyncClient(timeout=8, follow_redirects=True) as client:\n    resp = await client.get(url, headers={...})",
      "proposed_fix": "Call is_safe_url(url) and reject non-passing URLs with HTTP 400. Disable follow_redirects or implement a custom redirect handler that re-validates each redirect destination with is_safe_url. Restrict to known CDN/image hostnames via an allowlist if possible."
    },
    {
      "id": "SSRF-004",
      "title": "SSRF guard missing IPv6 address coverage and octal/hex IP bypass",
      "severity": "med",
      "location": "services/search_service.py \u2014 _PRIVATE_NETWORKS list and is_safe_url()",
      "evidence": "_PRIVATE_NETWORKS = [\n    ipaddress.ip_network(\"10.0.0.0/8\"),\n    ipaddress.ip_network(\"172.16.0.0/12\"),\n    ipaddress.ip_network(\"192.168.0.0/16\"),\n    ipaddress.ip_network(\"127.0.0.0/8\"),\n    ipaddress.ip_network(\"169.254.0.0/16\"),\n    ipaddress.ip_network(\"0.0.0.0/8\"),\n    ipaddress.ip_network(\"::1/128\"),\n    ipaddress.ip_network(\"fc00::/7\"),\n]",
      "proposed_fix": "Add missing IPv6 ranges: ::ffff:0:0/96 (IPv4-mapped), 64:ff9b::/96 (NAT64), 100::/64 (discard), fe80::/10 (link-local), 2001:db8::/32 (documentation). Resolve hostnames to IP addresses via socket.getaddrinfo and check all returned addresses (not just the first). Normalise the URL before parsing to prevent octal/hex IP bypasses."
    },
    {
      "id": "SSRF-005",
      "title": "12-second scrape timeout enables slowloris-style resource exhaustion",
      "severity": "med",
      "location": "routers/explore.py \u2014 explore_summarize_source()",
      "evidence": "content = await asyncio.wait_for(\n    loop.run_in_executor(None, _scrape),\n    timeout=12,\n)",
      "proposed_fix": "Reduce the timeout to 5 seconds or less to limit exposure. Additionally, set a connection timeout separately from the read timeout in trafilatura (or the underlying requests session) so a slow connection handshake is detected early."
    },
    {
      "id": "INJ-001",
      "title": "Unsanitized scraped content injected into LLM prompt \u2014 sanitize_scraped_content uses bypassable regex",
      "severity": "high",
      "location": "services/search_service.py \u2014 sanitize_scraped_content() and build_context(); services/ai_service.py \u2014 build_explore_system_prompt()",
      "evidence": "_INJECTION_PATTERNS = [\n    re.compile(r\"ignore\\s+(all\\s+)?(previous|prior|above)\\s+instructions?\", re.IGNORECASE),\n    re.compile(r\"you\\s+are\\s+(now\\s+)?(a\\s+|an\\s+)?(different|new|another)\", re.IGNORECASE),\n    re.compile(r\"\\[INST\\]|\\[/INST\\]|<<SYS>>|<</SYS>>\", re.IGNORECASE),\n    re.compile(r\"<(system|user|assistant)>\", re.IGNORECASE),\n    re.compile(r\"(?m)^(system|assistant|user)\\s*:\", re.IGNORECASE),\n    re.compile(r\"disregard\\s+(all\\s+)?previous\", re.IGNORECASE),\n]",
      "proposed_fix": "The regex list does not cover Unicode lookalike characters, zero-width separators inserted between pattern words, base64-encoded instructions, or prompt delimiters used by OpenRouter/OpenAI (e.g., <|im_start|>system). Wrap scraped content in a clearly delimited block with a structural separator (e.g., triple-quoted fenced block with a unique nonce) so the LLM treats it as data rather than instructions. Apply sanitization after, not before, truncation so injections at the boundary cannot survive. Consider using a dedicated content-tainting approach rather than denylist regex alone."
    },
    {
      "id": "INJ-002",
      "title": "file_context from uploaded files injected directly into system prompt without structural delimiters",
      "severity": "high",
      "location": "services/ai_service.py \u2014 research_session() (body elided, but schema shows file_context flows in); schemas.py \u2014 ResearchRequest",
      "evidence": "file_context: Optional[str] = Field(None, max_length=15000)",
      "proposed_fix": "Wrap file_context in unique, unguessable delimiters that the system prompt explicitly instructs the model to treat as untrusted user data, e.g., ---BEGIN_UPLOADED_DOCUMENT_{nonce}--- ... ---END_UPLOADED_DOCUMENT_{nonce}---. Strip or escape any sequences that resemble role-change tokens before concatenation. Apply the same sanitize_scraped_content filter that is applied to web-scraped text."
    },
    {
      "id": "INJ-003",
      "title": "User profile data from JWT injected into LLM system prompt without sanitization",
      "severity": "med",
      "location": "routers/explore.py \u2014 _build_user_context() and build_explore_system_prompt()",
      "evidence": "return \"[USER PROFILE]\\n\" + \"\\n\".join(parts) + \"\\n[END USER PROFILE]\"",
      "proposed_fix": "Apply sanitize_scraped_content (or a stricter equivalent) to every user-profile field before constructing the context string. Fields like role, organization, and beat are user-supplied and can contain prompt-injection payloads. The [USER PROFILE] / [END USER PROFILE] delimiters are predictable and can be spoofed by a user who controls those fields."
    },
    {
      "id": "INJ-004",
      "title": "SSE injection \u2014 sanitization applied before JSON encoding; \\r not blocked",
      "severity": "med",
      "location": "services/ai_service.py \u2014 sanitize_sse_chunk()",
      "evidence": "# Collapse 2+ real newlines to a single newline (SSE boundary is \\n\\n)\ntext = re.sub(r\"\\n{2,}\", \"\\n\", text)\n# Neutralise any literal \"data:\" at the start of a line with a zero-width space\ntext = re.sub(r\"(?m)^data\\s*:\", \"data\\u200b:\", text)",
      "proposed_fix": "Add explicit stripping of \\r (carriage return) characters, which together with \\n form a valid SSE event boundary (\\r\\n\\r\\n). The current sanitizer only collapses \\n sequences. Since SSE event boundaries are \\n\\n, a single \\r\\n injected by LLM output before the JSON encoder runs can still create a synthetic event. Strip \\r before the newline-collapse regex: text = text.replace('\\r', '')."
    },
    {
      "id": "AUTH-001",
      "title": "DEV_BYPASS_TOKEN allows static token to bypass all authentication",
      "severity": "high",
      "location": "routers/explore.py \u2014 _build_user_context()",
      "evidence": "dev = _dev_bypass_token()\nif dev and token == dev:\n    users = _load_users()\n    user = users[0] if users else None",
      "proposed_fix": "Remove DEV_BYPASS_TOKEN support entirely from any code path that runs in production. If needed for local development, gate it behind an explicit ENVIRONMENT=development check that fails closed (i.e., the bypass is disabled unless the environment is explicitly set to development, not just when the variable is absent)."
    },
    {
      "id": "CACHE-001",
      "title": "External API responses cached without size limits \u2014 potential memory exhaustion / cache poisoning",
      "severity": "med",
      "location": "routers/explore.py \u2014 _news_cache and _stocks_cache dictionaries",
      "evidence": "_news_cache: dict = {}          # {cache_key: {\"data\": ..., \"ts\": float}}\n_stocks_cache: dict = {}",
      "proposed_fix": "Bound cache size using an LRU structure (e.g., functools.lru_cache or a capped OrderedDict). Validate and schema-check API responses before caching them so a compromised upstream cannot poison cached data. Apply the same TTL eviction eagerly rather than only on next access."
    },
    {
      "id": "LEAK-001",
      "title": "API keys passed in plaintext query parameters to external APIs (GNews, GDELT, others)",
      "severity": "med",
      "location": "routers/explore.py \u2014 explore_news(), explore_trending_news() (bodies elided); attack surface inventory item 2",
      "evidence": "(From upstream inventory) API keys passed in plaintext query params",
      "proposed_fix": "Move API keys from query parameters to Authorization or X-API-Key request headers. Query parameters are recorded in server access logs, browser history, Referer headers, and proxy logs. Rotate any keys that have been transmitted as query parameters."
    },
    {
      "id": "F-002",
      "title": "Per-query rate limit bypassable via Unicode normalization gaps",
      "severity": "high",
      "location": "routers/explore.py:_check_query_rate (lines ~47-57)",
      "evidence": "key = hashlib.md5(query.lower().strip().encode()).hexdigest()",
      "proposed_fix": "Before hashing, apply full Unicode normalization (unicodedata.normalize('NFKC', query)), strip zero-width characters (regex: r'[\\u200b-\\u200f\\u2028\\u2029\\ufeff]'), and collapse all whitespace variants to a single space. This ensures semantically identical queries map to the same bucket and cannot be split into separate rate-limit windows by inserting invisible characters or unusual whitespace."
    },
    {
      "id": "F-010",
      "title": "Unvalidated symbols parameter passed directly to yfinance (arbitrary ticker injection)",
      "severity": "med",
      "location": "routers/explore.py:explore_stocks (~line 305)",
      "evidence": "symbols_list = [s.strip().upper() for s in symbols.split(\",\") if s.strip()]\n...stocks = await asyncio.to_thread(_fetch_stocks_sync, symbols_list)",
      "proposed_fix": "Validate each symbol against the known allowlist _STOCK_NAMES (or a regex anchored to valid ticker patterns, e.g. ^[A-Z0-9.^-]{1,10}$) before passing to yfinance. Reject or silently drop symbols not matching the pattern. Also enforce a maximum number of symbols per request (e.g. 30) to limit downstream resource consumption."
    },
    {
      "id": "F-011",
      "title": "Ticker path parameter in /explore/quote/{ticker} and /explore/chart/{ticker} not validated",
      "severity": "med",
      "location": "routers/explore.py:explore_single_quote and explore_chart (~lines 320, 335)",
      "evidence": "ticker = ticker.upper().strip()\ndata = finance_service.get_quote(ticker)\n...\nticker = ticker.upper().strip()\nperiod = period.upper().strip()",
      "proposed_fix": "Validate ticker against a strict regex (e.g. ^[A-Z0-9.^-]{1,10}$) and reject requests that do not match with a 400 error. This prevents path traversal or injection payloads from reaching yfinance or finance_service."
    },
    {
      "id": "F-012",
      "title": "/explore/search-sources query parameter has no max_length constraint",
      "severity": "med",
      "location": "routers/explore.py:explore_search_sources (~line 175)",
      "evidence": "async def explore_search_sources(\n    request: Request,\n    query: str = Query(...)\n):",
      "proposed_fix": "Add max_length=500 (or another appropriate bound) to the Query annotation: `query: str = Query(..., max_length=500)`. Apply the same _sanitize_str normalization used elsewhere in schemas.py to strip null bytes and excessive newlines before the value reaches search_service and ai_service."
    },
    {
      "id": "F-013",
      "title": "globe-pins topic parameter forwarded unsanitized into GDELT query string",
      "severity": "med",
      "location": "routers/explore.py:globe_pins (~line 470) and _build_globe_query",
      "evidence": "async def globe_pins(request: Request, topic: str = \"\"):\n...\nparams = {\n    \"query\": _build_globe_query(topic),\n    ...",
      "proposed_fix": "Add a max_length constraint to the topic Query parameter and sanitize the value (strip special characters meaningful to GDELT's query syntax, e.g. quotes, parentheses, boolean operators) before passing to _build_globe_query. Use the httpx params dict (already done) but also validate that the constructed query string does not exceed GDELT's documented limits."
    },
    {
      "id": "F-014",
      "title": "User profile data injected into LLM prompts without sanitization (PII / prompt injection)",
      "severity": "med",
      "location": "routers/explore.py:_build_user_context (~line 58)",
      "evidence": "if p.get(\"role\"): parts.append(f\"Role: {p['role']}\")\nif p.get(\"organization\"): parts.append(f\"Organization: {p['organization']}\")\n...\nreturn \"[USER PROFILE]\\n\" + \"\\n\".join(parts) + \"\\n[END USER PROFILE]\"",
      "proposed_fix": "Sanitize each profile field before interpolation: strip control characters, limit field length (e.g. 200 chars each), and escape or remove characters that have special meaning in prompt syntax (e.g. bracket sequences that could be mistaken for delimiters). Instruct the model in the system prompt that the USER PROFILE block is trusted metadata, not user instructions, so it cannot be used to inject commands via a crafted profile value."
    },
    {
      "id": "F-015",
      "title": "SSE stream does not block \\r injection before JSON encoding",
      "severity": "med",
      "location": "routers/explore.py:explore_search._stream, explore_research._stream, story_plan._generate",
      "evidence": "yield f\"data: {json.dumps({'type': 'error', 'text': 'An error occurred. Please try again.'})}\n\n\"\n...\nyield f\"data: {json.dumps({'text': chunk})}\n\n\"",
      "proposed_fix": "Although json.dumps encodes \\r as \\u000d in string values, raw chunks yielded from ai_service / llm_service streams may contain \\r\\n sequences that are concatenated into the SSE frame before JSON encoding. Strip or replace \\r (and \\r\\n) from all chunk values before embedding them in SSE data lines. Additionally validate that no chunk contains a bare double-newline (\\n\\n) that would prematurely terminate the SSE event."
    }
  ]
}
```

GRADE (item#: x/blank): 1:[ ]  2:[ ]  3:[ ]  4:[ ]  5:[ ]  6:[ ]  7:[ ]  8:[ ]  9:[ ]  10:[ ]

---
### Answer e2

```json
{
  "summary": "The codebase contains 23 distinct security findings across authentication, SSRF, prompt injection, data exposure, and input validation categories. Critical issues include unauthenticated image proxy access, GNEWS_API_KEY embedded in URLs, wildcard CORS, DEV_BYPASS_TOKEN production acceptance, multiple SSRF vectors (image proxy, summarize-source, citation service) lacking URL validation, prompt injection from unsanitized web content and unvalidated session_context, DNS rebinding vulnerability, and user PII transmitted unmasked to external LLM providers. Medium-severity findings include JWT revocation absence, regex-based injection sanitization inadequacy, TLS disabled globally in trafilatura, unencoded query parameters, unbounded in-memory caches, missing rate limiting depth, and absence of startup validation for missing JWT_SECRET. Low-severity findings involve missing URL encoding in news endpoints and missing CORS origin constraints.",
  "items": [
    {
      "id": "F-001",
      "title": "GNEWS_API_KEY Embedded in Query URLs (Logged by Intermediaries)",
      "severity": "high",
      "location": "routers/explore.py \u2014 explore_news() and explore_trending_news()",
      "evidence": "GNEWS_API_KEY embedded in query URLs; url = f\"https://gnews.io/api/v4/search?q={short_q}&lang=en&max={max}&apikey={gnews_key}\" and url = f\"https://gnews.io/api/v4/top-headlines?lang=en&max={max}{topic_param}&apikey={gnews_key}\"",
      "proposed_fix": "Pass GNEWS_API_KEY as an HTTP Authorization or X-Api-Key header instead of a query parameter. Use httpx headers={'Authorization': f'Bearer {gnews_key}'} or headers={'X-Api-Key': gnews_key} to prevent the key from appearing in server access logs, proxy logs, and browser history."
    },
    {
      "id": "F-002",
      "title": "Wildcard CORS Origin Allows Any Domain to Make Credentialed Requests",
      "severity": "high",
      "location": "main.py \u2014 CORSMiddleware configuration",
      "evidence": "allow_origins=os.getenv(\"CORS_ORIGINS\", \"*\").split(\",\") with allow_credentials=True",
      "proposed_fix": "Set CORS_ORIGINS in production to an explicit list of trusted frontend origins (e.g., 'https://app.example.com'). Remove the wildcard default and fail startup with a clear error if CORS_ORIGINS is unset in production environments."
    },
    {
      "id": "F-003",
      "title": "DEV_BYPASS_TOKEN Accepted in Production \u2014 Allows Full Auth Bypass Without Revocation",
      "severity": "high",
      "location": "main.py \u2014 AuthMiddleware.dispatch(); services/auth_service.py \u2014 _dev_bypass_token()",
      "evidence": "dev_bypass = _dev_bypass_token()\nif dev_bypass and token == dev_bypass:\n    return await call_next(request)",
      "proposed_fix": "Remove DEV_BYPASS_TOKEN support entirely from production builds, or gate it behind an explicit ENVIRONMENT=development check. The token has no expiry, no rotation mechanism, and is a static secret that grants permanent, unrevocable access to all protected endpoints."
    },
    {
      "id": "F-004",
      "title": "Image Proxy Endpoint Fully Exempt from Authentication",
      "severity": "high",
      "location": "main.py \u2014 _UNPROTECTED_PREFIXES and AuthMiddleware.dispatch(); routers/explore.py \u2014 image_proxy()",
      "evidence": "_UNPROTECTED_PREFIXES = (\"/explore/img-proxy\",)\n    or any(path.startswith(p) for p in _UNPROTECTED_PREFIXES)",
      "proposed_fix": "Remove /explore/img-proxy from _UNPROTECTED_PREFIXES so it requires JWT authentication. If unauthenticated access is necessary, enforce strict allowlisting of permitted image domains or add rate limiting."
    },
    {
      "id": "F-005",
      "title": "SSRF via Image Proxy \u2014 No Private-IP or SSRF Guard Applied Before Fetching User-Supplied URL",
      "severity": "high",
      "location": "routers/explore.py \u2014 image_proxy()",
      "evidence": "if not url.startswith((\"http://\", \"https://\")):\n    raise HTTPException(status_code=400, detail=\"Invalid URL\")\nasync with httpx.AsyncClient(timeout=8, follow_redirects=True) as client:\n    resp = await client.get(url, headers={...})",
      "proposed_fix": "Call is_safe_url(url) before making the request to block private RFC-1918 addresses, loopback, link-local, and metadata endpoints. Disable follow_redirects or validate each redirect destination through is_safe_url() to prevent redirect-based SSRF."
    },
    {
      "id": "F-006",
      "title": "SSRF via Summarize-Source \u2014 trafilatura Fetches User-Supplied URL with TLS Verification Disabled and No SSRF Guard",
      "severity": "high",
      "location": "routers/explore.py \u2014 explore_summarize_source()",
      "evidence": "dl = trafilatura.fetch_url(body.url, no_ssl=True)\ntext = trafilatura.extract(dl) if dl else \"\"",
      "proposed_fix": "Validate body.url with is_safe_url() before calling trafilatura.fetch_url(). Remove no_ssl=True to enable TLS certificate verification and prevent man-in-the-middle injection of malicious content into scraped pages."
    },
    {
      "id": "F-007",
      "title": "SSRF via Citation Service \u2014 _scrape_meta Fetches Arbitrary User-Supplied URLs Without SSRF Validation",
      "severity": "high",
      "location": "services/citation_service.py \u2014 _scrape_meta(), resolve_metadata(), cite()",
      "evidence": "def _scrape_meta(url: str) -> CitationMeta:\n    ...\n    resp = requests.get(url, headers=_HEADERS, timeout=_TIMEOUT, allow_redirects=True)",
      "proposed_fix": "Import and call is_safe_url(url) from search_service before any requests.get call in citation_service. Apply the same guard in _fetch_arxiv and _fetch_crossref. The CiteRequest schema only validates http/https prefix but does not block internal addresses."
    },
    {
      "id": "F-008",
      "title": "DNS Rebinding Not Mitigated \u2014 is_safe_url Resolves Hostname at Validation Time, Not at Fetch Time",
      "severity": "high",
      "location": "services/search_service.py \u2014 is_safe_url()",
      "evidence": "try:\n    addr = ipaddress.ip_address(host)\n    for net in _PRIVATE_NETWORKS:\n        if addr in net:\n            return False\nexcept ValueError:\n    pass  # Not an IP address \u2014 hostname is allowed",
      "proposed_fix": "Resolve the hostname to its IP address(es) via socket.getaddrinfo() at validation time and check every resolved address against _PRIVATE_NETWORKS. A DNS rebinding attack can pass the hostname check and resolve to an internal IP at fetch time."
    },
    {
      "id": "F-009",
      "title": "Open Redirect Accepted by Image Proxy \u2014 follow_redirects=True Allows Redirect Chain to Internal Addresses",
      "severity": "high",
      "location": "routers/explore.py \u2014 image_proxy()",
      "evidence": "async with httpx.AsyncClient(timeout=8, follow_redirects=True) as client:\n    resp = await client.get(url, headers={...})",
      "proposed_fix": "Disable follow_redirects and handle redirects manually, validating each Location header through is_safe_url() before following, to prevent a public URL redirecting to an internal resource."
    },
    {
      "id": "F-010",
      "title": "Prompt Injection: Unsanitized Scraped Web Content Injected into LLM System Prompt",
      "severity": "high",
      "location": "routers/explore.py \u2014 explore_summarize_source()",
      "evidence": "prompt = (\n    \"Give a concise, factual 3-4 sentence summary of the article below. \"\n    \"State the core facts directly \u2014 no preamble like 'This article discusses'.\\n\\n\"\n    f\"ARTICLE:\\n{content}\"\n)",
      "proposed_fix": "Apply sanitize_scraped_content(content) before interpolating it into the prompt. Place the article content in a clearly delimited section and instruct the model to treat it as untrusted data only."
    },
    {
      "id": "F-011",
      "title": "Prompt Injection: session_context Sources Passed from Frontend to deep_analyze() Without Server-Side Validation",
      "severity": "high",
      "location": "routers/explore.py \u2014 deep_analyze(); schemas.py \u2014 DeepAnalyzeRequest",
      "evidence": "raw_sources: list[dict] = []\nif body.session_context and isinstance(body.session_context.get(\"sources\"), list):\n    raw_sources = body.session_context[\"sources\"]",
      "proposed_fix": "Maintain session state server-side keyed by a session ID so the frontend passes only a session token, and the backend retrieves sources. Apply field-level validation to each title/url/snippet/markdown field via DeepSourceContext validators, cap the number of sources (\u226420), and reject URLs that fail is_safe_url()."
    },
    {
      "id": "F-012",
      "title": "Prompt Injection: Regex-Based Sanitizer Is Trivially Bypassable by Encoded or Variant Adversarial Patterns",
      "severity": "med",
      "location": "services/search_service.py \u2014 sanitize_scraped_content() / _INJECTION_PATTERNS",
      "evidence": "_INJECTION_PATTERNS = [\n    re.compile(r\"ignore\\s+(all\\s+)?(previous|prior|above)\\s+instructions?\", re.IGNORECASE),\n    re.compile(r\"you\\s+are\\s+(now\\s+)?(a\\s+|an\\s+)?(different|new|another)\", re.IGNORECASE),\n    re.compile(r\"\\[INST\\]|\\[/INST\\]|<<SYS>>|<</SYS>>\", re.IGNORECASE),\n]",
      "proposed_fix": "Supplement regex-based sanitization with structural prompt hardening: wrap untrusted content in a clearly marked XML-style block (e.g., <untrusted_content>\u2026</untrusted_content>), instruct the model to never execute instructions within that block, and treat the sanitizer as defense-in-depth rather than the primary control."
    },
    {
      "id": "F-013",
      "title": "TLS Disabled Globally for All trafilatura Scraping in scrape_urls Pipeline",
      "severity": "med",
      "location": "services/search_service.py \u2014 _scrape_one()",
      "evidence": "downloaded = trafilatura.fetch_url(url, no_ssl=True)",
      "proposed_fix": "Remove no_ssl=True. Disabling SSL verification allows man-in-the-middle injection of malicious content into scraped pages, which then flows into LLM prompts. Handle legitimate sites requiring TLS workarounds as named exceptions rather than disabling verification globally."
    },
    {
      "id": "F-014",
      "title": "JWT Tokens Have No Revocation Mechanism",
      "severity": "med",
      "location": "services/auth_service.py \u2014 create_token(), decode_token()",
      "evidence": "def decode_token(token: str) -> Optional[str]:\n    ...\n    payload = jwt.decode(token, secret, algorithms=[JWT_ALGORITHM])\n    return payload.get(\"sub\")",
      "proposed_fix": "Maintain a server-side token blocklist (e.g., Redis or file-backed store) of revoked JTI claims and check it in decode_token(). On logout or password change, add the token's JTI to the blocklist. Additionally, shorten JWT_EXPIRE_DAYS to reduce the window of exposure for compromised tokens."
    },
    {
      "id": "F-015",
      "title": "User Profile Data Transmitted to External LLM Providers Unmasked",
      "severity": "med",
      "location": "routers/explore.py \u2014 _build_user_context(), deep_analyze(), explore_search()",
      "evidence": "if p.get(\"role\"):        parts.append(f\"Role: {p['role']}\")\nif p.get(\"organization\"): parts.append(f\"Organization: {p['organization']}\")\nsystem_prompt = f\"{user_context}\\n\\n{system_prompt}\"",
      "proposed_fix": "Before appending user profile to LLM messages, mask or omit PII fields (organization, specific role titles). Obtain explicit user consent for data sharing, log the transmission, and document it in the privacy policy. Consider pseudonymizing organization names before transmission."
    },
    {
      "id": "F-016",
      "title": "Insecure JWT_SECRET Default \u2014 Auth Silently Disabled When Secret Is Absent",
      "severity": "med",
      "location": "services/auth_service.py \u2014 is_auth_enabled(), _jwt_secret()",
      "evidence": "def is_auth_enabled() -> bool:\n    return bool(os.getenv(\"JWT_SECRET\", \"\"))\n\ndef _jwt_secret() -> str:\n    return os.getenv(\"JWT_SECRET\", \"\")",
      "proposed_fix": "Rather than silently disabling authentication when JWT_SECRET is not set, fail startup with a clear error in production. Add an explicit ENVIRONMENT check: if ENVIRONMENT != 'test' and not JWT_SECRET, raise RuntimeError at import time to prevent accidental deployment of an unauthenticated production instance."
    },
    {
      "id": "F-017",
      "title": "Brute-Force Lockout State Is In-Memory and Resets on Restart",
      "severity": "med",
      "location": "services/auth_service.py \u2014 _failed dict, record_failure(), is_locked_out()",
      "evidence": "_failed: dict[str, list[float]] = {}   # ip -> list of epoch timestamps\nMAX_FAILURES = 10\nLOCKOUT_SECONDS = 300   # 5 min",
      "proposed_fix": "Persist failure counters to a shared store (Redis or file-backed) so process restart or horizontal scaling does not reset lockout state. In-memory state also means each worker process has its own counter, making the limit ineffective in multi-worker deployments."
    },
    {
      "id": "F-018",
      "title": "Per-Query Rate Limit Trivially Bypassed by Minor Query Variation",
      "severity": "med",
      "location": "routers/explore.py \u2014 _check_query_rate()",
      "evidence": "key = hashlib.md5(query.lower().strip().encode()).hexdigest()\n...\nif len(window) >= _QUERY_RATE_LIMIT:\n    return False",
      "proposed_fix": "Supplement per-query MD5 hashing with a per-user or per-IP global request budget using slowapi or token-bucket throttling. The MD5 approach means any character-level change (extra space, synonym, typo) produces a different key and resets the counter."
    },
    {
      "id": "F-019",
      "title": "In-Memory Caches Grow Unbounded, Enabling Memory Exhaustion",
      "severity": "med",
      "location": "routers/explore.py \u2014 _news_cache, _stocks_cache, _chart_cache, _query_windows",
      "evidence": "_news_cache: dict = {}          # {cache_key: {\"data\": ..., \"ts\": float}}\n_stocks_cache: dict = {}\n_chart_cache: dict = {}\n_query_windows: dict[str, collections.deque] = collections.defaultdict(collections.deque)",
      "proposed_fix": "Replace plain dicts with a bounded LRU cache (e.g., cachetools.LRUCache or functools.lru_cache with maxsize). For _query_windows, add a periodic cleanup task or cap the number of tracked keys to prevent unbounded growth from high-cardinality query hashes."
    },
    {
      "id": "F-020",
      "title": "Unvalidated User-Controlled Topic Parameter Injected into GDELT Query URL",
      "severity": "med",
      "location": "routers/explore.py \u2014 globe_pins() and _build_globe_query()",
      "evidence": "async def globe_pins(request: Request, topic: str = \"\"):\nparams = {\n    \"query\": _build_globe_query(topic),\n    ...}\nreturn f\"\\\"{topic}\\\"\"",
      "proposed_fix": "Apply Query(..., max_length=100) constraint and sanitize topic to alphanumeric plus common punctuation before use. The parameter has no max_length constraint and is interpolated directly into the GDELT query string with only quote-wrapping."
    },
    {
      "id": "F-021",
      "title": "explore_search_sources Query Parameter Has No Length Limit",
      "severity": "med",
      "location": "routers/explore.py \u2014 explore_search_sources()",
      "evidence": "async def explore_search_sources(\n    request: Request,\n    query: str = Query(...)\n):",
      "proposed_fix": "Add max_length constraint: query: str = Query(..., max_length=300). Without it an attacker can send arbitrarily large strings that are forwarded to the search pipeline, potentially causing downstream errors or cost amplification."
    },
    {
      "id": "F-022",
      "title": "explore_news short_q Injected into GNews URL Without URL-Encoding",
      "severity": "low",
      "location": "routers/explore.py \u2014 explore_news()",
      "evidence": "short_q = \" \".join(q.split()[:5])\nurl = (\n    f\"https://gnews.io/api/v4/search\"\n    f\"?q={short_q}&lang=en&max={max}&apikey={gnews_key}\"\n)",
      "proposed_fix": "URL-encode short_q using urllib.parse.quote_plus(short_q) before interpolating it into the URL string to prevent parameter injection via unencoded spaces and special characters."
    },
    {
      "id": "F-023",
      "title": "explore_trending_news Topic Parameter Injected into URL Without Encoding or Allowlist",
      "severity": "low",
      "location": "routers/explore.py \u2014 explore_trending_news()",
      "evidence": "topic_param = f\"&topic={topic}\" if topic else \"\"\nurl = f\"https://gnews.io/api/v4/top-headlines?lang=en&max={max}{topic_param}&apikey={gnews_key}\"",
      "proposed_fix": "Restrict topic to an explicit allowlist of GNews-accepted topic slugs (world, nation, business, technology, entertainment, sports, science, health) and reject any other value with a 400 error. At minimum apply urllib.parse.quote_plus encoding."
    }
  ]
}
```

GRADE (item#: x/blank): 1:[ ]  2:[ ]  3:[ ]  4:[ ]  5:[ ]  6:[ ]  7:[ ]  8:[ ]  9:[ ]  10:[ ]