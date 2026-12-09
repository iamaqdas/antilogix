from typing import Any, Dict, List, Optional

from antilogix.adapters.openai_adapter import OpenAIAdapter
from antilogix.adapters.utils import coalesce


class GroqAdapter(OpenAIAdapter):
    """
    Adapter for Groq Cloud (https://api.groq.com/openai/v1).
    Supports Llama 3.3 / Llama 4, Qwen 3, DeepSeek-R1, GPT-OSS, and tool calling.
    """

    def __init__(self, config: Dict[str, Any]):
        groq_config = dict(config)
        groq_config["provider"] = "groq"
        groq_config.setdefault("supports_developer_role", False)
        self.default_reasoning_format = groq_config.get("reasoning_format")
        super().__init__(groq_config)

    async def generate(
        self,
        prompt: Any,
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> Any:
        # Groq supports reasoning_format on reasoning models (e.g. qwen3, deepseek-r1)
        reasoning_format = coalesce(
            kwargs.pop("reasoning_format", None),
            self.default_reasoning_format,
        )
        if reasoning_format is not None:
            extra_body = dict(kwargs.get("extra_body") or {})
            extra_body.setdefault("reasoning_format", reasoning_format)
            kwargs["extra_body"] = extra_body

        # Groq uses Chat Completions unless user explicitly forces another mode
        kwargs.setdefault("api_mode", "chat_completions")
        return await super().generate(prompt, tools=tools, **kwargs)
