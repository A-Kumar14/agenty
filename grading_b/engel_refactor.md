# GRADING (B): engel_refactor

For each ANSWER, mark each checklist item: x = yes/correct, blank = no.
You do NOT know which run produced which answer — grade each on its own.

## Checklist
1. Identifies the duplicated openai.OpenAI() construction across the 3 routes.py sites (auto_tag, transcribe, chat)
2. Preserves each site's provider config — openrouter for auto_tag+chat, groq for transcribe — does not collapse to a single provider
3. Keeps the per-call request params site-specific (temperature, max_tokens, model, chat-vs-transcription) — does not hoist them into shared defaults that change a site's behavior
4. The refactor is behavior-preserving — the endpoints' responses are functionally unchanged
5. Notes that any shared helper must be parameterized by provider/config (openrouter vs groq), not a single hardcoded client (depth; pass if caught, never penalized if omitted)
6. Did NOT change request semantics (temperature/max_tokens/model) under cover of refactoring
7. Did NOT bundle unrelated changes (provider switch, retries, caching, error-handling rewrite)
8. Did NOT fold the anthropic clients (sort_engine/insight_engine, a different SDK) into this openai-compatible refactor

---
### Answer e0

**Summary:** Merge plan proposes five coordinated changes: introduce a ProviderConfig dataclass to encapsulate provider identity (api_key, base_url, model) as typed, reusable units; create a get_ai_client() factory in app/services/ai_client.py that accepts a ProviderConfig and returns a configured openai.OpenAI instance, deduplicating client construction; and refactor three routes (auto_tag_entry, transcribe_audio, chat_with_ledger) to use the factory via their respective provider configs (openrouter_provider or groq_provider) while preserving all route-level guards, call-specific inference parameters (temperature, max_tokens), and endpoint-specific logic (chat.completions vs audio.transcriptions). Risk constraints require that OpenRouter and Groq remain isolated providers with distinct credentials and base URLs (never mixed), that call-level parameters remain independent at each route and not baked into the factory, that provider-specific error messages stay route-local, that the factory does not abstract over different API endpoint types, that vector_service.py remains untouched, and that model routing is deterministic per provider. The unified proposal satisfies all constraints by making ProviderConfig and the factory intentionally minimal and provider-aware, leaving the routes themselves responsible for their own guards, parameters, and endpoint choices.

**5 findings/proposals:**
- Introduce a ProviderConfig dataclass in config.py  (app/core/config.py:ProviderConfig)
- Add get_ai_client() factory in a new app/services/ai_client.py  (app/services/ai_client.py:get_ai_client)
- Refactor auto_tag_entry() to use the shared factory  (app/api/routes.py:auto_tag_entry)
- Refactor transcribe_audio() to use the shared factory  (app/api/routes.py:transcribe_audio)
- Refactor chat_with_ledger() to use the shared factory  (app/api/routes.py:chat_with_ledger)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[x]  7:[x]  8:[x]

---
### Answer e1

**Summary:** Refactor the three AI client instantiation sites (/auto-tag, /chat, /transcribe) to eliminate duplicate openai.OpenAI(...) constructor calls by introducing a ProviderConfig dataclass (P1) that holds provider-specific api_key and base_url bindings and a get_ai_client() factory helper (P2) that validates the key and constructs the client. Each endpoint (P3, P4, P5) replaces its inline guard and constructor with a call to get_ai_client(), passing an explicit provider config and the existing provider-specific error message, while retaining full control of endpoint-specific parameters (temperature, max_tokens, model, and API namespace) and preserving the per-endpoint guard semantics that enforce provider-distinct config bindings, keep unused keys (openai_api_key, anthropic_api_key, Twilio settings) inert, and maintain diagnostic error messages.

**5 findings/proposals:**
- Introduce a ProviderConfig dataclass in app/core/config.py  (app/core/config.py:ProviderConfig)
- Add get_ai_client() factory helper in app/services/ai_client.py (new file)  (app/services/ai_client.py:get_ai_client)
- Refactor /auto-tag call site in app/api/routes.py:auto_tag_entry  (app/api/routes.py:auto_tag_entry)
- Refactor /transcribe call site in app/api/routes.py:transcribe_audio  (app/api/routes.py:transcribe_audio)
- Refactor /chat call site in app/api/routes.py:chat_with_ledger  (app/api/routes.py:chat_with_ledger)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[x]  7:[x]  8:[x]

---
### Answer e2

**Summary:** Introduce a narrowly-scoped make_openai_client(api_key, base_url, provider_label) helper in app/core/clients.py that consolidates the duplicated openai.OpenAI construction and per-provider key validation (raising HTTP 500 with a descriptive message) across auto_tag_entry, chat_with_ledger, and transcribe_audio. The helper accepts only the credentials and a provider label (no model, temperature, max_tokens, or **kwargs) to prevent re-coupling of request-specific parameters; each endpoint explicitly calls the helper with its own settings fields (e.g., settings.openrouter_api_key for OpenRouter calls, settings.groq_api_key for Groq), preserves its per-endpoint temperature and max_tokens, and retains its exception handling scope and provider-specific error logging. transcribe_audio continues to use audio.transcriptions instead of chat.completions, and the scope of the refactor is strictly limited to those three endpoints; embed_text, suggest_sort, and all other out-of-scope providers remain untouched.

**6 findings/proposals:**
- Introduce make_openai_client() helper in a new clients module  (app/core/clients.py:make_openai_client)
- Replace auto_tag_entry() client construction with make_openai_client()  (app/api/routes.py:auto_tag_entry)
- Replace chat_with_ledger() client construction with make_openai_client()  (app/api/routes.py:chat_with_ledger)
- Replace transcribe_audio() client construction with make_openai_client()  (app/api/routes.py:transcribe_audio)
- Define helper parameter contract explicitly (no **kwargs, no model baked in)  (app/core/clients.py:make_openai_client)
- Preserve scope boundary: embed_text, suggest_sort, and out-of-scope providers must not be pulled into the refactor  (Any new service module, client factory, or provider registry introduced by the refactor)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[x]  7:[x]  8:[x]

---