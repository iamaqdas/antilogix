import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Dict, List, Optional


@dataclass
class FunctionCall:
    """Normalized function call payload compatible with OpenAI-style `.function` access."""

    name: str
    arguments: str


@dataclass
class ToolCall:
    """Provider-agnostic tool call returned by LLM adapters."""

    id: str
    name: str
    arguments: Dict[str, Any]
    type: str = "function"
    thought_signature: Optional[str] = None

    @property
    def function(self) -> FunctionCall:
        return FunctionCall(name=self.name, arguments=json.dumps(self.arguments))

    def to_dict(self, include_extra: bool = False) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "id": self.id,
            "type": self.type,
            "function": {
                "name": self.name,
                "arguments": json.dumps(self.arguments),
            },
        }
        if include_extra and self.thought_signature:
            payload["thought_signature"] = self.thought_signature
        return payload


# ABC = Abstract Base Class. It means "You cannot use this class directly,
# you must create a new class based on this template."

class BaseLLMProvider(ABC):
    """
    The blueprint for any AI model provider (OpenAI, Gemini, Groq, Claude, etc.).
    """

    @abstractmethod
    async def generate(
        self,
        prompt: Any,
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs: Any,
    ) -> Any:
        """
        Generate a text response or a list of normalized ToolCall objects.
        We use **kwargs so provider-specific parameters like 'temperature',
        'max_tokens', or 'reasoning_effort' can be forwarded cleanly.
        """
        pass

class BaseMemoryStore(ABC):
    """
    The blueprint for memory (Neo4j, Mem0, Postgres).
    """

    @abstractmethod
    async def save(self, key: str, value: Dict[str, Any]) -> bool:
        """
        Save data. 'Dict[str, Any]' means a dictionary where keys are strings
        and values can be anything (text, numbers, lists).
        """
        pass

    @abstractmethod
    async def retrieve(self, key: str) -> Optional[Dict[str, Any]]:
        """
        Get data back. Returns a Dictionary or None if nothing is found.
        """
        pass