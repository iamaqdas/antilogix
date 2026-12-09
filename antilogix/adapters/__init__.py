from typing import Any, Dict

from antilogix.interfaces import BaseLLMProvider
from antilogix.adapters.openai_adapter import OpenAIAdapter
from antilogix.adapters.groq_adapter import GroqAdapter
from antilogix.adapters.gemini_adapter import GeminiAdapter
from antilogix.adapters.claude_adapter import ClaudeAdapter


def create_llm_adapter(llm_config: Dict[str, Any]) -> BaseLLMProvider:
    """Instantiate the appropriate LLM adapter for the configured provider."""
    provider = (llm_config.get("provider") or "openai").lower()

    if provider in ("gemini", "google"):
        if (llm_config.get("api_mode") or "").lower() == "openai":
            return OpenAIAdapter(llm_config)
        return GeminiAdapter(llm_config)

    if provider in ("claude", "anthropic"):
        return ClaudeAdapter(llm_config)

    if provider == "groq":
        return GroqAdapter(llm_config)

    if provider in ("openai", "ollama", "deepseek", "openai_compatible", "custom"):
        return OpenAIAdapter(llm_config)

    raise ValueError(f"Unsupported LLM provider: '{provider}'")


__all__ = [
    "OpenAIAdapter",
    "GroqAdapter",
    "GeminiAdapter",
    "ClaudeAdapter",
    "create_llm_adapter",
]
