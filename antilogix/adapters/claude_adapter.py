import os
from typing import Any, Dict, List, Optional
import httpx

from antilogix.interfaces import BaseLLMProvider, ToolCall
from antilogix.adapters.utils import (
    coalesce,
    extract_system_and_messages,
    extract_tool_spec,
    normalize_messages,
    parse_tool_arguments,
)


def _as_blocks(content: Any) -> List[Dict[str, Any]]:
    if isinstance(content, list):
        return list(content)
    if content:
        return [{"type": "text", "text": str(content)}]
    return []


class ClaudeAdapter(BaseLLMProvider):
    """
    Native Anthropic Claude adapter using the Anthropic Messages API (`/v1/messages`).
    Supports Claude 3.5 / 3.7 / 4.x (Sonnet, Opus, Haiku), native tool_use,
    system prompts, and extended/adaptive thinking.
    """

    def __init__(self, config: Dict[str, Any]):
        self.api_key = (
            config.get("api_key")
            or os.getenv("ANTHROPIC_API_KEY")
            or os.getenv("CLAUDE_API_KEY")
        )
        if not self.api_key:
            raise ValueError(
                "❌ API Key is missing for 'claude'! "
                "Set 'api_key' in antilogix.yaml or ANTHROPIC_API_KEY in .env"
            )

        raw_base = (
            config.get("base_url")
            or os.getenv("ANTHROPIC_BASE_URL")
            or "https://api.anthropic.com"
        ).rstrip("/")
        if raw_base.endswith("/v1/messages"):
            self.endpoint = raw_base
        elif raw_base.endswith("/v1"):
            self.endpoint = f"{raw_base}/messages"
        else:
            self.endpoint = f"{raw_base}/v1/messages"

        self.default_model = config.get("model") or "claude-sonnet-4-5"
        self.default_temp = config.get("temperature")
        self.default_max_tokens = coalesce(
            config.get("max_tokens"),
            config.get("max_output_tokens"),
            4096,
        )
        self.anthropic_version = config.get("anthropic_version", "2023-06-01")
        self.betas = config.get("betas")
        self.timeout = config.get("timeout", 120.0)
        self.default_thinking = config.get("thinking")
        self.default_thinking_budget = config.get("thinking_budget")

        print("🔌 Connecting to Claude via Anthropic Messages API...")
        print(f"   ➡ Endpoint: {self.endpoint}")
        print(f"   ➡ Model:    {self.default_model}")

    def _build_messages(self, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        converted: List[Dict[str, Any]] = []

        for msg in messages:
            role = msg.get("role", "user")

            if role == "tool":
                block = {
                    "type": "tool_result",
                    "tool_use_id": msg.get("tool_call_id") or "",
                    "content": str(msg.get("content") or ""),
                }
                converted.append({"role": "user", "content": [block]})
                continue

            if role == "assistant":
                if msg.get("tool_calls"):
                    blocks: List[Dict[str, Any]] = []
                    if msg.get("content"):
                        blocks.append({"type": "text", "text": str(msg["content"])})
                    for tc in msg["tool_calls"]:
                        fn = tc.get("function") or {}
                        blocks.append(
                            {
                                "type": "tool_use",
                                "id": tc.get("id") or "",
                                "name": fn.get("name") or tc.get("name") or "",
                                "input": parse_tool_arguments(
                                    fn.get("arguments") if "arguments" in fn else tc.get("arguments")
                                ),
                            }
                        )
                    converted.append({"role": "assistant", "content": blocks})
                else:
                    converted.append(
                        {"role": "assistant", "content": str(msg.get("content") or "")}
                    )
                continue

            converted.append({"role": "user", "content": str(msg.get("content") or "")})

        # Anthropic requires strictly alternating user/assistant turns
        merged: List[Dict[str, Any]] = []
        for entry in converted:
            if merged and merged[-1]["role"] == entry["role"]:
                prev_blocks = _as_blocks(merged[-1]["content"])
                curr_blocks = _as_blocks(entry["content"])
                merged[-1]["content"] = prev_blocks + curr_blocks
            else:
                merged.append(entry)

        return merged

    def _build_tools(self, tools: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
        if not tools:
            return []
        result: List[Dict[str, Any]] = []
        for tool in tools:
            name, description, parameters = extract_tool_spec(tool)
            result.append(
                {
                    "name": name,
                    "description": description,
                    "input_schema": parameters,
                }
            )
        return result

    def _resolve_thinking(self, kwargs: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        thinking = coalesce(kwargs.get("thinking"), self.default_thinking)
        budget = coalesce(kwargs.get("thinking_budget"), self.default_thinking_budget)
        if isinstance(thinking, dict):
            return dict(thinking)
        if budget is not None:
            return {"type": "enabled", "budget_tokens": int(budget)}
        return None

    def _parse_response(self, data: Dict[str, Any]) -> Any:
        tool_calls: List[ToolCall] = []
        text_parts: List[str] = []

        for block in data.get("content", []) or []:
            block_type = block.get("type")
            if block_type == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=block.get("id", ""),
                        name=block.get("name", ""),
                        arguments=block.get("input") or {},
                    )
                )
            elif block_type == "text":
                text_parts.append(block.get("text", ""))

        if tool_calls:
            return tool_calls
        return "".join(text_parts)

    async def generate(
        self,
        prompt: Any,
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> Any:
        """
        Generates text or normalized ToolCall objects via Anthropic Messages API.
        """
        model = kwargs.get("model") or self.default_model
        max_tokens = coalesce(
            kwargs.get("max_tokens"),
            kwargs.get("max_output_tokens"),
            self.default_max_tokens,
        )
        temperature = coalesce(kwargs.get("temperature"), self.default_temp)
        top_p = kwargs.get("top_p")
        thinking = self._resolve_thinking(kwargs)

        messages = normalize_messages(prompt, include_extra=False)
        system_prompt, conv_messages = extract_system_and_messages(messages)
        claude_messages = self._build_messages(conv_messages)

        if thinking and thinking.get("budget_tokens"):
            budget = int(thinking["budget_tokens"])
            if max_tokens <= budget:
                max_tokens = budget + 1024

        payload: Dict[str, Any] = {
            "model": model,
            "max_tokens": int(max_tokens),
            "messages": claude_messages,
        }
        if system_prompt:
            payload["system"] = system_prompt

        if thinking is not None:
            payload["thinking"] = thinking
        else:
            # Claude 4.x rejects specifying both temperature and top_p together
            if temperature is not None:
                payload["temperature"] = temperature
            elif top_p is not None:
                payload["top_p"] = top_p

        if kwargs.get("stop_sequences") or kwargs.get("stop"):
            stop_val = kwargs.get("stop_sequences") or kwargs.get("stop")
            payload["stop_sequences"] = [stop_val] if isinstance(stop_val, str) else list(stop_val)

        claude_tools = self._build_tools(tools)
        if claude_tools:
            payload["tools"] = claude_tools
            tool_choice = kwargs.get("tool_choice")
            if isinstance(tool_choice, str):
                choice_type = "any" if tool_choice in ("required", "any") else "auto"
                payload["tool_choice"] = {"type": choice_type}
            elif isinstance(tool_choice, dict):
                payload["tool_choice"] = tool_choice
            else:
                payload["tool_choice"] = {"type": "auto"}

        headers: Dict[str, str] = {
            "x-api-key": self.api_key,
            "anthropic-version": self.anthropic_version,
            "content-type": "application/json",
        }
        betas = kwargs.get("betas") or self.betas
        if betas:
            headers["anthropic-beta"] = betas if isinstance(betas, str) else ",".join(betas)

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(self.endpoint, json=payload, headers=headers)
                if response.status_code >= 400:
                    raise RuntimeError(
                        f"Anthropic API error {response.status_code}: {response.text}"
                    )
                data = response.json()
            return self._parse_response(data)
        except Exception as e:
            print(f"⚠️ LLM Error (claude): {e}")
            return f"Error: {str(e)}"
