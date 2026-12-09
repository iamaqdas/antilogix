import asyncio
import base64
import json
from types import SimpleNamespace
from typing import List, Literal, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from antilogix.adapters import (
    ClaudeAdapter,
    GeminiAdapter,
    GroqAdapter,
    OpenAIAdapter,
    create_llm_adapter,
)
from antilogix.agents.base import BaseAgent
from antilogix.container import ServiceContainer
from antilogix.interfaces import ToolCall
from antilogix.tools import Tool


def _sample_tool_schema():
    def get_weather(location: str, days: Optional[int] = 1, tags: Optional[List[str]] = None) -> str:
        """Get weather forecast."""
        return f"{location}:{days}:{tags}"

    return Tool(get_weather).schema


# ---------------------------------------------------------------------------
# Tool schema & async execution
# ---------------------------------------------------------------------------

def test_tool_schema_maps_modern_python_types():
    def search(
        query: str,
        limit: int = 5,
        tags: Optional[List[str]] = None,
        mode: Literal["fast", "accurate"] = "fast",
    ) -> str:
        """Search items."""
        return query

    schema = Tool(search).schema
    props = schema["function"]["parameters"]["properties"]
    assert props["query"]["type"] == "string"
    assert props["limit"]["type"] == "integer"
    assert props["tags"] == {"type": "array", "items": {"type": "string"}, "description": "tags"}
    assert props["mode"]["type"] == "string"
    assert props["mode"]["enum"] == ["fast", "accurate"]
    assert schema["function"]["parameters"]["required"] == ["query"]


def test_tool_aexecute_supports_sync_and_async():
    def sync_fn(x: int) -> int:
        return x + 1

    async def async_fn(x: int) -> int:
        return x + 2

    assert asyncio.run(Tool(sync_fn).aexecute(x=3)) == 4
    assert asyncio.run(Tool(async_fn).aexecute(x=3)) == 5


# ---------------------------------------------------------------------------
# ServiceContainer & factory routing
# ---------------------------------------------------------------------------

def test_container_routes_all_providers(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-openai")
    monkeypatch.setenv("GEMINI_API_KEY", "gem-key")
    monkeypatch.setenv("GROQ_API_KEY", "gsk-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-key")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "ds-key")

    cases = [
        ("openai", OpenAIAdapter),
        ("OpenAI", OpenAIAdapter),
        ("gemini", GeminiAdapter),
        ("google", GeminiAdapter),
        ("groq", GroqAdapter),
        ("claude", ClaudeAdapter),
        ("anthropic", ClaudeAdapter),
        ("ollama", OpenAIAdapter),
        ("deepseek", OpenAIAdapter),
    ]

    for provider_name, expected_cls in cases:
        ServiceContainer._instance = None
        container = ServiceContainer.get_instance()
        container.register_provider_by_config({"llm": {"provider": provider_name}})
        assert isinstance(container.get_llm(), expected_cls), provider_name

    # Explicit OpenAI-compat override for Gemini still works
    adapter = create_llm_adapter({"provider": "gemini", "api_mode": "openai", "api_key": "k"})
    assert isinstance(adapter, OpenAIAdapter)


# ---------------------------------------------------------------------------
# OpenAIAdapter: Chat Completions, reasoning models, and Responses API
# ---------------------------------------------------------------------------

