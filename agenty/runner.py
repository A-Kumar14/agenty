from __future__ import annotations

import os
import time

import anthropic

from agenty.bundle import render_prompt
from agenty.models import ContextBundle, NodeOutput, Subgoal

# agent_type -> concrete model id (aliases, per the Claude API reference)
MODEL_FOR = {
    "haiku": "claude-haiku-4-5",
    "sonnet": "claude-sonnet-4-6",
    "opus": "claude-opus-4-8",
}

_SYSTEM = (
    "You are a security analysis agent. Use ONLY the context provided in the user "
    "message; never assume code, files, or findings beyond it. Report concrete, "
    "evidence-backed security findings; quote the offending line in `evidence`. "
    "Do not modify code."
)

_MAX_TOKENS = 16384   # headroom — near-cap structured outputs are failure-prone
_MAX_ATTEMPTS = 5     # retries with backoff for transient API 400s / parse failures

# Lazily constructed so importing this module never requires ANTHROPIC_API_KEY
# (keeps the deterministic test suite collectable without a key).
_client: anthropic.Anthropic | None = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        # Boundary check: a non-ASCII char in the key (commonly an em-dash from
        # copy-paste auto-formatting / macOS Smart Dashes) can't go in the
        # x-api-key HTTP header and otherwise surfaces as an opaque httpx
        # UnicodeEncodeError deep in the SDK. Fail loudly and specifically.
        key = os.environ.get("ANTHROPIC_API_KEY", "")
        if key and not key.isascii():
            bad = [i for i, c in enumerate(key) if ord(c) > 127]
            raise ValueError(
                f"ANTHROPIC_API_KEY contains non-ASCII character(s) at position(s) "
                f"{bad} (often an em-dash from copy-paste). Re-copy the key as plain "
                f"ASCII, or run: export ANTHROPIC_API_KEY="
                f"$(python3 -c \"import os;print(os.environ['ANTHROPIC_API_KEY']"
                f".replace(chr(0x2014),'-').replace(chr(0x2013),'-'))\")"
            )
        _client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env
    return _client


def run_node(node: Subgoal, bundle: ContextBundle,
             output_schema: type = NodeOutput) -> tuple[object, dict, int]:
    """Run one node as an independent, one-shot SDK completion.

    Returns (output, usage, retries). The prompt is built by render_prompt (the
    single assembly path), so the model sees only the curated bundle. Structured
    outputs (messages.parse with output_format) guarantee the response validates
    against NodeOutput, so no JSON scraping is needed; we still retry once in case
    a response is truncated or refused."""
    prompt = render_prompt(bundle)
    model = MODEL_FOR[node.agent_type]

    client = _get_client()
    last_err: Exception | None = None
    # Retry with exponential backoff. The structured-output (messages.parse) path
    # intermittently 400s on large inputs under load — proven transient (identical
    # input succeeds on a fresh call), and the SDK does NOT auto-retry 400s. So we
    # retry several times with a pause; a genuine bad request still fails every try.
    for attempt in range(_MAX_ATTEMPTS):
        if attempt > 0:
            time.sleep(min(2 ** attempt, 10))  # 2s, 4s, 8s, 10s between tries
        try:
            resp = client.messages.parse(
                model=model,
                max_tokens=_MAX_TOKENS,
                system=_SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                output_format=output_schema,
            )
            output = resp.parsed_output
            if output is None:  # refusal or truncation -> no parsed object
                raise ValueError(f"no parsed output (stop_reason={resp.stop_reason})")
            usage = {
                "input_tokens": resp.usage.input_tokens,
                "output_tokens": resp.usage.output_tokens,
            }
            return output, usage, attempt
        except Exception as e:  # noqa: BLE001 - retry on any failure (API or parse)
            last_err = e
    raise ValueError(
        f"node {node.id} did not produce valid output after {_MAX_ATTEMPTS} tries: {last_err}"
    ) from last_err
