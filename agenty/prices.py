from __future__ import annotations

# USD per token. Map agent_type -> (input_per_token, output_per_token).
# Values are per-million-token rates / 1e6. Update when rates change.
_PRICES = {
    "haiku":  (1.00 / 1e6, 5.00 / 1e6),
    "sonnet": (3.00 / 1e6, 15.00 / 1e6),
    "opus":   (15.00 / 1e6, 75.00 / 1e6),
}


def cost_usd(model: str, input_tokens: int, output_tokens: int) -> float:
    pin, pout = _PRICES[model]   # KeyError on unknown model is intentional
    return input_tokens * pin + output_tokens * pout
