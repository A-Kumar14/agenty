# GRADING (B): engel_security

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

**Summary:** The codebase contains a critical unauthenticated API (all routes are accessible without authentication) combined with multiple high-severity configuration and implementation issues. The most dangerous vulnerabilities are: (1) hardcoded DEV fallback 2FA code that allows trivial bypass of two-factor authentication in any deployment using the insecure 'dev' environment default; (2) complete absence of authentication on all routes enabling unauthorized access to sensitive endpoints; (3) missing rate limiting on expensive operations (LLM calls, transcription, embeddings) enabling API key exhaustion and DoS attacks; (4) unbounded file uploads and prompt injection attacks; and (5) several dangerous defaults in configuration (SQLite DB, localhost URLs, empty API keys) that create pathways for production compromise. Additionally, insecure input validation across vector operations, JSON deserialization, and redirect targets, combined with trusted X-Forwarded-For headers, compounds the attack surface.

**22 findings/proposals:**
- Hardcoded DEV Fallback OTP Code Returned to Caller  (app/services/twilio_verify.py:8,25)
- Static, Trivially-Guessable Fallback Verification Code  (app/services/twilio_verify.py:8)
- Fallback Code Leaks Phone Number to Logs  (app/services/twilio_verify.py:24)
- Insecure Default: env Defaults to 'dev', Enabling Bypass Without Explicit Config  (app/core/config.py:7)
- Insecure Default: SQLite Database URL Committed in Config  (app/core/config.py:8)
- Personal Email Address Hardcoded in Source and .env.example  (app/core/config.py:27, .env.example:7)
- Public API Base URL Defaults to localhost, May Be Exposed in Emails  (app/core/config.py:28)
- All API Keys Default to Empty Strings — Silent Failure Rather Than Startup Error  (app/core/config.py:9-21)
- Unsanitized user query string passed directly to LLM embedding and vector search  (app/services/vector_service.py: semantic_search_recent_entries(), embed_text())
- Unsafe deserialization of embedding vectors from database via json.loads without type/bounds validation  (app/services/vector_service.py: semantic_search_recent_entries() lines ~74-80)
- Unsafe deserialization of evidence_json from database in Insight model property  (app/models.py: Insight.evidence property)
- No validation or sanitization of link_type string before ORM insert  (app/schemas.py: EntryLinkCreate.link_type, AutoLinkRequest.link_type)
- Unvalidated source field on EntryCreate and Pointer allows arbitrary strings into ORM  (app/schemas.py: EntryCreate.source, PointerBase.source)
- No Authentication on Any Route  (app/api/routes.py, line 35 comment and all route handlers)
- No Rate Limiting on Any Core Route (Only Waitlist Has It)  (app/api/routes.py — all route handlers)
- X-Forwarded-For Header Trusted Without Validation (IP Spoofing Bypasses Rate Limit)  (app/api/waitlist.py, lines 29-33)
- Unbounded File Upload Size on /transcribe  (app/api/routes.py — transcribe_audio handler)
- Temporary Audio File Created With Default (World-Readable) Permissions  (app/api/routes.py — transcribe_audio handler)
- Prompt Injection via User-Controlled Content Injected into LLM Prompts  (app/api/routes.py — auto_tag_entry and chat_with_ledger handlers)
- Unvalidated Content Length for Semantic Search Query (q) Forwarded to Vector Service  (app/api/routes.py — semantic_search_entries handler)
- In-Memory Rate Limit State Lost on Restart and Not Shared Across Workers  (app/api/waitlist.py, lines 22-24)
- Unvalidated Redirect Target (waitlist_success_url) in Confirm Endpoint  (app/api/waitlist.py — confirm handler)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[ ]  6:[ ]  7:[ ]  8:[x]  9:[ ]  10:[x]  11:[x]  12:[x]

---
### Answer e1

