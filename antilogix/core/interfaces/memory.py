from abc import ABC, abstractmethod
from typing import Any, Dict, Optional


class Memory(ABC):
    """v1 Memory contract for plugin category."""

    @abstractmethod
    def save(self, key: str, value: Dict[str, Any]) -> bool:
        pass

    @abstractmethod
    def retrieve(self, key: str) -> Optional[Dict[str, Any]]:
        pass
