import agenty.runner as runner
from agenty.models import ContextBundle, ProposalOutput, Subgoal


class _FakeResp:
    def __init__(self, parsed):
        self.parsed_output = parsed
        self.stop_reason = "end_turn"
        class U: input_tokens = 10; output_tokens = 5
        self.usage = U()


def test_run_node_validates_against_passed_schema(monkeypatch):
    node = Subgoal(id="impl", description="propose", depends_on=[], agent_type="haiku",
                   code_context=[], constraints=[])
    bundle = ContextBundle(task="propose", code_context=[], upstream_findings=[], constraints=[])
    want = ProposalOutput(proposals=[], summary="ok")

    class FakeMessages:
        def parse(self, **kwargs):
            assert kwargs["output_format"] is ProposalOutput   # schema threaded through
            return _FakeResp(want)

    class FakeClient:
        messages = FakeMessages()

    monkeypatch.setattr(runner, "_client", FakeClient())
    out, usage, retries = runner.run_node(node, bundle, output_schema=ProposalOutput)
    assert out == want and usage["input_tokens"] == 10 and retries == 0
