from abc import ABC, abstractmethod


class LLM(ABC):
    """v1 LLM contract: synchronous text generation."""

    @abstractmethod
    def generate(self, prompt: str) -> str:
        pass
