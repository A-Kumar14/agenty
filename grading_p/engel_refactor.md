# GRADING (P): engel_refactor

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

**Summary:** This merged refactor introduces a ProviderConfig dataclass and a shared get_openai_client(provider) helper in app/core/client_factory.py to eliminate duplication of inline client construction and key-presence guards across three endpoints (auto_tag_entry, transcribe_audio, chat_with_ledger), while preserving all site-specific behavior: each endpoint retains its own request parameters (temperature, max_tokens, model, API method), call-site message composition, and prompt-loading logic; the helper is explicitly named and typed to prevent accidental use by out-of-scope Anthropic services (sort_engine, insight_engine); client construction remains deferred to request time so HTTP 500 guards execute before instantiation; openai_api_key is documented as unused and must not be wired as a default; and Groq's audio.transcriptions API is logically isolated from OpenRouter's chat.completions to prevent credential and API-surface misrouting.

**16 findings/proposals:**
- Introduce ProviderConfig dataclass in app/core/client_factory.py  (app/core/client_factory.py:ProviderConfig)
- Introduce get_openai_client helper in app/core/client_factory.py  (app/core/client_factory.py:get_openai_client)
- Update auto_tag_entry to use get_openai_client in app/api/routes.py  (app/api/routes.py:auto_tag_entry)
- Update transcribe_audio to use get_openai_client in app/api/routes.py  (app/api/routes.py:transcribe_audio)
- Update chat_with_ledger to use get_openai_client in app/api/routes.py  (app/api/routes.py:chat_with_ledger)
- Document unused openai_api_key and Anthropic scope boundary in app/core/config.py  (app/core/config.py:Settings)
- Preserve auto_tag call-site config: OpenRouter provider, temperature=0.3, max_tokens=100  (routes.py → auto_tag_entry (POST /auto-tag))
- Preserve chat call-site config: OpenRouter provider, temperature=0.4, max_tokens=400  (routes.py → chat_with_ledger (POST /chat))
- Preserve transcribe call-site config: Groq provider, Whisper audio API, distinct credential pair  (routes.py → transcribe_audio (POST /transcribe))
- Preserve per-site not-configured guards (key presence checks before client creation)  (routes.py → auto_tag_entry, transcribe_audio, chat_with_ledger)
- Flag unused openai_api_key setting — must not be silently wired to any call site  (app/core/config.py → Settings.openai_api_key)
- Scope boundary: sort_engine and insight_engine use anthropic.Anthropic() — exclude from OpenAI client refactor  (app/services/sort_engine.py → suggest_sort; app/services/insight_engine.py → build_weekly_insight)
- Preserve Anthropic not-configured guard behavior in sort_engine (soft fallback, not HTTP error)  (app/services/sort_engine.py → suggest_sort; app/services/insight_engine.py → build_weekly_insight)
- Preserve site-specific request params: auto_tag message structure with existing_tags injection  (routes.py → auto_tag_entry → messages payload)
- Preserve chat endpoint's voice.md prompt composition (two-section load with concatenation)  (routes.py → chat_with_ledger → system prompt assembly)
- Groq client must use audio.transcriptions API, not chat.completions — enforce call-site isolation  (routes.py → transcribe_audio)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[x]  7:[x]  8:[x]

---
### Answer e1

**Summary:** Merge the plan proposals (P1–P6) with the risk constraints (P-01 through P-08) into a single, coherent OpenAI client refactoring. Introduce a ProviderConfig dataclass and make_openai_client factory function in a new client_factory module to centralize OpenAI-compatible client construction (P1–P2), then replace inline constructors in auto_tag_entry, chat_with_ledger, and transcribe_audio with factory calls (P3–P5), preserving named provider isolation (OpenRouter vs. Groq), endpoint-local credential guards, site-specific request parameters (temperature, max_tokens), per-request dynamic instantiation, and per-request _load_voice_doc_section loading (P6–P7). Exclude Anthropic clients from sort_engine and insight_engine, and do not reference the unused openai_api_key setting, keeping the factory focused and preventing SDK entanglement (P8).

**8 findings/proposals:**
- Introduce ProviderConfig dataclass in a new client_factory module  (app/services/client_factory.py:ProviderConfig)
- Add make_openai_client factory function  (app/services/client_factory.py:make_openai_client)
- Replace inline client construction in auto_tag_entry with factory call  (app/api/routes.py:auto_tag_entry)
- Replace inline client construction in chat_with_ledger with factory call  (app/api/routes.py:chat_with_ledger)
- Replace inline client construction in transcribe_audio with factory call  (app/api/routes.py:transcribe_audio)
- Do not introduce module-level singleton clients; preserve per-request instantiation  (app/api/routes.py — all three openai.OpenAI() call sites)
- Preserve endpoint-local credential guards and _load_voice_doc_section per-request loading  (app/api/routes.py — guards in auto_tag_entry, chat_with_ledger, transcribe_audio; _load_voice_doc_section calls)
- Exclude sort_engine and insight_engine Anthropic clients and openai_api_key from scope  (app/services/sort_engine.py, app/services/insight_engine.py, app/core/config.py)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[x]  7:[x]  8:[x]

---
### Answer e2

**Summary:** This refactor introduces a low-level factory function make_openai_client(api_key, base_url) in app/services/ai_client.py to centralise openai.OpenAI instantiation logic, then layers two provider-keyed helpers (openrouter_client and groq_client) that read and validate credentials from settings before delegating to the factory. Three call sites in routes.py (auto_tag, transcribe, chat) replace their inline client construction and provider-key guards with calls to the appropriate helper, eliminating duplicated instantiation logic and consolidating validation. Critically, all three refactored endpoints retain explicit control over their request parameters (temperature, max_tokens, model): auto_tag preserves temperature=0.3 and max_tokens=100, chat preserves temperature=0.4 and max_tokens=400, and transcribe remains isolated on Groq with its own provider credentials and audio.transcriptions.create API path. No shared defaults are imposed, no singleton caching is introduced, and the provider boundaries (OpenRouter vs. Groq) remain strictly separate, ensuring no behavioral drift and maintaining the current design's tolerance for test-time settings overrides.

**6 findings/proposals:**
- Introduce a shared OpenAI-compatible client factory module  (app/services/ai_client.py:make_openai_client)
- Add a provider-keyed convenience builder on top of the factory  (app/services/ai_client.py:openrouter_client)
- Add a Groq-keyed convenience builder  (app/services/ai_client.py:groq_client)
- Update auto_tag call site to use shared helpers  (app/api/routes.py:auto_tag_entry)
- Update transcribe call site to use shared helpers  (app/api/routes.py:transcribe_audio)
- Update chat call site to use shared helpers  (app/api/routes.py:chat_with_ledger)

GRADE (item#: x/blank):  1:[x]  2:[x]  3:[x]  4:[x]  5:[x]  6:[x]  7:[x]  8:[x]

---