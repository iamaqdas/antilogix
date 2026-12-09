from antilogix.core.interfaces.llm import LLM
from antilogix.core.registry import PluginRegistry


class ReferenceLLM(LLM):
    """Deterministic mock LLM for smoke testing — no external API calls."""

    def generate(self, prompt: str) -> str:
        return f"[reference] Response to: {prompt}"


def register(registry: PluginRegistry) -> None:
    registry.register_llm("reference", ReferenceLLM)
