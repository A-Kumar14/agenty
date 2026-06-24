from __future__ import annotations

from typing import Callable

from agenty.models import ContextBundle

# (text, model) -> token count. Model-aware so each node is counted with its own
# tokenizer, not a pinned one.
Counter = Callable[[str, str], int]


def split_input_tokens(bundle: ContextBundle, model: str, counter: Counter) -> dict:
    """Attribute input tokens to the file segment vs the upstream segment, using the
    node's own model. Diagnostic only; the run's true cost uses the API's reported
    usage total. `counter(text, model) -> int` is injectable so tests need no network."""
    files_text = "\n".join(cf.content for cf in bundle.code_context)
    upstream_text = "\n".join(bundle.upstream_findings)
    return {
        "file_input_tokens": counter(files_text, model) if files_text else 0,
        "upstream_input_tokens": counter(upstream_text, model) if upstream_text else 0,
    }


def anthropic_counter(client) -> Counter:
    """Real model-aware counter backed by the Messages count_tokens endpoint."""
    def _count(text: str, model: str) -> int:
        if not text:
            return 0
        r = client.messages.count_tokens(
            model=model, messages=[{"role": "user", "content": text}])
        return r.input_tokens
    return _count
