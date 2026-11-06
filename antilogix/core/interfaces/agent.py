from abc import ABC, abstractmethod
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from antilogix.runtime.context import RuntimeContext


class Agent(ABC):
    """v1 Agent contract: one step per call; does not own the loop."""

    @abstractmethod
    def step(self, context: "RuntimeContext") -> None:
        pass