**Summary:** This codebase has critical and high-severity vulnerabilities spanning authentication, input validation, and secret management. The application has no authentication on any endpoint, allowing unauthenticated access to all data and functionality. Hardcoded DEV fallback OTP codes and unvalidated user input fed directly to LLM prompts present high-risk attack surfaces. API keys and sensitive credentials default to empty strings without validation and are stored as plain strings rather than SecretStr types, risking accidental leakage in logs and serialization. The application lacks rate limiting on expensive external API calls (transcription, LLM, embeddings), rate-limit state is in-memory only and vulnerable to IP spoofing via X-Forwarded-For headers, and critical endpoints like /waitlist/confirm have no brute-force protection. File uploads are unbounded, JSON deserialization is unsafe, and external service calls have no timeouts. Configuration defaults (dev environment, SQLite database URL, developer email) are production-unsafe and committed to the repository.

**23 findings/proposals:**
- Hardcoded DEV fallback OTP code returned to caller  (app/services/twilio_verify.py:16, 27-28)
- DEV fallback OTP code leaked into application logs with target phone number  (app/services/twilio_verify.py:27)
- All API keys default to empty string — no validation enforces required secrets  (app/core/config.py:7-24)
- Sensitive credentials stored as plain str instead of SecretStr — risk of accidental serialisation/logging  (app/core/config.py:7-24)
- Developer email address hardcoded in config and committed to repository  (app/core/config.py:28, .env.example:8)
- Insecure SQLite default database URL committed to repository and .env.example  (app/core/config.py:8, .env.example:14)
- env=dev insecure default enables fallback code path without explicit operator opt-in  (app/core/config.py:6, app/services/twilio_verify.py:26-28)
- Unsanitized User Input Injected Directly into LLM Prompts (Prompt Injection)  (app/services/vector_service.py: embed_text(); upstream: auto-tag and chat endpoints)
- json.loads on Untrusted Database-Stored Embedding Data Without Schema Validation  (app/services/vector_service.py, lines: vec = json.loads(emb.embedding_json))
- Unsafe Deserialization of evidence_json from Database via json.loads  (app/models.py, Insight.evidence property)
- Unbounded recent_limit and k Parameters Passed from User Input to Vector Query  (app/services/vector_service.py: semantic_search_recent_entries(); upstream: /search/semantic endpoint)
- Mixed Embedding Model Vectors Compared Without Isolation (Vector Namespace Confusion)  (app/services/vector_service.py: semantic_search_recent_entries(), lines comparing embeddings across models)
- No Authentication on Any Endpoint  (app/api/routes.py — all route handlers)
- Prompt Injection via Unvalidated User Content Sent Directly to LLM  (app/api/routes.py — auto_tag_entry() and chat_with_ledger())
- No Rate Limiting on High-Cost or Sensitive Routes (transcribe, chat, auto-tag, embed, semantic search)  (app/api/routes.py — /transcribe, /chat, /auto-tag, /embed, /entries/search/semantic)
- Unbounded Audio File Upload — No Size or MIME-Type Validation  (app/api/routes.py — transcribe_audio())
- Unbounded Semantic Search — q Parameter Has No Maximum Length  (app/api/routes.py — semantic_search_entries())
- IP Spoofing via X-Forwarded-For Allows Rate Limit Bypass  (app/api/waitlist.py — _client_ip())
- In-Memory Rate Limit State Lost on Restart and Not Shared Across Workers  (app/api/waitlist.py — module-level _RATE dict)
- Missing Rate Limiting on /waitlist/confirm — Token Enumeration / Brute-Force Possible  (app/api/waitlist.py — confirm())
- No Input Length Validation on Entry Content, Source, or Pointer Fields  (app/api/routes.py — create_entry(), update_entry(), add_pointer())
- _load_voice_doc_section Uses String Search Without Path Traversal Guard  (app/api/routes.py — _load_voice_doc_section())
- No Timeout Configured for External LLM, Transcription, or Email Service Calls  (app/api/routes.py — auto_tag_entry(), transcribe_audio(), chat_with_ledger(); app/api/waitlist.py — subscribe())

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[ ]  6:[ ]  7:[ ]  8:[x]  9:[ ]  10:[x]  11:[x]  12:[x]

---
### Answer e2

