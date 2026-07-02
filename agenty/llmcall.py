"""Shared structured-output call with retries — used by roles.py and planner.py.

Same retry discipline as runner.py: the messages.parse path intermittently 400s on
large inputs (proven transient in Phase 0), and the SDK does not auto-retry 400s.
"""
from __future__ import annotations

import os
import time


_MAX_TOKENS = 16384
_MAX_ATTEMPTS = 5


def get_client():
    import anthropic

    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if key and not key.isascii():
        raise ValueError("ANTHROPIC_API_KEY contains non-ASCII characters")
    return anthropic.Anthropic()


def parse_structured(client, prompt: str, schema: type, model: str,
                     usage: dict | None = None):
    """One structured call, retried with backoff. If `usage` dict is given,
    accumulates input_tokens/output_tokens into it (planner overhead accounting)."""
    last_err: Exception | None = None
    for attempt in range(_MAX_ATTEMPTS):
        if attempt > 0:
            time.sleep(min(2 ** attempt, 10))
        try:
            resp = client.messages.parse(
                model=model,
                max_tokens=_MAX_TOKENS,
                messages=[{"role": "user", "content": prompt}],
                output_format=schema,
            )
            if resp.parsed_output is None:
                raise ValueError(f"no parsed output (stop_reason={resp.stop_reason})")
            if usage is not None:
                usage["input_tokens"] = usage.get("input_tokens", 0) + resp.usage.input_tokens
                usage["output_tokens"] = usage.get("output_tokens", 0) + resp.usage.output_tokens
            return resp.parsed_output
        except Exception as e:  # noqa: BLE001 - retry on any failure (API or parse)
            last_err = e
    raise ValueError(f"structured call failed after {_MAX_ATTEMPTS} tries: {last_err}") from last_err
