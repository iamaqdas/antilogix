"""Smoke tests for v1 primitives."""

from antilogix.core.lifecycle import LifecycleManager
from antilogix.runtime.bootstrap import run_v1_agent


def test_reference_agent_run():
    LifecycleManager.reset()
    context = run_v1_agent("reference", "reference", prompt="Hello")

    assert context.done is True
    assert context.turn == 1
    assert len(context.messages) == 2
    assert context.messages[0]["role"] == "user"
    assert context.messages[1]["role"] == "assistant"
    assert "[reference] Response to: Hello" in context.messages[1]["content"]
