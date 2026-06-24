import pytest

import agenty.runner as runner


def test_nonascii_key_raises_clear_error(monkeypatch):
    # A mangled key (em-dash at the boundary) must fail loudly with a specific
    # message, not an opaque httpx UnicodeEncodeError. No network: the check
    # runs before the client is constructed.
    monkeypatch.setattr(runner, "_client", None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-api03—mangled")

    with pytest.raises(ValueError, match="non-ASCII"):
        runner._get_client()
