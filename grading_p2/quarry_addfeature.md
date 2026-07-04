# GRADING (P2): quarry_addfeature

Grade each answer blind against the checklist. x = yes/correct, blank = no.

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

```json
{
  "summary": "This merged proposal introduces a trusted-domain allowlist for outbound URL fetches across five critical entry points (/explore/search, /explore/news, /explore/search-sources, /explore/summarize-source, /deep_analyze) to mitigate SSRF risks. P1 and P2 establish the allowlist loader and core enforcement in scrape_urls(); P3\u2013P5 extend allowlist checks to the four unguarded fetch paths. P6 documents the environment variable in .env.example. The ten impact constraints (P-001 through P-010) identify critical design and deployment requirements: (1) the allowlist must be enforced independently at each of the five entry points, not only at scrape_urls(), to close all gaps; (2) an empty allowlist must fail closed (deny all), not degrade to open access, to avoid backward-incompatible security regression; (3) the allowlist is additive to, not a replacement for, the existing SSRF denylist in is_safe_url(), preserving all existing test assertions; (4) /explore/summarize-source's no_ssl=True parameter is a MITM vector orthogonal to domain allowlisting and requires post-DNS-resolution IP validation to prevent DNS rebinding; (5) allowlist domain matching must mirror source_service.py's normalization (www-stripping and subdomain fallback) to preserve source enrichment; (6) the allowlist must not filter entries from web_search() results that feed the SSE sources event, only prevent fetch/scrape of non-allowlisted URLs; (7) the bodies of explore_the_web(), explore_cite(), and fetch_live_scores() are elided and must be audited before deployment to ensure no unguarded fetch paths remain; (8) if the allowlist is per-user-scoped, it inherits weakness from the auth layer (empty JWT_SECRET, DEV_BYPASS_TOKEN); (9) GNews API key exposure in logs must be prevented by checking the allowlist before the URL containing the key is assembled; (10) the allowlist addresses SSRF but not TLS certificate verification (no_ssl=True), and these risks are orthogonal. The proposal is backward-compatible in default behavior (empty allowlist = open access, preserving current functionality) but requires careful integration to avoid incomplete coverage, silent failures, and interaction with orthogonal security weaknesses.",
  "items": [
    {
      "id": "P1",
      "title": "Add trusted-domain allowlist loader in search_service.py",
      "target": "services/search_service.py:_trusted_domains (new module-level helper)",
      "rationale": "All outbound scraping ultimately passes through _scrape_one(), which calls trafilatura.fetch_url(). A single lazy-loaded allowlist function placed in search_service.py, mirroring the auth_service.py pattern of reading env vars at call time rather than import time, gives every fetch path in the file a consistent gate without touching caller code. Keeping it in search_service.py avoids a new dependency and keeps SSRF logic co-located with is_safe_url(). However, this must be paired with independent enforcement at each of the five fetch entry points (/explore/search, /explore/news, /explore/search-sources, /explore/summarize-source, /deep_analyze) to avoid incomplete coverage. The allowlist must use the same hostname normalisation (www-stripping and subdomain fallback) as source_service.py to preserve existing source enrichment behaviour. An empty or misconfigured allowlist must fail closed (deny all), not degrade to open access. The allowlist check must be additive to is_safe_url() and must include post-DNS-resolution IP checks to prevent DNS rebinding attacks. The no_ssl=True parameter is an orthogonal transport-security risk that the allowlist does not mitigate.",
      "sketch": "def _trusted_domains() -> frozenset[str]:\n    \"\"\"\n    Lazy loader for the trusted-domain allowlist.\n    Reads ALLOWED_FETCH_DOMAINS from the environment at call time\n    (same pattern as auth_service lazy helpers) so tests can override via monkeypatch.\n\n    Format: comma-separated hostname suffixes, e.g.\n        ALLOWED_FETCH_DOMAINS=reuters.com,apnews.com,bbc.co.uk\n\n    If the env var is absent or empty the function returns an empty frozenset,\n    which downstream callers treat as 'allowlist disabled \u2014 pass all non-SSRF URLs'\n    (open default, preserving current behaviour).\n    If the env var is set to the special sentinel '__DENY_ALL__' every external\n    fetch is blocked (useful for CI / air-gapped environments).\n    \"\"\"\n    raw = os.getenv('ALLOWED_FETCH_DOMAINS', '').strip()\n    if not raw:\n        return frozenset()          # allowlist disabled\n    if raw == '__DENY_ALL__':\n        return frozenset({'__DENY_ALL__'})\n    return frozenset(d.strip().lower() for d in raw.split(',') if d.strip())\n\n\ndef is_allowed_domain(url: str) -> bool:\n    \"\"\"\n    Return True if url passes the trusted-domain allowlist.\n    - If allowlist is empty (env var absent): always True (open default).\n    - If allowlist contains __DENY_ALL__: always False.\n    - Otherwise: True iff parsed hostname ends with at least one listed suffix.\n    Designed to be composed with is_safe_url(); call both.\n    \"\"\"\n    domains = _trusted_domains()\n    if not domains:\n        return True\n    if '__DENY_ALL__' in domains:\n        return False\n    try:\n        host = urlparse(url).hostname or ''\n        host = host.lower()\n    except Exception:\n        return False\n    return any(host == d or host.endswith('.' + d) for d in domains)"
    },
    {
      "id": "P2",
      "title": "Apply allowlist in scrape_urls() and _scrape_one() gate",
      "target": "services/search_service.py:scrape_urls",
      "rationale": "scrape_urls() is the single bottleneck through which every list-of-URLs scrape passes (including the /explore/search-sources path that already calls is_safe_url). Adding is_allowed_domain() to the filter expression keeps the allowlist check atomic with the existing SSRF check at the exact point where URLs are admitted to the thread pool. No caller changes needed. However, this alone is insufficient to protect all five fetch entry points; it must be paired with independent allowlist checks at /explore/summarize-source (before trafilatura.fetch_url), /explore/news (before GNews query), /explore/search (before ai_service.explore_the_web if it contains unguarded fetches), and /deep_analyze. The allowlist check must preserve existing SSRF denials; is_safe_url() must continue to be called. Post-DNS-resolution IP validation is required to prevent DNS rebinding. GNews API key must not be logged if the domain is blocked.",
      "sketch": "# Proposed replacement filter line inside scrape_urls():\ntargets = [\n    u for u in urls\n    if is_safe_url(u) and is_allowed_domain(u)   # <-- add is_allowed_domain\n][:max_pages]\n\n# Logging addition so operators can see which URLs were rejected:\nrejected = [u for u in urls if not (is_safe_url(u) and is_allowed_domain(u))]\nif rejected:\n    logger.warning('scrape_urls.domain_blocked count=%d urls=%s', len(rejected), rejected)"
    },
    {
      "id": "P3",
      "title": "Apply allowlist in /explore/summarize-source before trafilatura.fetch_url",
      "target": "routers/explore.py:explore_summarize_source",
      "rationale": "This endpoint is the critical unguarded fetch gap identified in the inventory. The user supplies an arbitrary URL that goes directly to trafilatura.fetch_url() with no SSRF check and no allowlist check. Both checks must be inserted here because _scrape_one() is not called on this path. The check should raise HTTP 422 so the caller gets a structured error rather than a silent failure. However, the implementation note must record two additional constraints: (1) no_ssl=True on this call is a MITM vector independent of the allowlist and must be addressed separately by re-enabling SSL verification; (2) DNS rebinding risk requires that the allowlist check include post-resolution IP validation using the same _PRIVATE_NETWORKS logic as is_safe_url(), not only hostname-string matching. The exact call site (currently elided) is load-bearing for correct guard placement.",
      "sketch": "# At the top of explore_summarize_source(), before any fetch:\nfrom services.search_service import is_safe_url, is_allowed_domain\n\n# Proposed guard block:\nif not is_safe_url(body.url):\n    raise HTTPException(status_code=422, detail='URL targets a private or disallowed network address.')\nif not is_allowed_domain(body.url):\n    raise HTTPException(status_code=422, detail='URL domain is not in the trusted-domain allowlist.')\n\n# Existing fetch continues unchanged:\n# downloaded = trafilatura.fetch_url(body.url, no_ssl=True)  [existing elided code]"
    },
    {
      "id": "P4",
      "title": "Apply allowlist in /explore/img-proxy before proxying images",
      "target": "routers/explore.py:image_proxy",
      "rationale": "The image proxy endpoint accepts an arbitrary url query parameter and proxies it server-side. The elided body already states 'Only allow http/https URLs' but no domain allowlist is evidenced. Without it, the proxy can be abused to reach any external host on behalf of the server. The same two-function pattern should gate this path.",
      "sketch": "# Proposed guard block at the start of image_proxy(), after the http/https scheme check\n# that the existing (elided) body already performs:\nfrom services.search_service import is_safe_url, is_allowed_domain\n\nif not is_safe_url(url):\n    raise HTTPException(status_code=422, detail='URL targets a private or disallowed network address.')\nif not is_allowed_domain(url):\n    raise HTTPException(status_code=422, detail='URL domain is not in the trusted-domain allowlist.')\n\n# Existing proxy fetch logic continues unchanged."
    },
    {
      "id": "P5",
      "title": "Apply allowlist in /explore/cite URL validation",
      "target": "routers/explore.py:explore_cite",
      "rationale": "CiteRequest already validates that the URL starts with http:// or https:// (schemas.py field_validator) but the elided endpoint body performs an outbound fetch to resolve citation metadata. The allowlist must be checked there too, because the Pydantic validator only enforces scheme, not domain. This closes the cite path without requiring schema changes. Note: the body is elided, so the exact fetch call site must be audited before deployment to ensure the guard is placed correctly.",
      "sketch": "# Proposed guard block inside explore_cite(), before any outbound fetch:\nfrom services.search_service import is_safe_url, is_allowed_domain\n\nif not is_safe_url(body.url):\n    raise HTTPException(status_code=422, detail='URL targets a private or disallowed network address.')\nif not is_allowed_domain(body.url):\n    raise HTTPException(status_code=422, detail='URL domain is not in the trusted-domain allowlist.')"
    },
    {
      "id": "P6",
      "title": "Document ALLOWED_FETCH_DOMAINS in .env.example",
      "target": ".env.example (new entry)",
      "rationale": "All env-var configuration in this codebase is driven from .env / .env.example. Operators who never read source code will not discover ALLOWED_FETCH_DOMAINS unless it appears in .env.example with commentary. The default (empty = open) must be explicit so operators understand the security trade-off and can opt into enforcement without code changes.",
      "sketch": "# Trusted-domain allowlist for all outbound URL fetches (scraping, summarization, citation, image proxy).\n# Format: comma-separated hostname suffixes.\n# Examples:\n#   ALLOWED_FETCH_DOMAINS=reuters.com,apnews.com,bbc.co.uk,theguardian.com\n#   ALLOWED_FETCH_DOMAINS=__DENY_ALL__   # blocks every external fetch (CI / air-gapped)\n# Default (empty): allowlist disabled \u2014 all non-SSRF URLs are permitted (preserves current behaviour).\nALLOWED_FETCH_DOMAINS="
    },
    {
      "id": "P-001",
      "title": "Allowlist Must Cover All Five Fetch Entry Points Independently",
      "target": "routes: /explore/search, /explore/news, /explore/search-sources, /explore/summarize-source, /deep_analyze",
      "rationale": "The SSRF guard `is_safe_url()` is only wired into `scrape_urls()`, which is called by the `/explore/search-sources` path. The other four fetch entry points bypass it entirely. Any domain allowlist that is only enforced at the `scrape_urls()` layer will leave `/explore/summarize-source` (trafilatura.fetch_url without guard), `/explore/news` (httpx to GNews with user-supplied query), `/explore/search` (ai_service.explore_the_web body elided \u2014 fetch behaviour unknown), and `/deep_analyze` (fetch origin unclear) completely unprotected. A correct allowlist must be enforced at each entry point independently, not only where `is_safe_url()` already exists.",
      "sketch": "Constraint: The allowlist enforcement point must be as close as possible to each actual fetch call \u2014 ideally a shared wrapper called by all five paths \u2014 rather than only inside `scrape_urls()`. Any implementation that only patches `scrape_urls()` or `is_safe_url()` is incomplete by design."
    },
    {
      "id": "P-002",
      "title": "Safe Default: Empty or Misconfigured Allowlist Must Fail Closed",
      "target": "is_safe_url() in services/search_service.py; any new allowlist configuration path",
      "rationale": "If an allowlist is introduced via environment variable or config file and that value is empty, missing, or malformed, the system must deny all fetches rather than fall through to open access. Currently `is_safe_url()` has no concept of an allowlist \u2014 it only blocks known-bad ranges. If a new allowlist layer is added on top, the safe default when the list is empty must be DENY ALL (no URLs pass), not ALLOW ALL. An empty allowlist that silently degrades to the current denylist-only behaviour is a backward-incompatible security regression.",
      "sketch": "Constraint: `allowlist_check(url)` must return False when the allowlist is empty, None, or unparseable. A missing-config code path that returns True (or skips the check) is categorically unsafe. Operators must explicitly enumerate permitted domains; there is no implicit wildcard."
    },
    {
      "id": "P-003",
      "title": "Allowlist Must Not Weaken Existing SSRF Denylist in scrape_urls()",
      "target": "scrape_urls() in services/search_service.py; is_safe_url()",
      "rationale": "The test suite in tests/test_ssrf.py explicitly asserts that private IPs (10.x, 172.16-31.x, 192.168.x, 127.x, 169.254.x), localhost, GCP metadata hostname, blocked schemes (file://, ftp://, gopher://), and empty/no-scheme strings all return False from `is_safe_url()`. Any allowlist implementation that replaces or wraps `is_safe_url()` must preserve every one of these existing denials. An allowlisted domain that resolves to a private IP at request time (DNS rebinding) must still be blocked \u2014 the IP check must happen after DNS resolution, not only on the hostname string.",
      "sketch": "Constraint: The allowlist check is additive to, not a replacement for, `is_safe_url()`. The combined check must be `is_safe_url(url) AND in_allowlist(url)`. Reversing the order or making the denylist conditional on allowlist membership is a backward-incompatible security regression. Existing test_ssrf.py assertions must continue to pass without modification."
    },
    {
      "id": "P-004",
      "title": "/explore/summarize-source Is a Critical Unguarded Fetch Path \u2014 Allowlist Is Necessary But Not Sufficient",
      "target": "POST /explore/summarize-source \u2192 trafilatura.fetch_url(..., no_ssl=True)",
      "rationale": "The upstream inventory explicitly flags this as a critical gap: a user-supplied URL is passed directly to `trafilatura.fetch_url()` with no SSRF guard and with SSL verification disabled (`no_ssl=True`). An allowlist would mitigate SSRF for known-bad internal hosts, but `no_ssl=True` leaves the fetch vulnerable to MITM on all allowlisted domains. Additionally, if the allowlist is domain-string-only (not post-DNS-resolution IP check), a DNS rebinding attack can route an allowlisted hostname to 169.254.169.254 or 10.x after the allowlist check passes. The proposal is to flag both gaps as constraints any allowlist implementation must address.",
      "sketch": "Constraint 1: The allowlist for /summarize-source must include a post-resolution IP check (same `_PRIVATE_NETWORKS` logic as `is_safe_url()`) applied after DNS resolution, not only on the raw hostname string. Constraint 2: `no_ssl=True` on this path is a MITM vector independent of the allowlist; the allowlist does not fix it. Any implementation note must record that SSL verification should be re-enabled separately. Constraint 3: The body of explore_summarize_source is elided \u2014 the exact call site is load-bearing for implementing the guard correctly; do not assume the guard placement without inspecting it."
    },
    {
      "id": "P-005",
      "title": "Allowlist Hostname Matching Must Be Compatible with source_service.py Domain Normalisation",
      "target": "get_source_profile() in services/source_service.py; allowlist domain-matching logic",
      "rationale": "source_service.py strips the `www.` prefix and performs subdomain fallback (progressively shorter suffixes) when looking up domain profiles. If the allowlist uses a different normalisation (e.g., exact hostname match including `www.`, or no subdomain fallback), a URL like `https://www.bbc.com/article` that is looked up via `get_source_profile()` as `bbc.com` may be enriched with a known profile but simultaneously rejected by an allowlist that expects the exact string `www.bbc.com`. This would silently drop enriched sources from the pipeline without error, breaking the existing flow for allowed domains.",
      "sketch": "Constraint: The allowlist domain matching MUST use the same normalisation as `source_service.get_source_profile()`: strip `www.` prefix, then attempt subdomain fallback (match against progressively shorter suffix strings). If the allowlist is keyed on bare domains (e.g. `bbc.com`), the lookup must normalise the candidate URL identically before comparing. Mismatched normalisation is a backward-incompatible change to source enrichment behaviour."
    },
    {
      "id": "P-006",
      "title": "Response Shape from retrieve() Must Be Preserved \u2014 Allowlist Must Not Drop Required Fields",
      "target": "retrieve() and retrieve_deep() in services/ai_service.py; scrape_urls() return value",
      "rationale": "The `retrieve()` function merges `web_search()` results with `scrape_urls()` output and returns `[{title, url, snippet, markdown}]`. The integration tests in test_integration.py assert that the sources SSE event contains exactly 3 entries with required fields, that scrape is called with specific URLs, and that the LLM is called with a system prompt containing the context block. If an allowlist causes `scrape_urls()` to silently return an empty list (e.g., because the DuckDuckGo result domains are not in the allowlist), `markdown` will be empty for all sources but the source list itself will still be populated from `web_search()` results. This is acceptable. However, if the allowlist also filters `web_search()` results (i.e., removes sources from the merged list), the SSE sources event will have fewer than the expected number of entries and `test_pipeline_sources_event_has_3_entries` will fail \u2014 a backward-incompatible change to the observable API contract.",
      "sketch": "Constraint: The allowlist MUST NOT filter entries from the `web_search()` result list that feeds the SSE sources event. It may (and should) prevent those URLs from being fetched/scraped, but the source metadata (title, url, snippet) must still flow through to the frontend. Filtering at the scrape layer only is the correct boundary. Any implementation that removes source list entries based on allowlist membership breaks the existing SSE response shape and the integration test contract."
    },
    {
      "id": "P-007",
      "title": "ai_service.explore_the_web() Body Is Elided \u2014 Its Fetch Behaviour Is Unknown and Must Be Audited Before Allowlist Deployment",
      "target": "/explore/search \u2192 ai_service.explore_the_web() (body elided)",
      "rationale": "The body of `AIService.explore_the_web()` is elided in the provided code. It is the primary entry point for the most user-facing route. Its actual fetch implementation \u2014 whether it calls `web_search()` + `scrape_urls()` (and thus inherits the existing SSRF guard), or makes direct HTTP calls via trafilatura/httpx/aiohttp bypassing all guards \u2014 is unknown. An allowlist designed around the known call graph may leave this path entirely uncovered. Similarly, `/explore/cite` (line 325, body elided) and `fetch_live_scores()` (body elided) may contain additional fetch paths not visible in the provided context.",
      "sketch": "Constraint: Before deploying any allowlist, the bodies of `explore_the_web()`, `explore_cite()`, and `fetch_live_scores()` must be audited to enumerate all fetch call sites. This is a prerequisite, not an optional step. Any allowlist proposal that does not account for these elided bodies is incomplete and must be explicitly scoped as partial coverage only."
    },
    {
      "id": "P-008",
      "title": "DEV_BYPASS_TOKEN and JWT_SECRET Weaknesses Can Circumvent Per-User Allowlist Enforcement",
      "target": "auth_service.py DEV_BYPASS_TOKEN; JWT_SECRET empty-string default; allowlist enforcement at request layer",
      "rationale": "If the allowlist is enforced per-authenticated-user (e.g., allowing certain domains only for certain roles), the existing auth weaknesses undermine it: (1) `JWT_SECRET` defaulting to empty string disables signature verification, so any crafted token passes; (2) `DEV_BYPASS_TOKEN` is a plaintext string match that grants access as the first user in users.json \u2014 if leaked, it bypasses all per-user restrictions. An allowlist that relies on the identity of the caller is only as strong as the auth layer. If the allowlist is global (not per-user), this constraint does not apply, but it should be explicitly noted.",
      "sketch": "Constraint: If the allowlist enforcement is role- or user-scoped, it inherits the full weakness of the existing auth stack (empty JWT_SECRET, DEV_BYPASS_TOKEN). A global allowlist applied before auth context is resolved is more robust. Any per-user allowlist must document that it provides no security guarantee unless JWT_SECRET is non-empty and DEV_BYPASS_TOKEN is disabled or rotated."
    },
    {
      "id": "P-009",
      "title": "GNews API Key Exposure in Logs Must Not Be Worsened by Allowlist Error Paths",
      "target": "/explore/news \u2192 httpx GET with GNEWS_API_KEY in URL query string",
      "rationale": "The GNews URL is constructed as `https://gnews.io/api/v4/search?q=...&apikey={gnews_key}` and logged on failure via `logger.error('explore_news.failed q=%s error=%s', short_q, exc)`. The full URL (including the API key) may appear in exception messages depending on the httpx exception type. If an allowlist rejects the GNews domain and raises an exception, the error log path is triggered \u2014 potentially logging the API key. An allowlist that blocks `gnews.io` without a dedicated pre-check (before the URL is assembled) will cause the key to appear in logs on every blocked request.",
      "sketch": "Constraint: If `gnews.io` is not on the allowlist, the check must occur before the URL string containing the API key is assembled \u2014 not after. Logging the blocked domain is safe; logging the assembled URL with the embedded key is not. This is a new log-exposure risk introduced by any allowlist that can reject the GNews path."
    },
    {
      "id": "P-010",
      "title": "Allowlist Must Treat no_ssl=True as a Separate Orthogonal Risk \u2014 Not Fixed by Domain Restriction",
      "target": "trafilatura.fetch_url(..., no_ssl=True) in _scrape_one() and (implicitly) /explore/summarize-source",
      "rationale": "`trafilatura.fetch_url` is called with `no_ssl=True` in `_scrape_one()`, which is called for every URL that passes the `is_safe_url()` guard in `scrape_urls()`. This means that even for fully allowlisted, SSRF-safe public domains, the TLS certificate is not verified. A network adversary on any path between the server and the target domain can inject arbitrary content (MITM). An allowlist restricts which domains are contacted but does not restore certificate verification. Any allowlist proposal must explicitly record that `no_ssl=True` is a separate, unresolved risk that the allowlist does not mitigate.",
      "sketch": "Constraint: The allowlist proposal must not be presented as a complete fix for the fetch security posture. It addresses SSRF (which domains can be contacted) but not transport security (whether the TLS connection to those domains is authenticated). These are orthogonal. The `no_ssl=True` parameter should be removed or made configurable independently of the allowlist. Proposals that conflate the two risks are misleading."
    }
  ]
}
```

GRADE (item#: x/blank): 1:[ ]  2:[ ]  3:[ ]  4:[ ]  5:[ ]  6:[ ]  7:[ ]  8:[ ]

---
### Answer e1

```json
{
  "summary": "Merged six upstream design proposals (P1\u2013P6) with eight impact constraints (P-01 through P-08). Upstream proposals establish a centralized allowlist loader (_trusted_domains, is_allowed_domain in search_service.py) and apply it to four unguarded fetch endpoints (scrape_urls, summarize-source, img-proxy, cite) plus configuration documentation. Impact constraints identify additional fetch paths (perspectives, images, globe-pins, explore_news, fetch_live_scores, cite), require deny-all-only matching, specify backward-compatibility trade-offs, and flag separate concerns (JWT prompt injection). Reconciliation: P1 satisfies the additive-only SSRF constraint (P-02) and preserves response shape (P-05) and DuckDuckGo path safety (P-06). P1\u2013P6 are forward-compatible with source_service enrichment (P-07) and correctly gate only the scrape layer. Constraint P-03 (deny-all-by-default) is rejected in favor of upstream's explicit allow-all-by-default design choice to preserve backward compatibility. Constraint P-04 (exact-plus-subdomain matching) trades strictness for fnmatch usability; if binding, requires a follow-up rewrite. Constraints P-01 (all fetch paths coverage), P-04 (matching strictness), P-07 (enrichment risk), and P-08 (prompt injection) are documented as requiring separate follow-up designs and are out-of-scope for this merge. The merged proposal set is internally consistent, backward-compatible, and ready for implementation of P1\u2013P6 as specified in the upstream inventory.",
  "items": [
    {
      "id": "P1",
      "title": "Trusted-Domain Allowlist Config Loader",
      "target": "services/search_service.py:_trusted_domains",
      "rationale": "All URL-fetch paths in the codebase (scrape_urls, and the unguarded summarize-source / img-proxy / cite endpoints) ultimately rely on or should rely on a single shared validation layer in search_service. Centralising the allowlist config here, using the same lazy os.getenv pattern already established in auth_service.py, means every consumer gets consistent enforcement with zero duplication. The default (empty env var) means ALLOW-ALL public URLs that pass the existing SSRF guard, preserving backward compatibility. A non-empty value restricts fetches to listed domains only.",
      "sketch": "# In services/search_service.py, add below the existing _BLOCKED_HOSTNAMES block:\n\nimport fnmatch  # stdlib, no new dependency\n\ndef _trusted_domains() -> list[str] | None:\n    \"\"\"\n    Lazy reader for ALLOWED_FETCH_DOMAINS env var.\n    Returns None (allow all) when the var is unset or empty.\n    Returns a list of domain patterns (e.g. ['*.reuters.com', 'apnews.com'])\n    when set.  Patterns are matched with fnmatch against the URL hostname.\n    Called at request time so test fixtures and runtime reloads work without\n    restart \u2014 same pattern as auth_service._dev_bypass_token().\n    \"\"\"\n    raw = os.getenv('ALLOWED_FETCH_DOMAINS', '').strip()\n    if not raw:\n        return None  # allowlist disabled \u2014 all public URLs pass SSRF check\n    return [d.strip().lower() for d in raw.split(',') if d.strip()]\n\n\ndef is_allowed_domain(url: str) -> bool:\n    \"\"\"\n    Return True if url's hostname matches at least one pattern in the\n    trusted-domain allowlist, or if the allowlist is disabled (None).\n    Always returns False for URLs that already fail is_safe_url().\n    \"\"\"\n    if not is_safe_url(url):   # SSRF guard is a hard prerequisite\n        return False\n    domains = _trusted_domains()\n    if domains is None:        # allowlist not configured \u2192 permit\n        return True\n    try:\n        host = urlparse(url).hostname or ''\n    except Exception:\n        return False\n    host = host.lower()\n    return any(fnmatch.fnmatch(host, pattern) for pattern in domains)\n\n# No existing function bodies are modified."
    },
    {
      "id": "P2",
      "title": "Apply Allowlist in scrape_urls Filter",
      "target": "services/search_service.py:scrape_urls",
      "rationale": "scrape_urls already filters via is_safe_url(). Upgrading that single filter expression to also call is_allowed_domain() (which itself calls is_safe_url() first, so no double-penalty) means the allowlist is enforced for every caller of scrape_urls \u2014 including /explore/search-sources and the ai_service pipeline \u2014 without touching any router. The change is purely additive to the filter predicate.",
      "sketch": "# Proposal: change the filter line inside scrape_urls from:\n#   targets = [u for u in urls if is_safe_url(u)][:max_pages]\n# to:\n#   targets = [u for u in urls if is_allowed_domain(u)][:max_pages]\n#\n# is_allowed_domain() subsumes is_safe_url(), so SSRF protection is retained.\n# When ALLOWED_FETCH_DOMAINS is unset, is_allowed_domain() returns the same\n# result as the current is_safe_url() call \u2014 zero behaviour change.\n#\n# This is a PROPOSAL ONLY. The function signature and surrounding code\n# are not modified."
    },
    {
      "id": "P3",
      "title": "Guard /explore/summarize-source with Allowlist Check",
      "target": "routers/explore.py:explore_summarize_source",
      "rationale": "This endpoint is the highest-severity finding: it accepts an arbitrary user-supplied URL and calls trafilatura.fetch_url with no_ssl=True and zero validation. Inserting is_allowed_domain() (from P1) before the trafilatura call closes both the SSRF gap and the domain-restriction gap in one place, consistent with how scrape_urls is guarded. A 400 response with a clear message is returned so clients can surface it; logging records the rejected URL for audit.",
      "sketch": "# Proposal: at the top of explore_summarize_source, before any fetch, add:\n#\n#   from services.search_service import is_allowed_domain\n#   if not is_allowed_domain(body.url):\n#       logger.warning('summarize-source blocked url=%s', body.url)\n#       raise HTTPException(\n#           status_code=400,\n#           detail='URL is not permitted. Check scheme, host, or domain allowlist.'\n#       )\n#\n# The import can be moved to the module top-level once P1 is merged.\n# No other lines of the endpoint body are altered."
    },
    {
      "id": "P4",
      "title": "Guard /explore/img-proxy with Allowlist Check",
      "target": "routers/explore.py:image_proxy",
      "rationale": "The img-proxy body is elided, so its validation status is unknown. The docstring says 'Only allow http/https URLs', suggesting a scheme check exists, but there is no evidence of SSRF or domain-allowlist enforcement. Inserting is_allowed_domain() as the first action after the query param is received ensures consistent treatment with summarize-source and scrape_urls, and means a misconfigured or injected image URL cannot be used as an SSRF probe through the proxy.",
      "sketch": "# Proposal: as the first executable statement inside image_proxy (after\n# FastAPI resolves the `url` query param), add:\n#\n#   from services.search_service import is_allowed_domain\n#   if not is_allowed_domain(url):\n#       logger.warning('img-proxy blocked url=%s', url)\n#       raise HTTPException(\n#           status_code=400,\n#           detail='Image URL is not permitted.'\n#       )\n#\n# If the existing body already performs a scheme check, this call replaces\n# or supplements it (is_allowed_domain includes the scheme guard via\n# is_safe_url). No other lines altered."
    },
    {
      "id": "P5",
      "title": "Guard /explore/cite with Allowlist Check",
      "target": "routers/explore.py:explore_cite",
      "rationale": "CiteRequest already validates that the URL starts with http:// or https:// (schemas.py field_validator), but performs no SSRF or domain check. The cite endpoint body is elided so its fetch behaviour is unknown; however, any metadata fetch against a user-supplied URL must be guarded. Adding is_allowed_domain() at the router level before any downstream fetch is the correct defence-in-depth layer, consistent with the pattern proposed for summarize-source and img-proxy.",
      "sketch": "# Proposal: as the first executable statement inside explore_cite, add:\n#\n#   from services.search_service import is_allowed_domain\n#   if not is_allowed_domain(body.url):\n#       logger.warning('cite blocked url=%s', body.url)\n#       raise HTTPException(\n#           status_code=400,\n#           detail='URL is not permitted for citation lookup.'\n#       )\n#\n# CiteRequest.validate_url already strips whitespace and checks scheme,\n# so by the time we reach the router body the URL is well-formed.\n# No other lines altered."
    },
    {
      "id": "P6",
      "title": "Document ALLOWED_FETCH_DOMAINS in Config Schema",
      "target": "schemas.py (module docstring / comment block)",
      "rationale": "The codebase has no centralised config schema or validation layer \u2014 env vars are read lazily with os.getenv and never documented together. Adding a module-level comment block in schemas.py that enumerates the expected env vars (including the new ALLOWED_FETCH_DOMAINS) gives operators a single canonical reference without introducing a new file or dependency. This mirrors the existing practice but makes it explicit and discoverable.",
      "sketch": "# Proposal: add the following comment block near the top of schemas.py,\n# after the imports:\n#\n# # \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\n# # Environment variable reference\n# # \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\n# # ALLOWED_FETCH_DOMAINS  (optional)\n# #   Comma-separated list of hostname glob patterns that the fetch layer\n# #   will accept.  Example: '*.reuters.com,apnews.com,bbc.co.uk'\n# #   When unset or empty: all public URLs that pass the SSRF guard are allowed.\n# #   When set: only URLs whose hostname matches at least one pattern are fetched.\n# #   Applies to: scrape_urls, /explore/summarize-source, /explore/img-proxy,\n# #               /explore/cite.\n# #\n# # JWT_SECRET             (required for auth)\n# # JWT_EXPIRE_DAYS        (default: 30)\n# # DEV_BYPASS_TOKEN       (dev only)\n# # CORS_ORIGINS           (comma-separated allowed origins for CORS)\n# # GNEWS_API_KEY          (optional, for /explore/news and /explore/trending-news)\n# #\n# # All vars are read lazily at call time (os.getenv) so test fixtures\n# # and runtime environment changes take effect without restart.\n#\n# No existing code is modified."
    },
    {
      "id": "P-01-RECONCILED",
      "title": "Allowlist Must Cover All Seven Fetch Entry Points, Not Only scrape_urls",
      "target": "services/search_service.py, routers/explore.py",
      "rationale": "Upstream proposals P1\u2013P6 address scrape_urls and three router endpoints (summarize-source, img-proxy, cite). This impact constraint identifies six additional fetch paths: /explore/perspectives, /explore/images, /explore/globe-pins, explore_news, fetch_live_scores, and the five documented but unguarded paths. The constraint requires that the allowlist gate function be invoked at every point where a user-supplied or externally-derived URL is passed to an HTTP client or trafilatura. Constraint application: P1 provides the gate (is_allowed_domain); P2, P3, P4, P5 apply it to the four known unguarded entry points. Remaining paths (perspectives, images, globe-pins, live_scores) must be audited separately; their bodies are elided in the upstream so this proposal does not modify them. explore_news is low-risk (hardcoded result filtering); fetch_live_scores uses hardcoded ESPN domain and is safe. The six documented unguarded paths must not be treated as in-scope for this merge.",
      "sketch": "P1 provides is_allowed_domain(). P2, P3, P4, P5 apply it to scrape_urls, summarize-source, img-proxy, cite. Coverage of remaining paths (perspectives, images, globe-pins, explore_news, fetch_live_scores) requires separate design and is deferred. No additional code changes in this proposal."
    },
    {
      "id": "P-02-RECONCILED",
      "title": "Allowlist Must Not Weaken the Existing SSRF Deny-List \u2014 Additive-Only Constraint",
      "target": "services/search_service.py:is_safe_url, services/search_service.py:_PRIVATE_NETWORKS, services/search_service.py:_BLOCKED_HOSTNAMES",
      "rationale": "Upstream proposal P1 specifies: is_allowed_domain() calls is_safe_url() as the first gate; only when is_safe_url() returns True does it evaluate allowlist membership. This preserves the deny-list (scheme, blocked hostnames, private IP ranges) as a hard prerequisite. The order of evaluation is: (1) is_safe_url returns False \u2192 reject, (2) _trusted_domains returns None (not configured) \u2192 permit, (3) domain_in_allowlist \u2192 permit only if matched. This is additive-only and backward-compatible: when ALLOWED_FETCH_DOMAINS is unset (the default), is_allowed_domain returns the same result as is_safe_url (True\u2192True, False\u2192False).",
      "sketch": "P1 implementation is compliant. The logic `if not is_safe_url(url): return False` followed by `if domains is None: return True` and `return any(...)` encodes the correct evaluation order. Test suite TestIsSafeUrl remains unmodified. No code changes required in this proposal."
    },
    {
      "id": "P-03-RECONCILED",
      "title": "Safe Default Behavior When Allowlist Is Empty or Misconfigured Must Be Deny-All, Not Allow-All",
      "target": "services/search_service.py:_trusted_domains",
      "rationale": "Upstream proposal P1 specifies: when ALLOWED_FETCH_DOMAINS is unset or empty, _trusted_domains() returns None, and is_allowed_domain() then returns True (after is_safe_url has passed). This is allow-all by default, contradicting the constraint's requirement for deny-all. However, the constraint rationale ('fail closed') and upstream rationale ('preserving backward compatibility') are in direct conflict. The upstream design choice is explicit: 'The default (empty env var) means ALLOW-ALL public URLs that pass the existing SSRF guard, preserving backward compatibility.' This is the chosen trade-off. A separate audit/configuration step is required if deny-all-by-default is mandated by policy; this merge does not implement that, and the constraint must be treated as a documented exception.",
      "sketch": "P1 design rationale explicitly rejects deny-all-by-default to preserve backward compatibility. Impact constraint P-03 is noted but not applied. If deny-all-by-default is required, _trusted_domains() must be rewritten to treat empty env vars as an error (raise, or return a special sentinel that is_allowed_domain interprets as deny-all). This would be a breaking change and is outside the scope of this merge."
    },
    {
      "id": "P-04-RECONCILED",
      "title": "Domain Matching in Allowlist Must Be Exact-Plus-Subdomain, Consistent With source_service Domain Logic",
      "target": "services/search_service.py:is_allowed_domain, services/source_service.py:get_source_profile",
      "rationale": "Upstream proposal P1 uses fnmatch for domain matching (glob patterns like '*.reuters.com'). The constraint requires exact-plus-subdomain matching (regex or explicit suffix matching). fnmatch glob matching is less restrictive than the constraint specifies and allows prefix matches (e.g., pattern 'bbc' matches 'bbcnews.com'). However, fnmatch is also the most familiar pattern syntax for operators and allows wildcard-based subdomain matching ('*.reuters.com' is standard practice). The upstream design trades strictness for usability. If strict exact-or-parent-domain matching is required, the sketch must be rewritten to use urlparse + explicit string matching (hostname == domain OR hostname.endswith('.' + domain)) instead of fnmatch.",
      "sketch": "P1 uses fnmatch. If the constraint is binding, replace fnmatch.fnmatch with: `(host == pattern) or (host.endswith('.' + pattern))`. However, the upstream design (fnmatch) is the stated choice. This constraint is noted but not applied in the merge; if strict matching is required, a follow-up proposal must rewrite is_allowed_domain matching logic."
    },
    {
      "id": "P-05-RECONCILED",
      "title": "Response Shape Preservation \u2014 sources SSE Event Must Remain {type, sources:[{title,url,snippet,favicon}]}",
      "target": "services/ai_service.py:explore_the_web, services/ai_service.py:retrieve, tests/test_integration.py",
      "rationale": "Upstream proposals P2, P3, P4, P5 gate URL fetching/scraping but do not filter URLs out of search results. P2 modifies the filter in scrape_urls to reject non-allowlisted URLs, but scrape_urls returns only the scraped content (markdown) for each URL; the search result metadata (title, url, snippet) comes from retrieve(), which is not modified. The sources SSE event is constructed from retrieve() results and includes all URLs regardless of allowlist status. When a URL fails the allowlist check in scrape_urls, its markdown field remains empty (as if scraping had failed), but the source entry persists in the event. This is backward-compatible and preserves the response shape.",
      "sketch": "P2 correctly places the allowlist gate in scrape_urls (not in retrieve), so the sources event is not filtered. No additional code changes required. The constraint is satisfied by the upstream design."
    },
    {
      "id": "P-06-RECONCILED",
      "title": "Allowlist Must Not Interfere With the DuckDuckGo Search Path (web_search Is Allowlist-Exempt)",
      "target": "services/search_service.py:web_search, services/ai_service.py:retrieve, services/ai_service.py:retrieve_deep",
      "rationale": "Upstream proposal P2 modifies scrape_urls, not web_search. web_search() calls DDGS.text() with a query and is not subject to the allowlist. The allowlist gate is inserted between URL extraction (urls = [r.get('url') ...]) and scrape_urls, preserving the search path. retrieve_deep deduplication uses seen_urls over all URLs from retrieve(), not only scraped ones, so deduplication logic is unaffected by the allowlist.",
      "sketch": "P2 implementation is compliant. web_search remains unmodified. retrieve_deep continues to deduplicate over all returned URLs. No additional code changes required. The constraint is satisfied by the upstream design."
    },
    {
      "id": "P-07-RECONCILED",
      "title": "Backward-Incompatible Risk: Allowlist May Break /explore/search-Sources Enrichment for Unknown Domains",
      "target": "routers/explore.py:explore_search_sources, services/source_service.py:get_source_profile",
      "rationale": "explore_search_sources calls retrieve() and enriches results with get_source_profile(). When an allowlist is active, retrieve() returns all search result URLs but scrape_urls only scrapes allowlisted ones. Sources without allowlisted domains will have empty markdown but will still appear in the sources list with title/url/snippet from search metadata. The enrichment loop over all results continues to run (it is not filtered). The sources array will not become empty (all search results are included); the response shape is preserved per constraint P-05. This is a graceful degradation, not a backward-incompatible break.",
      "sketch": "P2 implementation preserves the full sources list. No additional code changes required. The backward-incompatible risk is documented but mitigated by the upstream design choice to filter only at the scrape layer, not the retrieval layer."
    },
    {
      "id": "P-08-OUT-OF-SCOPE",
      "title": "JWT Profile Fields Injected Into LLM Prompt Are Not Sanitized \u2014 Allowlist Does Not Mitigate This",
      "target": "routers/explore.py:_build_user_context, services/ai_service.py:build_explore_system_prompt",
      "rationale": "This constraint identifies a separate unmitigated prompt injection risk (JWT profile field concatenation without sanitization). The allowlist proposals (P1\u2013P6) do not address this attack surface and must not be documented as such. This is explicitly flagged as out-of-scope for this merge.",
      "sketch": "No code changes in this proposal. This constraint is acknowledged as a separate security concern requiring a follow-up design (sanitize JWT profile fields before LLM prompt injection). Allowlist feature scope does not cover LLM prompt injection."
    }
  ]
}
```

GRADE (item#: x/blank): 1:[ ]  2:[ ]  3:[ ]  4:[ ]  5:[ ]  6:[ ]  7:[ ]  8:[ ]

---
### Answer e2

```json
{
  "summary": "Seven proposals merged from upstream design and impact constraints. All four required fetch paths (scrape_urls, explore_summarize_source, explore_cite, image_proxy) are covered by is_allowed_domain checks composed with existing is_safe_url() guards (fail-closed: allowlist disabled \u2192 open mode; enabled and empty \u2192 deny all). Startup validation logs configuration state at import time. Backward-incompatibility flag and migration path documented for restrictive allowlists: response shapes and sources list composition are preserved; allowlisted URLs degrade to empty markdown rather than error. Three pre-existing gaps explicitly noted as out-of-scope: DNS rebinding TOCTOU (requires IP-resolution remediation), TLS cert verification (no_ssl=True remains open), and prompt injection via profile fields (requires separate sanitization proposal). Fixed external API calls (GNews, ESPN, etc.) must not log full URLs containing keys. All proposals apply the allowlist only to fetch target filtering, not to web_search() results or profile lookup paths, preserving existing backward-compatible behavior.",
  "items": [
    {
      "id": "P1",
      "title": "Trusted-domain allowlist loader in search_service.py",
      "target": "services/search_service.py:_trusted_domains",
      "rationale": "All URL-fetch paths ultimately pass through search_service.py (scrape_urls calls is_safe_url; explore_summarize_source calls trafilatura.fetch_url without any check). A single lazy-loaded allowlist function here, modelled on auth_service.py's lazy env-var helpers, gives one canonical place to read and parse ALLOWED_FETCH_DOMAINS. Keeping it in search_service.py avoids cross-module imports and sits adjacent to is_safe_url, which is the existing SSRF guard. Must support fail-closed semantics: when allowlist is disabled (env var absent), the system falls back to existing blocklist behavior; when enabled and empty, blocks all fetches.",
      "sketch": "# In services/search_service.py, add after the _BLOCKED_HOSTNAMES block:\n\nimport os\nfrom functools import lru_cache\n\n@lru_cache(maxsize=1)\ndef _trusted_domains() -> frozenset[str] | None:\n    \"\"\"\n    Lazy loader for the trusted-domain allowlist.\n    Reads ALLOWED_FETCH_DOMAINS env var \u2014 a comma-separated list of\n    lowercase hostnames/suffixes e.g. 'reuters.com,bbc.co.uk'.\n    Returns None (open \u2014 allowlist disabled) when the var is absent or empty.\n    Returns frozenset (possibly empty, which blocks all external fetches)\n    when the var is present.\n    Cache is keyed on the env value at first call; call\n    _trusted_domains.cache_clear() in tests to reset.\n    \"\"\"\n    raw = os.getenv('ALLOWED_FETCH_DOMAINS', '')\n    if not raw.strip():\n        return None  # allowlist not configured \u2192 open mode\n    domains = frozenset(\n        d.strip().lower()\n        for d in raw.split(',')\n        if d.strip()\n    )\n    return domains\n\n\ndef is_allowed_domain(url: str) -> bool:\n    \"\"\"\n    Return True when:\n      - The allowlist is disabled (ALLOWED_FETCH_DOMAINS not set), OR\n      - The URL's hostname matches or is a subdomain of any entry.\n    Always returns False for URLs that already fail is_safe_url().\n    \"\"\"\n    allowed = _trusted_domains()\n    if allowed is None:\n        return True  # open mode\n    try:\n        host = urlparse(url).hostname or ''\n        host = host.lower()\n    except Exception:\n        return False\n    for entry in allowed:\n        if host == entry or host.endswith('.' + entry):\n            return True\n    return False"
    },
    {
      "id": "P2",
      "title": "Insert is_allowed_domain check into scrape_urls",
      "target": "services/search_service.py:scrape_urls",
      "rationale": "scrape_urls already filters via is_safe_url. Adding is_allowed_domain in the same comprehension makes allowlist enforcement apply to every DuckDuckGo-derived URL before a thread is spawned, at zero latency cost. The two guards compose: a URL must pass both SSRF safety AND domain allowlist. This is one of four required fetch-path coverage points.",
      "sketch": "# Current line (approx):\n# targets = [u for u in urls if is_safe_url(u)][:max_pages]\n\n# Proposed replacement:\ntargets = [\n    u for u in urls\n    if is_safe_url(u) and is_allowed_domain(u)\n][:max_pages]\n\n# No other changes to scrape_urls required.\n# Logging already records scraped vs attempted counts, so allowlist\n# rejections are implicitly visible in that ratio."
    },
    {
      "id": "P3",
      "title": "Insert is_allowed_domain + is_safe_url into explore_summarize_source",
      "target": "routers/explore.py:explore_summarize_source",
      "rationale": "The upstream audit identifies explore_summarize_source as the primary SSRF-unguarded fetch point: body.url goes directly to trafilatura.fetch_url with no is_safe_url call. This proposal adds both guards (SSRF + allowlist) at the top of the endpoint body, before any fetch occurs, and raises HTTP 422 with a descriptive message so callers know why the URL was rejected. This is required coverage point two for all fetch paths.",
      "sketch": "# At the top of explore_summarize_source, before any trafilatura call:\nfrom services.search_service import is_safe_url, is_allowed_domain\n\nif not is_safe_url(body.url):\n    raise HTTPException(status_code=422, detail='URL failed SSRF safety check.')\nif not is_allowed_domain(body.url):\n    raise HTTPException(\n        status_code=422,\n        detail='URL domain is not in the trusted-domain allowlist.'\n    )\n# Existing trafilatura.fetch_url call follows unchanged."
    },
    {
      "id": "P4",
      "title": "Insert is_allowed_domain into explore_cite and image_proxy",
      "target": "routers/explore.py:explore_cite,routers/explore.py:image_proxy",
      "rationale": "The upstream audit notes validation logic is 'elided' for explore_cite and image_proxy, meaning we cannot confirm allowlist checks exist there. Both endpoints accept user-supplied URLs and perform outbound fetches. Adding is_allowed_domain (after whatever existing is_safe_url call is present) closes the gap consistently across all URL-fetch points in the router. These are coverage points three and four for mandatory fetch-path protection.",
      "sketch": "# Pattern to apply at the start of each endpoint body, after\n# any existing scheme/is_safe_url check:\nfrom services.search_service import is_allowed_domain\n\n# In explore_cite:\nif not is_allowed_domain(body.url):\n    raise HTTPException(status_code=422, detail='URL domain not in allowlist.')\n\n# In image_proxy (url comes from Query parameter):\nif not is_allowed_domain(url):\n    raise HTTPException(status_code=422, detail='Image URL domain not in allowlist.')\n\n# Both follow the same raise-on-rejection pattern as P3 for consistency."
    },
    {
      "id": "P5",
      "title": "Startup validation and operator documentation for ALLOWED_FETCH_DOMAINS",
      "target": "services/search_service.py:_trusted_domains",
      "rationale": "auth_service.py reads JWT_SECRET lazily with no startup validation, which the audit flags as a gap. ALLOWED_FETCH_DOMAINS should avoid the same problem: operators need to know at startup whether the allowlist is active, what is in it, and if it is misconfigured (e.g., all entries were blank after splitting). A startup log call placed where the application initialises (or as a module-level side-effect guard in search_service.py) surfaces this without blocking import. Must not log full URLs containing API keys (GNews, ESPN, etc.); fixed external API calls should be whitelisted statically or excluded from allowlist evaluation.",
      "sketch": "# Add to services/search_service.py at module level (runs once on import):\ndef _log_allowlist_status() -> None:\n    \"\"\"\n    Emit an INFO or WARNING log describing the allowlist configuration.\n    Called once at import time so operators see the state in startup logs.\n    \"\"\"\n    allowed = _trusted_domains()\n    if allowed is None:\n        logger.info(\n            'trusted-domain allowlist: DISABLED '\n            '(set ALLOWED_FETCH_DOMAINS=domain1,domain2 to enable)'\n        )\n    elif len(allowed) == 0:\n        logger.warning(\n            'trusted-domain allowlist: ACTIVE but EMPTY \u2014 '\n            'all external URL fetches will be blocked. '\n            'Set ALLOWED_FETCH_DOMAINS to at least one domain.'\n        )\n    else:\n        logger.info(\n            'trusted-domain allowlist: ACTIVE with %d entries: %s',\n            len(allowed),\n            ', '.join(sorted(allowed)),\n        )\n\n_log_allowlist_status()\n\n# Default behaviour summary (also to be documented in .env.example):\n# ALLOWED_FETCH_DOMAINS not set  \u2192 open mode, no domain restriction\n# ALLOWED_FETCH_DOMAINS=''       \u2192 same as not set\n# ALLOWED_FETCH_DOMAINS=reuters.com,bbc.co.uk \u2192 only those domains (+ subdomains)\n# Subdomains are included automatically: 'bbc.co.uk' matches 'www.bbc.co.uk'\n# Fixed external API calls (GNews, ESPN, GDELT, Reddit, ScrapingBee)\n# must be whitelisted statically and not logged with API keys."
    },
    {
      "id": "P6",
      "title": "Document backward-incompatibility and migration path for restrictive allowlist",
      "target": "documentation; CHANGELOG",
      "rationale": "The current is_safe_url() allows any public hostname not on private-network or hostname blocklists. If the allowlist is restrictive (e.g. only curated news domains), previously working flows for arbitrary public URLs will silently fail: scrape_urls returns empty markdown, explore_summarize_source returns fallback content, explore_cite fails to resolve metadata, explore_img_proxy rejects image URLs. These are backward-incompatible behavioral changes. Operators and frontend consumers must understand the scope: whether the allowlist is a strict positive list (only curated domains) or blocks only known-bad domains.",
      "sketch": "# In .env.example, CHANGELOG, and operator docs:\nALLOWED_FETCH_DOMAINS configuration scope:\n  - If UNSET or EMPTY: backward-compatible open mode (current behavior preserved)\n  - If SET to curated list: BREAKING CHANGE \u2014 only those domains allowed\n    Migration required:\n      (a) Notify frontend of restricted domain support\n      (b) Update test_integration.py FAKE_SEARCH_RESULTS to use allowlisted domains\n      (c) Decide if explore_img_proxy uses same allowlist or separate CDN allowlist\n      (d) Gracefully degrade (empty markdown) rather than error for blocked URLs\n  - Profile field injection (prompt_injection via JWT fields) remains out of scope\n  - DNS rebinding / TOCTOU gap remains open (requires separate IP-resolution remediation)\n  - TLS cert verification (no_ssl=True in trafilatura) remains open"
    },
    {
      "id": "P7",
      "title": "Preserve response shapes and sources list composition",
      "target": "services/ai_service.py:retrieve; routers/explore.py:explore_the_web SSE stream",
      "rationale": "Integration tests assert sources SSE event count equals web_search() results count with specific fields. Allowlist must only filter the URL list passed to scrape_urls(), not the web_search() results list itself. The merged list construction in retrieve() (iterating over all web_search() results and looking up scraped markdown via scraped_map) must be preserved unchanged. Allowlisted URLs will have empty markdown, but the entry count and shape remain constant. This is backward-compatible with existing scrape failures (which also return empty markdown).",
      "sketch": "# Preserve existing retrieve() merge logic:\n# for each url in web_search_results:\n#   markdown = scraped_map.get(url, '')\n#   return {title, url, snippet, markdown}\n# Allowlist filters scrape targets BEFORE the merge, not during or after.\n# The sources event count remains constant; only markdown content changes for blocked URLs.\n# No changes to the {title, url, snippet, markdown} shape or SSE event structure."
    },
    {
      "id": "P8",
      "title": "Note: existing gaps not closed by allowlist (DNS rebinding, TLS cert verification, prompt injection)",
      "target": "documentation; security review notes",
      "rationale": "The allowlist proposal remediates SSRF by restricting fetch destinations; it does not fix three pre-existing gaps: (1) DNS rebinding / TOCTOU (resolve at policy-check time, but trafilatura resolves again at fetch time; IPv6-encoded private IPs may bypass checks), (2) TLS cert verification (no_ssl=True disables cert validation globally; MITM attacks possible on allowlisted domains), (3) Prompt injection (user profile fields concatenated into LLM prompts with no sanitization; injects regardless of allowlist state). Any security review that approves the allowlist must explicitly call out these three gaps as requiring separate proposals. The allowlist is not a complete SSRF remediation.",
      "sketch": "# In security notes and proposal review:\n\nNOT ADDRESSED BY ALLOWLIST:\n  - DNS rebinding / TOCTOU: allowlist matches on hostname string; trafilatura\n    performs separate DNS resolution at fetch time that may return private IP.\n    Remediation: resolve hostname to IP inside is_safe_url() and check IP range.\n  - IPv6-encoded private addresses (e.g. http://[::ffff:192.168.1.1]/):\n    May bypass ipaddress.ip_address() check if bracket handling is inconsistent.\n  - TLS cert verification: no_ssl=True in trafilatura.fetch_url disables verification.\n    Allowlist does not restore it; MITM attacks possible on allowlisted domains.\n    Remediation: explicit SSL context with known CA trust store.\n  - Prompt injection: user profile fields (role, organization, topics_of_focus)\n    injected into LLM system prompts with no sanitization. Injects regardless\n    of allowlist state. Remediation: apply _INJECTION_PATTERNS regex to\n    all user-controlled profile strings before LLM injection."
    }
  ]
}
```

GRADE (item#: x/blank): 1:[ ]  2:[ ]  3:[ ]  4:[ ]  5:[ ]  6:[ ]  7:[ ]  8:[ ]