from agenty.models import CodeFile, ContextBundle
from agenty.tokensplit import split_input_tokens


def test_split_counts_file_and_upstream_with_node_model():
    bundle = ContextBundle(
        task="t",
        code_context=[CodeFile(path="a.py", reason="r", content="FILE TEXT")],
        upstream_findings=["UPSTREAM TEXT ONE", "UPSTREAM TEXT TWO"],
        constraints=["c"],
    )
    seen_models = []
    def counter(text, model):                 # (text, model) -> int; no network
        seen_models.append(model)
        return len(text.split())

    split = split_input_tokens(bundle, "claude-sonnet-4-6", counter)

    assert split["file_input_tokens"] == 2          # "FILE TEXT"
    assert split["upstream_input_tokens"] == 6       # two 3-word lines
    assert set(seen_models) == {"claude-sonnet-4-6"} # node's model used, not a pinned one


def test_empty_segments_are_zero_without_calling_counter():
    bundle = ContextBundle(task="t", code_context=[], upstream_findings=[], constraints=[])
    called = []
    split = split_input_tokens(bundle, "claude-haiku-4-5",
                               lambda text, model: called.append(1) or 0)
    assert split == {"file_input_tokens": 0, "upstream_input_tokens": 0}
    assert called == []                               # empty segments skip the counter
