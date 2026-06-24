# SDK surface (resolved Task 0)

Decision: use the plain **`anthropic`** SDK, not `claude-agent-sdk`. Each node is a
one-shot completion (build prompt → get JSON → read usage); the Agent SDK's tool
loop / subagent machinery is exactly what the orchestrator reimplements, and it
drags in a Node dependency. The `run_node` seam means a heavier harness can be
swapped in later for tool-using nodes without touching anything above it.

Package: `anthropic>=0.111` (installed via `uv add anthropic`).

## Resolved against the authoritative Claude API reference (claude-api skill)

1. **Package string / import:** `import anthropic`; `client = anthropic.Anthropic()`
   (reads `ANTHROPIC_API_KEY` from env).

2. **Structured output (the reliability win):** `client.messages.parse(...,
   output_format=NodeOutput)` returns `response.parsed_output` as a validated
   `NodeOutput`. Structured outputs are GA on Haiku 4.5 / Sonnet 4.6 / Opus 4.8.
   Our schema (Literal enums + nested `Finding` objects, no length/recursive
   constraints) is compatible. This is a hard schema guarantee — no JSON scraping,
   no parse-retry. The structured-output risk the plan flagged is therefore
   retired by construction.

3. **Token usage fields:** `response.usage.input_tokens` and
   `response.usage.output_tokens` (typed attributes on the response).

4. **Model selection:** `model=` on the call. Aliases:
   - haiku  -> `claude-haiku-4-5`
   - sonnet -> `claude-sonnet-4-6`
   - opus   -> `claude-opus-4-8`

5. **Sync, not async:** `messages.parse` is synchronous. `run_node` is a plain
   function — no `asyncio.run`, no event loop. The async-retry concern from the
   plan no longer applies. Phase 1 concurrency would use threads or
   `AsyncAnthropic` behind the same `run_node` seam.

## Not live-verified yet

`ANTHROPIC_API_KEY` is not reachable from the build environment's shell (not in
profiles, not an `ant` credential), so the Tier 4 live smoke and the Task 7 full
run have NOT been executed here. They are written and ready; run them in a shell
where the key is exported. See the runbook the assistant provided.
