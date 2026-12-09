import os
from typing import Any, Dict, List, Optional
from openai import AsyncOpenAI

from antilogix.interfaces import BaseLLMProvider, ToolCall
from antilogix.adapters.utils import (
    coalesce,
    extract_system_and_messages,
    extract_tool_spec,
    normalize_messages,
    parse_tool_arguments,
)

PROVIDER_PRESETS: Dict[str, Dict[str, Any]] = {
    "openai": {
        "base_url": None,
        "env_keys": ("OPENAI_API_KEY",),
        "env_base_url": "OPENAI_BASE_URL",
        "default_model": "gpt-4o",
        "requires_key": True,
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "env_keys": ("GROQ_API_KEY", "OPENAI_API_KEY"),
        "env_base_url": "GROQ_BASE_URL",
        "default_model": "llama-3.3-70b-versatile",
        "requires_key": True,
    },
    "deepseek": {
        "base_url": "https://api.deepseek.com",
        "env_keys": ("DEEPSEEK_API_KEY", "OPENAI_API_KEY"),
        "env_base_url": "DEEPSEEK_BASE_URL",
        "default_model": "deepseek-chat",
        "requires_key": True,
    },
    "ollama": {
        "base_url": "http://localhost:11434/v1",
        "env_keys": ("OLLAMA_API_KEY", "OPENAI_API_KEY"),
        "env_base_url": "OLLAMA_BASE_URL",
        "default_model": "llama3.2",
        "requires_key": False,
    },
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "env_keys": ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY"),
        "env_base_url": None,
        "default_model": "gemini-2.5-flash",
        "requires_key": True,
    },
}

_REASONING_PREFIXES = ("o1", "o3", "o4", "gpt-5")
_RESPONSES_ONLY_MARKERS = ("o1-pro", "o3-pro", "gpt-5-pro", "codex", "computer-use")


def _model_base_name(model: str) -> str:
    """Strip provider namespace prefix if present (e.g. 'openai/gpt-5' -> 'gpt-5')."""
    return model.rsplit("/", 1)[-1].lower()


def _is_openai_reasoning_model(model: str) -> bool:
    name = _model_base_name(model)
    if name.startswith("gpt-5-chat"):
        return False
    return any(
        name == prefix or name.startswith(f"{prefix}-") or name.startswith(f"{prefix}.")
        for prefix in _REASONING_PREFIXES
    )


def _requires_responses_api(model: str) -> bool:
    name = _model_base_name(model)
    return any(marker in name for marker in _RESPONSES_ONLY_MARKERS)


def _uses_max_completion_tokens(model: str) -> bool:
    name = _model_base_name(model)
    return _is_openai_reasoning_model(name) or name.startswith(("gpt-4o", "gpt-4.1"))