def test_openai_chat_completions_and_zero_temperature():
    adapter = OpenAIAdapter({"provider": "openai", "api_key": "sk-test", "model": "gpt-4o"})
    mock_msg = SimpleNamespace(content="Hello back", tool_calls=None)
    mock_resp = SimpleNamespace(choices=[SimpleNamespace(message=mock_msg)])
    adapter.client.chat.completions.create = AsyncMock(return_value=mock_resp)

    out = asyncio.run(adapter.generate("Hi", model=None, temperature=0.0))
    assert out == "Hello back"
    first_kwargs = adapter.client.chat.completions.create.call_args.kwargs
    assert first_kwargs["model"] == "gpt-4o"
    assert first_kwargs["temperature"] == 0.0
    assert "tools" not in first_kwargs
    assert "tool_choice" not in first_kwargs

    out_explicit = asyncio.run(adapter.generate("Hi", model="gpt-4.1-mini", temperature=0.2))
    assert out_explicit == "Hello back"

    call_kwargs = adapter.client.chat.completions.create.call_args.kwargs
    assert call_kwargs["model"] == "gpt-4.1-mini"
    assert call_kwargs["temperature"] == 0.2


def test_openai_reasoning_model_chat_completions_adjusts_params():
    adapter = OpenAIAdapter({
        "provider": "openai",
        "api_key": "sk-test",
        "model": "o3-mini",
        "temperature": 0.7,
        "max_tokens": 2048,
        "reasoning_effort": "high",
    })
    tc = SimpleNamespace(
        id="call_1",
        function=SimpleNamespace(name="get_weather", arguments='{"location": "Paris"}'),
    )
    mock_msg = SimpleNamespace(content=None, tool_calls=[tc])
    mock_resp = SimpleNamespace(choices=[SimpleNamespace(message=mock_msg)])
    adapter.client.chat.completions.create = AsyncMock(return_value=mock_resp)

    out = asyncio.run(adapter.generate("Weather?", tools=[_sample_tool_schema()]))
    assert isinstance(out, list) and len(out) == 1
    assert isinstance(out[0], ToolCall)
    assert out[0].name == "get_weather"
    assert out[0].arguments == {"location": "Paris"}
    assert out[0].function.name == "get_weather"

    call_kwargs = adapter.client.chat.completions.create.call_args.kwargs
    assert "temperature" not in call_kwargs
    assert call_kwargs["max_completion_tokens"] == 2048
    assert "max_tokens" not in call_kwargs
    assert call_kwargs["reasoning_effort"] == "high"
    assert call_kwargs["messages"][0]["role"] == "developer"


def test_openai_responses_api_auto_and_explicit():
    adapter = OpenAIAdapter({
        "provider": "openai",
        "api_key": "sk-test",
        "model": "gpt-5-pro",
        "reasoning_effort": "medium",
    })
    fc_item = SimpleNamespace(
        type="function_call",
        id="fc_1",
        call_id="call_abc",
        name="get_weather",
        arguments='{"location": "Tokyo"}',
    )
    mock_resp = SimpleNamespace(output=[fc_item], output_text="")
    adapter.client.responses.create = AsyncMock(return_value=mock_resp)

    history = [
        {"role": "system", "content": "Be concise."},
        {"role": "user", "content": "Tokyo weather?"},
    ]
    out = asyncio.run(adapter.generate(history, model="gpt-5-pro", tools=[_sample_tool_schema()]))
    assert isinstance(out, list) and out[0].id == "call_abc"
    assert out[0].arguments == {"location": "Tokyo"}

    req = adapter.client.responses.create.call_args.kwargs
    assert req["instructions"] == "Be concise."
    assert req["reasoning"] == {"effort": "medium"}
    assert "temperature" not in req
    assert req["tools"][0] == {
        "type": "function",
        "name": "get_weather",
        "description": "Get weather forecast.",
        "parameters": _sample_tool_schema()["function"]["parameters"],
    }

    # Now verify tool output round-trip + output_text return
    text_resp = SimpleNamespace(output=[], output_text="It is sunny in Tokyo.")
    adapter.client.responses.create = AsyncMock(return_value=text_resp)
    history.extend([
        {"role": "assistant", "content": None, "tool_calls": [out[0].to_dict()]},
        {"role": "tool", "tool_call_id": "call_abc", "name": "get_weather", "content": "Sunny"},
    ])
    final_text = asyncio.run(adapter.generate(history, api_mode="responses"))
    assert final_text == "It is sunny in Tokyo."
    req2 = adapter.client.responses.create.call_args.kwargs
    assert any(item.get("type") == "function_call" for item in req2["input"])
    assert any(item.get("type") == "function_call_output" for item in req2["input"])


