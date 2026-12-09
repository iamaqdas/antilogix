import base64
import json
import os
import uuid
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types

from antilogix.interfaces import BaseLLMProvider, ToolCall
from antilogix.adapters.utils import (
    coalesce,
    extract_system_and_messages,
    extract_tool_spec,
    normalize_messages,
    parse_tool_arguments,
)


class GeminiAdapter(BaseLLMProvider):
    """
    Native Google Gemini adapter using the official `google-genai` SDK.
    Supports Gemini 2.5 / 3.x models, native function calling, thought signatures,
    thinking configuration, and optional Vertex AI mode.
    """

    def __init__(self, config: Dict[str, Any]):
        self.vertexai = bool(config.get("vertexai", False))
        self.default_model = config.get("model") or "gemini-2.5-flash"
        self.default_temp = config.get("temperature", 0.7)
        self.default_max_tokens = coalesce(
            config.get("max_output_tokens"),
            config.get("max_tokens"),
        )
        self.default_thinking_budget = config.get("thinking_budget")
        self.default_thinking_level = config.get("thinking_level")
        self.default_thinking = config.get("thinking")

        if self.vertexai:
            project = config.get("project") or os.getenv("GOOGLE_CLOUD_PROJECT")
            location = config.get("location") or os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1")
            print("🔌 Connecting to Gemini via Google GenAI SDK (Vertex AI)...")
            print(f"   ➡ Project: {project}, Location: {location}")
            print(f"   ➡ Model:   {self.default_model}")
            self.client = genai.Client(vertexai=True, project=project, location=location)
            return

        self.api_key = (
            config.get("api_key")
            or os.getenv("GEMINI_API_KEY")
            or os.getenv("GOOGLE_API_KEY")
        )
        if not self.api_key:
            raise ValueError(
                "❌ API Key is missing for 'gemini'! "
                "Set 'api_key' in antilogix.yaml or GEMINI_API_KEY in .env"
            )

        client_kwargs: Dict[str, Any] = {"api_key": self.api_key}
        base_url = config.get("base_url")
        # Ignore legacy OpenAI-compat URLs like .../v1beta/openai/ so native SDK works seamlessly
        if base_url and not base_url.rstrip("/").endswith("/openai"):
            client_kwargs["http_options"] = types.HttpOptions(base_url=base_url)

        print("🔌 Connecting to Gemini via Google GenAI SDK...")
        print(f"   ➡ Model: {self.default_model}")
        self.client = genai.Client(**client_kwargs)

    def _build_contents(self, messages: List[Dict[str, Any]]) -> List[types.Content]:
        contents: List[types.Content] = []
        pending_tool_parts: List[types.Part] = []

        def flush_tool_parts() -> None:
            if pending_tool_parts:
                contents.append(types.Content(role="user", parts=list(pending_tool_parts)))
                pending_tool_parts.clear()

        for msg in messages:
            role = msg.get("role", "user")

            if role == "tool":
                raw_content = msg.get("content", "")
                if isinstance(raw_content, dict):
                    resp_dict = raw_content
                else:
                    try:
                        parsed = json.loads(str(raw_content))
                        resp_dict = parsed if isinstance(parsed, dict) else {"result": str(raw_content)}
                    except (json.JSONDecodeError, TypeError):
                        resp_dict = {"result": str(raw_content)}

                pending_tool_parts.append(
                    types.Part(
                        function_response=types.FunctionResponse(
                            id=msg.get("tool_call_id") or None,
                            name=msg.get("name") or "",
                            response=resp_dict,
                        )
                    )
                )
                continue

            flush_tool_parts()

            if role == "assistant":
                parts: List[types.Part] = []
                if msg.get("content"):
                    parts.append(types.Part.from_text(text=str(msg["content"])))
                for tc in msg.get("tool_calls") or []:
                    fn = tc.get("function") or {}
                    fn_name = fn.get("name") or tc.get("name") or ""
                    args_dict = parse_tool_arguments(
                        fn.get("arguments") if "arguments" in fn else tc.get("arguments")
                    )
                    sig_b64 = tc.get("thought_signature")
                    sig_bytes = base64.b64decode(sig_b64) if sig_b64 else None
                    fc = types.FunctionCall(
                        id=tc.get("id") or None,
                        name=fn_name,
                        args=args_dict,
                    )
                    parts.append(types.Part(function_call=fc, thought_signature=sig_bytes))

                if parts:
                    contents.append(types.Content(role="model", parts=parts))
                continue

            # Standard user message
            contents.append(
                types.Content(
                    role="user",
                    parts=[types.Part.from_text(text=str(msg.get("content") or ""))],
                )
            )

        flush_tool_parts()
        return contents

    def _build_tools(self, tools: Optional[List[Dict[str, Any]]]) -> Optional[List[types.Tool]]:
        if not tools:
            return None

        declarations: List[types.FunctionDeclaration] = []
        for tool in tools:
            name, description, parameters = extract_tool_spec(tool)
            declarations.append(
                types.FunctionDeclaration(
                    name=name,
                    description=description,
                    parameters_json_schema=parameters,
                )
            )
        return [types.Tool(function_declarations=declarations)]

    def _build_thinking_config(self, kwargs: Dict[str, Any]) -> Optional[types.ThinkingConfig]:
        thinking = coalesce(kwargs.get("thinking"), self.default_thinking)
        budget = coalesce(kwargs.get("thinking_budget"), self.default_thinking_budget)
        level = coalesce(kwargs.get("thinking_level"), self.default_thinking_level)

        if isinstance(thinking, dict):
            tc_kwargs = dict(thinking)
            if "budget_tokens" in tc_kwargs and "thinking_budget" not in tc_kwargs:
                tc_kwargs["thinking_budget"] = tc_kwargs.pop("budget_tokens")
            return types.ThinkingConfig(**tc_kwargs)

        if budget is not None or level is not None:
            tc_kwargs: Dict[str, Any] = {}
            if budget is not None:
                tc_kwargs["thinking_budget"] = int(budget)
            if level is not None:
                tc_kwargs["thinking_level"] = str(level).upper()
            return types.ThinkingConfig(**tc_kwargs)

        return None

    def _parse_response(self, response: Any) -> Any:
        tool_calls: List[ToolCall] = []
        text_parts: List[str] = []

        candidates = getattr(response, "candidates", None) or []
        if candidates and getattr(candidates[0], "content", None):
            parts = getattr(candidates[0].content, "parts", None) or []
            for part in parts:
                fc = getattr(part, "function_call", None)
                if fc is not None:
                    sig = getattr(part, "thought_signature", None)
                    sig_b64 = base64.b64encode(sig).decode("ascii") if sig else None
                    tool_calls.append(
                        ToolCall(
                            id=getattr(fc, "id", None) or f"call_{uuid.uuid4().hex[:12]}",
                            name=getattr(fc, "name", ""),
                            arguments=dict(getattr(fc, "args", None) or {}),
                            thought_signature=sig_b64,
                        )
                    )
                elif getattr(part, "text", None) and not getattr(part, "thought", False):
                    text_parts.append(part.text)

        if tool_calls:
            return tool_calls

        # Fallback for mock responses or simplified SDK response objects
        if not text_parts:
            func_calls = getattr(response, "function_calls", None) or []
            if func_calls:
                return [
                    ToolCall(
                        id=getattr(fc, "id", None) or f"call_{uuid.uuid4().hex[:12]}",
                        name=getattr(fc, "name", ""),
                        arguments=dict(getattr(fc, "args", None) or {}),
                    )
                    for fc in func_calls
                ]
            return getattr(response, "text", None) or ""

        return "".join(text_parts)

    async def generate(
        self,
        prompt: Any,
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> Any:
        """
        Generates text or normalized ToolCall objects via the Google GenAI SDK.
        """
        model = kwargs.get("model") or self.default_model
        temperature = coalesce(kwargs.get("temperature"), self.default_temp)
        max_output_tokens = coalesce(
            kwargs.get("max_output_tokens"),
            kwargs.get("max_tokens"),
            self.default_max_tokens,
        )

        messages = normalize_messages(prompt, include_extra=True)
        system_instruction, conv_messages = extract_system_and_messages(messages)
        contents = self._build_contents(conv_messages)

        config_kwargs: Dict[str, Any] = {}
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction
        if temperature is not None:
            config_kwargs["temperature"] = temperature
        if max_output_tokens is not None:
            config_kwargs["max_output_tokens"] = max_output_tokens
        if kwargs.get("top_p") is not None:
            config_kwargs["top_p"] = kwargs["top_p"]
        if kwargs.get("top_k") is not None:
            config_kwargs["top_k"] = kwargs["top_k"]

        gemini_tools = self._build_tools(tools)
        if gemini_tools:
            config_kwargs["tools"] = gemini_tools

        thinking_config = self._build_thinking_config(kwargs)
        if thinking_config is not None:
            config_kwargs["thinking_config"] = thinking_config

        if kwargs.get("response_mime_type") is not None:
            config_kwargs["response_mime_type"] = kwargs["response_mime_type"]
        if kwargs.get("response_json_schema") is not None:
            config_kwargs["response_json_schema"] = kwargs["response_json_schema"]

        gen_config = types.GenerateContentConfig(**config_kwargs)

        try:
            response = await self.client.aio.models.generate_content(
                model=model,
                contents=contents,
                config=gen_config,
            )
            return self._parse_response(response)
        except Exception as e:
            print(f"⚠️ LLM Error (gemini): {e}")
            return f"Error: {str(e)}"