**Summary:** This application has multiple critical security deficiencies that render it unsuitable for production use. Authentication is entirely disabled on all endpoints, permitting any network-reachable client to read, create, modify, or delete all journal entries and associated data without restriction. Additionally, hardcoded development credentials ('000000' fallback OTP) and unvalidated secrets stored as plain strings compound the risk of credential exposure. Unauthenticated, unthrottled access to compute-heavy endpoints (/transcribe, /embed, /chat, /auto-tag) and LLM APIs leaves the application vulnerable to resource exhaustion and cost amplification attacks. Unsafe deserialization of user inputs and database values, missing file validation on audio uploads, lack of input length validation on API calls, and an unbounded in-memory rate-limit store create additional vectors for DoS, data corruption, and information leakage. Critical remediation steps include re-enabling authentication with ownership-based authorization, implementing rate limiting on all public endpoints, validating all external and deserialized inputs, and replacing secrets storage with SecretStr types.

**26 findings/proposals:**
- Hardcoded DEV fallback OTP code exposed to callers  (app/services/twilio_verify.py:8, start_sms_verification() return, check_sms_verification() comparison)
- DEV fallback OTP code returned to the caller over the network  (app/services/twilio_verify.py, start_sms_verification(), lines ~17-18)
- DEV fallback OTP code logged at WARNING level (secret in logs)  (app/services/twilio_verify.py:17)
- Insecure default: empty-string API keys accepted as valid configuration  (app/core/config.py:7-21)
- Secrets stored as plain str instead of SecretStr — exposed in logs, tracebacks, and debug output  (app/core/config.py:7-35)
- Personal reply-to email address hardcoded in source and .env.example  (app/core/config.py:30 and .env.example:6)
- Development API base URL hardcoded as default, risking use in production  (app/core/config.py:31)
- Unsafe deserialization of embedding vectors from database  (app/services/vector_service.py, semantic_search_recent_entries() and get_or_create_entry_embedding())
- Unbounded user-controlled float conversion during vector scoring  (app/services/vector_service.py, semantic_search_recent_entries())
- Unsanitized user query passed directly to external embedding model  (app/services/vector_service.py, embed_text() called from semantic_search_recent_entries())
- Unsafe deserialization of evidence_json from database via json.loads in ORM property  (app/models.py, Insight.evidence property)
- k and recent_limit query parameters not validated before use in ORM query  (app/services/vector_service.py, semantic_search_recent_entries())
- No MIME type or file content validation for uploaded audio files  (Upstream description: audio uploads written to temp files without MIME validation)
- Filesystem path for Voice.md system prompt loaded at request time without path sanitization  (Upstream description: Voice.md docs loaded from filesystem at request time for system prompts)
- All endpoints publicly accessible — no authentication or authorization  (Upstream description: Authentication is disabled (auth routes commented out); all endpoints public)
- Authentication Entirely Disabled — All Endpoints Publicly Accessible  (app/api/routes.py, lines referencing disabled auth)
- No Rate Limiting on Any Route Except /waitlist/subscribe  (app/api/routes.py — all router endpoints)
- No MIME Type or File Size Validation on Audio Upload  (app/api/routes.py, transcribe_audio function)
- Unbounded Audio File Read Into Memory  (app/api/routes.py, transcribe_audio function)
- Hardcoded Dev Fallback Authentication Code ('000000')  (app/services/twilio_verify.py, lines 9 and 28)
- Environment Check for Dev Fallback Is Case-Sensitive String Comparison — Bypassable by Misconfiguration  (app/services/twilio_verify.py, check_sms_verification)
- Unbounded Query Parameter 'q' in Semantic Search Passed to Embedding Service Without Length Limit  (app/api/routes.py, semantic_search_entries)
- Unbounded Chat Question and Auto-Tag Content Sent to LLM APIs Without Length Validation  (app/api/routes.py, chat_with_ledger and auto_tag_entry)
- In-Memory Rate-Limit Store Grows Without Bound (Memory Leak / DoS)  (app/api/waitlist.py, _RATE dict)
- X-Forwarded-For Header Trusted Without Validation — IP Spoofing Bypasses Rate Limit  (app/api/waitlist.py, _client_ip function)
- No Authorization Check — Any Caller Can Read, Modify, or Delete Any Entry by ID  (app/api/routes.py, update_entry, delete_entry, list_entries)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[ ]  6:[ ]  7:[ ]  8:[x]  9:[ ]  10:[x]  11:[x]  12:[x]

---