# ---------------------------------------------------------------------------
# GroqAdapter
# ---------------------------------------------------------------------------

def test_groq_adapter_config_and_reasoning_format():
    adapter = GroqAdapter({
        "api_key": "gsk-test",
        "model": "qwen/qwen3-32b",
        "reasoning_effort": "default",
        "reasoning_format": "parsed",
    })
    assert str(adapter.client.base_url).rstrip("/") == "https://api.groq.com/openai/v1"

    mock_msg = SimpleNamespace(content="Groq answer", tool_calls=None)
    mock_resp = SimpleNamespace(choices=[SimpleNamespace(message=mock_msg)])
    adapter.client.chat.completions.create = AsyncMock(return_value=mock_resp)

    out = asyncio.run(adapter.generate([{"role": "system", "content": "Sys"}, {"role": "user", "content": "Hi"}]))
    assert out == "Groq answer"

    req = adapter.client.chat.completions.create.call_args.kwargs
    assert req["messages"][0]["role"] == "system"
    assert req["temperature"] == 0.7
    assert req["extra_body"]["reasoning_format"] == "parsed"


# ---------------------------------------------------------------------------
# GeminiAdapter
# ---------------------------------------------------------------------------

def test_gemini_adapter_native_tools_and_thought_signature():
    adapter = GeminiAdapter({
        "api_key": "gem-test",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "model": "gemini-2.5-flash",
        "thinking_budget": 1024,
    })

    sig_bytes = b"sig-123"
    part_fc = SimpleNamespace(
        function_call=SimpleNamespace(id="gem_1", name="get_weather", args={"location": "London"}),
        thought_signature=sig_bytes,
        text=None,
        thought=False,
    )
    mock_resp = SimpleNamespace(
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part_fc]))]
    )
    adapter.client.aio.models.generate_content = AsyncMock(return_value=mock_resp)

    history = [
        {"role": "system", "content": "Weather bot."},
        {"role": "user", "content": "Check London"},
    ]
    out = asyncio.run(adapter.generate(history, tools=[_sample_tool_schema()]))
    assert isinstance(out, list) and len(out) == 1
    assert out[0].name == "get_weather"
    assert out[0].arguments == {"location": "London"}
    assert out[0].thought_signature == base64.b64encode(sig_bytes).decode("ascii")

    call_kwargs = adapter.client.aio.models.generate_content.call_args.kwargs
    assert call_kwargs["model"] == "gemini-2.5-flash"
    assert call_kwargs["config"].system_instruction == "Weather bot."
    assert call_kwargs["config"].thinking_config.thinking_budget == 1024

    # Round-trip tool call + tool response preserves thought_signature
    part_thought = SimpleNamespace(function_call=None, text="internal thought", thought=True)
    part_text = SimpleNamespace(function_call=None, text="London is rainy.", thought=False)
    mock_resp2 = SimpleNamespace(
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part_thought, part_text]))]
    )
    adapter.client.aio.models.generate_content = AsyncMock(return_value=mock_resp2)

    history.extend([
        {"role": "assistant", "content": None, "tool_calls": [out[0].to_dict(include_extra=True)]},
        {"role": "tool", "tool_call_id": "gem_1", "name": "get_weather", "content": "Rainy"},
    ])
    final = asyncio.run(adapter.generate(history))
    assert final == "London is rainy."

    contents = adapter.client.aio.models.generate_content.call_args.kwargs["contents"]
    model_content = [c for c in contents if c.role == "model"][0]
    assert model_content.parts[0].thought_signature == sig_bytes


# ---------------------------------------------------------------------------
# ClaudeAdapter
# ---------------------------------------------------------------------------