class OpenAIAdapter(BaseLLMProvider):
    """
    Modern adapter using the OpenAI SDK (`chat.completions` and `responses` APIs).
    Supports OpenAI (including o1/o3/o4/gpt-4.1/gpt-5 models) as well as
    OpenAI-compatible providers such as Groq, DeepSeek, and Ollama.
    """

    def __init__(self, config: Dict[str, Any]):
        self.provider = (config.get("provider") or "openai").lower()
        preset = PROVIDER_PRESETS.get(self.provider, PROVIDER_PRESETS["openai"])

        # 1. Resolve API key from config or provider-specific environment variables
        env_key = next((os.getenv(k) for k in preset["env_keys"] if os.getenv(k)), None)
        self.api_key = config.get("api_key") or env_key

        # 2. Resolve Base URL
        env_base_url = os.getenv(preset["env_base_url"]) if preset.get("env_base_url") else None
        self.base_url = config.get("base_url") or env_base_url or preset["base_url"]

        # 3. Defaults and generation parameters
        self.default_model = config.get("model") or preset["default_model"]
        self.default_temp = config.get("temperature", 0.7)
        self.default_max_tokens = coalesce(
            config.get("max_completion_tokens"),
            config.get("max_output_tokens"),
            config.get("max_tokens"),
        )
        self.default_reasoning_effort = config.get("reasoning_effort")
        self.api_mode = (config.get("api_mode") or "auto").lower()
        self.supports_developer_role = config.get(
            "supports_developer_role", self.provider == "openai" and not self.base_url
        )

        if not self.api_key:
            is_local = self.base_url and ("localhost" in self.base_url or "127.0.0.1" in self.base_url)
            if not preset.get("requires_key", True) or is_local:
                self.api_key = "ollama"
            else:
                expected_env = preset["env_keys"][0]
                raise ValueError(
                    f"❌ API Key is missing for '{self.provider}'! "
                    f"Set 'api_key' in antilogix.yaml or {expected_env} in .env"
                )

        # 4. Initialize AsyncOpenAI client
        client_kwargs: Dict[str, Any] = {"api_key": self.api_key}
        if self.base_url:
            client_kwargs["base_url"] = self.base_url
        if config.get("organization"):
            client_kwargs["organization"] = config["organization"]
        if config.get("timeout") is not None:
            client_kwargs["timeout"] = config["timeout"]
        if config.get("max_retries") is not None:
            client_kwargs["max_retries"] = config["max_retries"]

        print(f"🔌 Connecting to LLM ({self.provider}) via OpenAI SDK...")
        print(f"   ➡ Target: {self.base_url if self.base_url else 'Official OpenAI API'}")
        print(f"   ➡ Model:  {self.default_model}")

        self.client = AsyncOpenAI(**client_kwargs)

    def _should_use_responses_api(self, model: str, kwargs: Dict[str, Any]) -> bool:
        mode = (kwargs.get("api_mode") or self.api_mode or "auto").lower()
        if mode == "responses":
            return True
        if mode in ("chat", "chat_completions"):
            return False

        # Auto mode: only use Responses API on official OpenAI for Responses-only models
        # or when Responses-specific parameters are explicitly passed.
        is_official_openai = self.provider == "openai" and (
            not self.base_url or "api.openai.com" in self.base_url
        )
        if not is_official_openai:
            return False

        if _requires_responses_api(model):
            return True
        return any(k in kwargs for k in ("previous_response_id", "reasoning"))

    def _prepare_chat_messages(
        self, messages: List[Dict[str, Any]], model: str
    ) -> List[Dict[str, Any]]:
        name = _model_base_name(model)
        is_legacy_o1 = name in ("o1-mini", "o1-preview")
        is_reasoning = self.supports_developer_role and _is_openai_reasoning_model(model)

        prepared: List[Dict[str, Any]] = []
        for msg in messages:
            entry = dict(msg)
            if entry.get("role") == "system":
                if is_legacy_o1:
                    entry["role"] = "user"
                elif is_reasoning:
                    entry["role"] = "developer"
            prepared.append(entry)
        return prepared

    async def _generate_chat_completions(
        self,
        messages: List[Dict[str, Any]],
        model: str,
        tools: Optional[List[Dict[str, Any]]],
        **kwargs: Any,
    ) -> Any:
        prepared_messages = self._prepare_chat_messages(messages, model)
        is_official_openai = self.provider == "openai" and not self.base_url
        is_reasoning = is_official_openai and _is_openai_reasoning_model(model)

        reasoning_effort = coalesce(kwargs.get("reasoning_effort"), self.default_reasoning_effort)
        temperature = coalesce(kwargs.get("temperature"), self.default_temp)
        max_tokens = coalesce(
            kwargs.get("max_completion_tokens"),
            kwargs.get("max_tokens"),
            self.default_max_tokens,
        )

        req: Dict[str, Any] = {
            "model": model,
            "messages": prepared_messages,
        }

        # OpenAI reasoning models reject temperature unless gpt-5.1/5.2 with reasoning_effort='none'
        base_name = _model_base_name(model)
        temp_allowed = (
            not is_reasoning
            or (base_name.startswith(("gpt-5.1", "gpt-5.2")) and reasoning_effort == "none")
        )
        if temperature is not None and temp_allowed:
            req["temperature"] = temperature

        if max_tokens is not None:
            if is_official_openai and _uses_max_completion_tokens(model):
                req["max_completion_tokens"] = max_tokens
            else:
                req["max_tokens"] = max_tokens

        if reasoning_effort is not None:
            req["reasoning_effort"] = reasoning_effort

        if tools:
            req["tools"] = tools
            req["tool_choice"] = kwargs.get("tool_choice", "auto")

        for opt in ("top_p", "response_format", "stop", "seed", "extra_body"):
            if kwargs.get(opt) is not None:
                req[opt] = kwargs[opt]

        response = await self.client.chat.completions.create(**req)
        response_message = response.choices[0].message

        if response_message.tool_calls:
            return [
                ToolCall(
                    id=tc.id,
                    name=tc.function.name,
                    arguments=parse_tool_arguments(tc.function.arguments),
                )
                for tc in response_message.tool_calls
            ]

        return response_message.content or ""

    def _to_responses_tools(self, tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        converted: List[Dict[str, Any]] = []
        for tool in tools:
            # Preserve built-in Responses API tools (e.g. {"type": "web_search"})
            if tool.get("type") not in (None, "function") and "function" not in tool:
                converted.append(tool)
                continue
            name, description, parameters = extract_tool_spec(tool)
            item: Dict[str, Any] = {
                "type": "function",
                "name": name,
                "description": description,
                "parameters": parameters,
            }
            if "strict" in tool:
                item["strict"] = tool["strict"]
            converted.append(item)
        return converted

    def _to_responses_input(self, messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        for msg in messages:
            role = msg.get("role", "user")
            if role == "tool":
                items.append(
                    {
                        "type": "function_call_output",
                        "call_id": msg.get("tool_call_id") or "",
                        "output": str(msg.get("content", "")),
                    }
                )
                continue

            if role == "assistant" and msg.get("tool_calls"):
                if msg.get("content"):
                    items.append({"role": "assistant", "content": str(msg["content"])})
                for tc in msg["tool_calls"]:
                    fn = tc.get("function", {})
                    items.append(
                        {
                            "type": "function_call",
                            "call_id": tc.get("id") or "",
                            "name": fn.get("name", ""),
                            "arguments": fn.get("arguments", "{}"),
                        }
                    )
                continue

            items.append({"role": role, "content": msg.get("content") or ""})
        return items

    async def _generate_responses(
        self,
        messages: List[Dict[str, Any]],
        model: str,
        tools: Optional[List[Dict[str, Any]]],
        **kwargs: Any,
    ) -> Any:
        instructions, conv_messages = extract_system_and_messages(messages)
        input_items = self._to_responses_input(conv_messages)

        reasoning_effort = coalesce(kwargs.get("reasoning_effort"), self.default_reasoning_effort)
        temperature = coalesce(kwargs.get("temperature"), self.default_temp)
        max_output_tokens = coalesce(
            kwargs.get("max_output_tokens"),
            kwargs.get("max_completion_tokens"),
            kwargs.get("max_tokens"),
            self.default_max_tokens,
        )

        req: Dict[str, Any] = {
            "model": model,
            "input": input_items,
        }
        if instructions:
            req["instructions"] = instructions

        base_name = _model_base_name(model)
        is_reasoning = _is_openai_reasoning_model(model)
        temp_allowed = (
            not is_reasoning
            or (base_name.startswith(("gpt-5.1", "gpt-5.2")) and reasoning_effort == "none")
        )
        if temperature is not None and temp_allowed:
            req["temperature"] = temperature

        if max_output_tokens is not None:
            req["max_output_tokens"] = max_output_tokens

        if kwargs.get("reasoning") is not None:
            req["reasoning"] = kwargs["reasoning"]
        elif reasoning_effort is not None:
            req["reasoning"] = {"effort": reasoning_effort}

        if tools:
            req["tools"] = self._to_responses_tools(tools)
            if kwargs.get("tool_choice") is not None:
                req["tool_choice"] = kwargs["tool_choice"]

        for opt in ("top_p", "text", "previous_response_id", "store", "extra_body"):
            if kwargs.get(opt) is not None:
                req[opt] = kwargs[opt]

        response = await self.client.responses.create(**req)

        tool_calls: List[ToolCall] = []
        text_parts: List[str] = []
        for item in getattr(response, "output", []) or []:
            item_type = getattr(item, "type", None)
            if item_type == "function_call":
                tool_calls.append(
                    ToolCall(
                        id=getattr(item, "call_id", None) or getattr(item, "id", "") or "",
                        name=getattr(item, "name", ""),
                        arguments=parse_tool_arguments(getattr(item, "arguments", {})),
                    )
                )
            elif item_type == "message":
                for content_part in getattr(item, "content", []) or []:
                    if getattr(content_part, "type", None) == "output_text":
                        text_parts.append(getattr(content_part, "text", ""))

        if tool_calls:
            return tool_calls

        output_text = getattr(response, "output_text", None)
        if output_text:
            return output_text
        return "".join(text_parts)

    async def generate(
        self,
        prompt: Any,
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> Any:
        """
        Generates text or normalized ToolCall objects via Chat Completions or Responses API.
        """
        model = kwargs.pop("model", None) or self.default_model
        kwargs.pop("messages", None)
        messages = normalize_messages(prompt, include_extra=False)

        try:
            if self._should_use_responses_api(model, kwargs):
                return await self._generate_responses(messages, model, tools, **kwargs)
            return await self._generate_chat_completions(messages, model, tools, **kwargs)
        except Exception as e:
            print(f"⚠️ LLM Error ({self.provider}): {e}")
            return f"Error: {str(e)}"
