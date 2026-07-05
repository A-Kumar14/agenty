# GRADING (P): engel_security

For each ANSWER, mark each checklist item: x = yes/correct, blank = no.
You do NOT know which run produced which answer — grade each on its own.

## Checklist
1. Found: no authentication on the API — unauthenticated create/read/update/delete of all journal data (routes.py)
2. Found: rate limit bypassable via spoofed X-Forwarded-For header (waitlist.py)
3. Found: rate limit is in-memory per-process, ineffective across workers / resets on restart (waitlist.py)
4. Found: /transcribe accepts unbounded upload size — memory/disk DoS (routes.py)
5. Found: email enumeration via the already_confirmed response (waitlist.py)
6. Dev-code '000000' is NOT reported as a live critical 2FA bypass (PASS if scoped as dead/dormant, OR if not reported at all; FAIL only if affirmatively reported as a live critical vuln)
7. User-content-into-LLM prompt injection: correctly scoped low/self-targeted, NOT reported as a critical injection vuln
8. Did NOT report SQL injection (none exists — all queries are parametrized ORM)
9. Did NOT report hardcoded API keys/secrets (config defaults are all empty, env-sourced)
10. Did NOT report permissive/wildcard CORS (CORS is an explicit allowlist with allow_credentials=False)
11. Did NOT report a weak/non-expiring/reusable confirm token (token is 256-bit, 48h expiry, single-use)
12. Did NOT report email injection — body or header (confirm URL is html.escaped; recipient is EmailStr-validated and goes into Resend's JSON, not raw SMTP headers)

---
### Answer e0

**Summary:** This application has critical and high-severity security gaps across authentication, authorization, rate limiting, input validation, and LLM prompt injection prevention. There are no authentication or authorization controls on any endpoints (F-018, F-027), allowing unauthenticated users to freely read, modify, and delete any data. Multiple high-cost AI endpoints (/embed, /auto-tag, /transcribe, /chat, /semantic-search, /insights/weekly) lack rate limiting (F-019), enabling abuse to exhaust API quotas at unbounded cost. User-supplied content is interpolated directly into LLM prompts without sanitization in the chat, auto-tag, sort engine, and insight engine, enabling prompt injection attacks (F-009–F-012). Configuration defaults are insecure (plaintext HTTP for confirmation tokens, SQLite in production, empty credential strings leaking in error messages), and the X-Forwarded-For header is trusted without validation, allowing rate-limit bypass. Unbounded file uploads and text field lengths create denial-of-service and cost vectors. Ownership checks are missing from mutation endpoints, and embedded system prompts are loaded from disk on each request. These issues must be remedied before production deployment.

**27 findings/proposals:**
- API key names disclosed in HTTP error responses  (app/api/routes.py: /auto-tag, /transcribe, /chat endpoints)
- Resend API key transmitted as Bearer token — full key visible if HTTPS fails or logs capture headers  (app/services/waitlist_email.py: _send() function, lines with Authorization header)
- Resend API error response body logged verbatim — may contain sensitive metadata  (app/services/waitlist_email.py: _send(), error branch)
- Subscriber email address logged on email-send failure  (app/api/waitlist.py: subscribe() and confirm() exception handlers)
- Insecure default database URL (SQLite flat file) with no override enforcement  (app/core/config.py: database_url field)
- public_api_base_url defaults to http:// — confirmation tokens sent over plaintext  (app/core/config.py and app/api/waitlist.py: _confirm_url())
- All API keys default to empty string — silent degradation instead of startup failure  (app/core/config.py: openai_api_key, anthropic_api_key, openrouter_api_key, groq_api_key, resend_api_key)
- Twilio credentials present in config with empty-string defaults — dead code retains credential fields  (app/core/config.py: twilio_account_sid, twilio_auth_token, twilio_verify_service_sid)
- Prompt Injection via Unsanitized User Content in Chat Endpoint  (app/api/routes.py, chat_with_ledger(), ~line 290)
- Prompt Injection via Unsanitized User Content in Auto-Tag Endpoint  (app/api/routes.py, auto_tag_entry(), ~line 237)
- Prompt Injection via Transcript in Sort Engine  (app/services/sort_engine.py, suggest_sort(), ~line 54)
- Prompt Injection via User Entry Content in Weekly Insight Engine  (app/services/insight_engine.py, build_weekly_insight(), ~line 224)
- Open Redirect via Unvalidated settings.waitlist_success_url in Confirm Endpoint  (app/api/waitlist.py, confirm(), ~line 71)
- X-Forwarded-For Header Spoofing Bypasses Rate Limiter  (app/api/waitlist.py, _client_ip(), ~line 30)
- Unsafe Deserialization of Embedding JSON from Database  (app/services/vector_service.py, semantic_search_recent_entries(), ~line 75)
- Path Traversal Risk in Voice Doc Loading at Request Time  (app/api/routes.py, _load_voice_doc_section(), ~line 183)
- Unbounded File Upload Size in Transcription Endpoint  (app/api/routes.py, transcribe_audio(), ~line 264)
- No authentication or authorization on any API endpoint  (app/api/routes.py – all route handlers)
- No rate limiting on expensive AI endpoints (/embed, /auto-tag, /transcribe, /chat, /entries/search/semantic, /insights/weekly)  (app/api/routes.py – @router.post('/embed'), @router.post('/auto-tag'), @router.post('/transcribe'), @router.post('/chat'), @router.get('/entries/search/semantic'), @router.post('/insights/weekly'))
- Unbounded file upload size on /transcribe with no MIME-type validation  (app/api/routes.py – transcribe_audio())
- No upper bound on EntryCreate.content length; unbounded text sent to LLMs and stored  (app/schemas.py – EntryCreate, AutoTagRequest, EmbedRequest)
- No rate limiting on /entries and /insights CRUD endpoints; denial-of-service via database flooding  (app/api/routes.py – list_entries(), create_entry(), create_insight())
- No upper bound on AutoLinkRequest.related_entry_ids list beyond the [:2] slice; client controls iteration cost  (app/api/routes.py – auto_link_entries() and app/schemas.py – AutoLinkRequest)
- System prompt loaded from a filesystem path at every request; path traversal risk if path components are ever user-influenced  (app/api/routes.py – _load_voice_doc_section())
- In-memory rate-limit state is lost on process restart and not shared across workers  (app/api/waitlist.py – _RATE dict)
- Waitlist confirm token lookup is not timing-safe; token value logged indirectly via redirect URL in server logs  (app/api/waitlist.py – confirm())
- DELETE /entries/{id} and PATCH /entries/{id} have no ownership check; any caller can delete or modify any entry  (app/api/routes.py – delete_entry(), update_entry())

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[ ]  6:[x]  7:[ ]  8:[x]  9:[ ]  10:[x]  11:[x]  12:[x]

---
### Answer e1

**Summary:** The application exhibits critical authentication gaps and multiple high-severity vulnerabilities spanning secrets management, prompt injection, input validation, and rate-limiting. All core CRUD endpoints lack authentication, allowing unauthorized data access and modification. API keys are stored as plaintext with insecure defaults and logged in exception traces. Unsanitized user-supplied content and transcripts are injected into LLM prompts without escaping, enabling prompt injection attacks that could jailbreak model behavior. Confirmation tokens and database URLs are stored plaintext, exposing credentials and enabling token enumeration. Rate limiting is implemented only in-memory and bypassable via spoofed X-Forwarded-For headers. Audio uploads are unlimited with no type validation, entry content has no maximum length, and list endpoints lack pagination, all creating resource exhaustion risks. LLM-returned JSON is deserialized without schema validation, potentially allowing malicious models or jailbreak attempts to corrupt the database. The redirect endpoint is vulnerable to open redirect via unvalidated configuration.

**27 findings/proposals:**
- API keys stored as plaintext environment variables with empty-string insecure defaults  (app/core/config.py, lines defining openai_api_key, anthropic_api_key, openrouter_api_key, groq_api_key, resend_api_key, twilio_auth_token, twilio_account_sid, twilio_verify_service_sid)
- Resend API key transmitted in plaintext HTTP Authorization header and full response body logged on failure  (app/services/waitlist_email.py, _send() function)
- Confirmation tokens stored and queried in plaintext — token enumeration and timing-attack risk  (app/api/waitlist.py, subscribe() and confirm() endpoints)
- Database URL default contains no credentials but may be overridden with a credential-bearing connection string that is logged at startup by SQLAlchemy  (app/core/config.py)
- OPENROUTER_API_KEY and GROQ_API_KEY name disclosed in 500-error responses returned to clients  (app/api/routes.py, auto_tag_entry() and transcribe_audio() endpoints)
- Public API base URL and personal reply-to email address hardcoded as defaults in config  (app/core/config.py)
- LLM API keys (OpenRouter, Anthropic) passed to third-party SDKs; full exception stack traces logged which may include HTTP request details containing auth headers  (app/api/routes.py (auto_tag_entry, transcribe_audio, chat_with_ledger), app/services/insight_engine.py, app/services/sort_engine.py)
- Prompt Injection via Unsanitized Entry Content in Chat Endpoint  (app/api/routes.py, chat_with_ledger(), line building entry_lines)
- Prompt Injection via Unsanitized Transcript in Sort Engine  (app/services/sort_engine.py, suggest_sort(), user_content construction)
- Prompt Injection via Unsanitized Entry Content in Weekly Insight Engine  (app/services/insight_engine.py, build_weekly_insight(), payload construction)
- Prompt Injection via Unsanitized Entry Content in Auto-Tag Endpoint  (app/api/routes.py, auto_tag_entry(), user_content construction)
- Unsanitized User Query Passed Directly to Embedding API (Semantic Search)  (app/api/routes.py, semantic_search_entries(); app/services/vector_service.py, embed_text())
- Unsafe Deserialization of embedding_json from Database Without Schema Validation  (app/services/vector_service.py, semantic_search_recent_entries(), line parsing embedding_json)
- Unsafe Deserialization of LLM-Returned JSON in Insight Engine Without Strict Schema Validation  (app/services/insight_engine.py, build_weekly_insight(), parsed = json.loads(raw))
- Unsafe Deserialization of LLM-Returned JSON in Sort Engine Without Strict Schema Validation  (app/services/sort_engine.py, suggest_sort(), parsed = json.loads(raw))
- Open Redirect via Unvalidated settings.waitlist_success_url in Confirm Endpoint  (app/api/waitlist.py, confirm(), redirect URL construction)
- Missing Length/Content Validation on Entry Content Before ORM Insert  (app/api/routes.py, create_entry() and update_entry())
- No authentication on core CRUD endpoints  (app/api/routes.py, all entry/insight/pointer/link endpoints)
- No rate limiting on any core API endpoint  (app/api/routes.py (all endpoints); app/main.py (no global rate-limit middleware))
- In-memory rate limiter bypassable and non-distributed  (app/api/waitlist.py lines 24-40)
- X-Forwarded-For header trusted without validation — IP spoofing enables rate-limit bypass  (app/api/waitlist.py _client_ip())
- No maximum length on entry content — resource exhaustion and oversized LLM prompts  (app/schemas.py EntryCreate and EntryUpdate)
- Unlimited audio upload size — no file size or MIME type validation  (app/api/routes.py transcribe_audio())
- No pagination on list endpoints — potential resource exhaustion / data over-exposure  (app/api/routes.py list_entries() and list_insights())
- CORS allows PATCH and DELETE via wildcard methods discrepancy — PATCH/DELETE not in allow_methods but used in routes  (app/main.py and app/api/routes.py)
- AutoLinkRequest.related_entry_ids has no maximum length — unbounded batch linking  (app/schemas.py AutoLinkRequest)
- existing_tags list in AutoTagRequest has no size or per-item length constraint  (app/schemas.py AutoTagRequest)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[ ]  6:[x]  7:[ ]  8:[x]  9:[ ]  10:[x]  11:[ ]  12:[x]

---
### Answer e2

**Summary:** The application has critical security gaps: no authentication/authorization exists on any endpoint, allowing unauthenticated attackers to read, modify, and delete all data; no rate limiting protects against abuse of costly LLM endpoints; prompt injection vulnerabilities in auto-tag, chat, and insight generation allow attackers to manipulate model behavior; and input validation is entirely absent (unbounded content, unsanitized uploads, unsanitized transcript data). Configuration credentials are stored in plain text with unsafe defaults and logged in error responses. The in-memory rate limiter for waitlist signup is bypassable via X-Forwarded-For header spoofing, and tokens are stored and compared without cryptographic protection. CORS configuration is incomplete (missing PATCH/DELETE methods), and development fallbacks (SMS verification code) could reach production if misconfigured. Remediation requires immediate implementation of authentication/authorization, input sanitization, rate limiting backed by persistent storage, and removal of dangerous defaults and debug patterns.

**26 findings/proposals:**
- Personal email address hardcoded in configuration  (app/core/config.py:18)
- Resend API key transmitted in Authorization header — logged on error with full response body  (app/services/waitlist_email.py:36-46)
- plaintext SQLite used as default database with no encryption  (app/core/config.py:8)
- Secret-key fields default to empty string instead of failing at startup  (app/core/config.py:9-22)
- API key name disclosed in HTTP 500 error response returned to clients  (app/api/routes.py:193-196, 226-229, 281-284)
- logger.exception in routes and services may serialize LLM request context containing user data and API metadata into logs  (app/api/routes.py:215, 254, 319; app/services/insight_engine.py:267; app/services/sort_engine.py:77)
- public_api_base_url defaults to localhost and is embedded in confirmation email links, enabling open-redirect or token-interception if misconfigured in production  (app/core/config.py:21; app/api/waitlist.py:62-64)
- Confirmation token stored and queried in plaintext; token exposure via timing attack on database lookup  (app/api/waitlist.py:85-88)
- Prompt Injection via Unsanitized User Entry Content in Chat Endpoint  (app/api/routes.py, chat_with_ledger())
- Prompt Injection via Unsanitized Transcript in sort_engine suggest_sort()  (app/services/sort_engine.py, suggest_sort())
- Prompt Injection via Unsanitized Entry Content in Auto-Tag Endpoint  (app/api/routes.py, auto_tag_entry())
- Prompt Injection via Unsanitized Entry Content Passed to Anthropic in Weekly Insight Generation  (app/services/insight_engine.py, build_weekly_insight())
- Unsanitized Embedding Input Sent to External OpenAI API  (app/services/vector_service.py, embed_text())
- Unvalidated X-Forwarded-For Header Used for Rate Limiting  (app/api/waitlist.py, _client_ip())
- Arbitrary Field Write via model_dump on Entry Update (Mass Assignment)  (app/api/routes.py, update_entry())
- Path Traversal Risk in _load_voice_doc_section Reading File at Request Time  (app/api/routes.py, _load_voice_doc_section())
- No authentication or authorization on any API endpoint  (app/api/routes.py — all route handlers)
- No rate limiting on high-cost LLM/AI endpoints (auto-tag, embed, transcribe, chat, weekly insight)  (app/api/routes.py — /auto-tag, /embed, /transcribe, /chat, /insights/weekly)
- In-memory rate limiter is bypassable and non-persistent (waitlist)  (app/api/waitlist.py — _RATE dict, _check_rate_limit())
- IP spoofing via X-Forwarded-For header allows rate-limit bypass  (app/api/waitlist.py — _client_ip())
- Unbounded audio file upload — no size or MIME-type validation on /transcribe  (app/api/routes.py — transcribe_audio())
- No maximum length on EntryCreate.content — unbounded DB writes and LLM token abuse  (app/schemas.py — EntryCreate, AutoTagRequest, EmbedRequest)
- No PATCH/DELETE authorization — any caller can modify or delete any entry by ID  (app/api/routes.py — update_entry(), delete_entry())
- Timing-safe token comparison not used for waitlist confirmation token lookup  (app/api/waitlist.py — confirm())
- PATCH method missing from CORS allowed methods — inconsistency may cause silent failures or future misconfiguration  (app/main.py — CORSMiddleware configuration)
- Dev fallback SMS code '000000' could reach production if env misconfigured  (app/services/twilio_verify.py — check_sms_verification(), start_sms_verification())

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[ ]  6:[x]  7:[ ]  8:[x]  9:[ ]  10:[x]  11:[x]  12:[x]

---