def test_claude_adapter_messages_tools_and_thinking():
    adapter = ClaudeAdapter({
        "api_key": "sk-ant-test",
        "model": "claude-sonnet-4-5",
        "temperature": 0.5,
        "max_tokens": 1000,
    })

    captured_requests = []

    async def fake_post(url, json=None, headers=None):
        captured_requests.append({"url": url, "json": json, "headers": headers})
        if len(captured_requests) == 1:
            return SimpleNamespace(
                status_code=200,
                json=lambda: {
                    "content": [
                        {"type": "tool_use", "id": "toolu_1", "name": "get_weather", "input": {"location": "NYC"}}
                    ]
                },
            )
        return SimpleNamespace(
            status_code=200,
            json=lambda: {"content": [{"type": "text", "text": "NYC is 20C."}]},
        )

    mock_client = MagicMock()
    mock_client.__aenter__ = AsyncMock(return_value=mock_client)
    mock_client.__aexit__ = AsyncMock(return_value=None)
    mock_client.post = AsyncMock(side_effect=fake_post)

    with patch("antilogix.adapters.claude_adapter.httpx.AsyncClient", return_value=mock_client):
        history = [
            {"role": "system", "content": "Helpful assistant."},
            {"role": "user", "content": "NYC weather?"},
        ]
        out1 = asyncio.run(adapter.generate(history, tools=[_sample_tool_schema()]))
        assert isinstance(out1, list) and out1[0].id == "toolu_1"
        assert out1[0].arguments == {"location": "NYC"}

        history.extend([
            {"role": "assistant", "content": None, "tool_calls": [out1[0].to_dict()]},
            {"role": "tool", "tool_call_id": "toolu_1", "name": "get_weather", "content": "20C"},
        ])
        out2 = asyncio.run(adapter.generate(history, thinking_budget=2000))
        assert out2 == "NYC is 20C."

    req1 = captured_requests[0]
    assert req1["url"] == "https://api.anthropic.com/v1/messages"
    assert req1["headers"]["x-api-key"] == "sk-ant-test"
    assert req1["json"]["system"] == "Helpful assistant."
    assert req1["json"]["tools"][0]["input_schema"] == _sample_tool_schema()["function"]["parameters"]
    assert req1["json"]["temperature"] == 0.5

    req2 = captured_requests[1]
    assert req2["json"]["thinking"] == {"type": "enabled", "budget_tokens": 2000}
    assert "temperature" not in req2["json"]
    assert req2["json"]["max_tokens"] > 2000
    assert req2["json"]["messages"][-1]["role"] == "user"
    assert req2["json"]["messages"][-1]["content"][0]["type"] == "tool_result"


# ---------------------------------------------------------------------------
# BaseAgent multi-turn tool loop
# ---------------------------------------------------------------------------

def test_base_agent_multi_turn_tool_loop():
    class FakeLLM:
        def __init__(self):
            self.calls = 0

        async def generate(self, prompt, tools=None, **kwargs):
            self.calls += 1
            if self.calls == 1:
                return [ToolCall(id="c1", name="step_one", arguments={"x": 2})]
            if self.calls == 2:
                return [ToolCall(id="c2", name="step_two", arguments={"y": 5})]
            return "Done: 7"

    ServiceContainer._instance = None
    container = ServiceContainer.get_instance()
    fake_llm = FakeLLM()
    container.register_llm(fake_llm)

    def step_one(x: int) -> int:
        return x * 2

    async def step_two(y: int) -> int:
        return y + 1

    agent = BaseAgent(name="Tester", max_turns=5)
    agent.register_tool(step_one)
    agent.register_tool(step_two)

    result = asyncio.run(agent.think("Compute"))
    assert result == "Done: 7"
    assert fake_llm.calls == 3
    # Ensure entire history is JSON-serializable
    json.dumps(agent.history)
