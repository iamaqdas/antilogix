from typing import Any, Dict, List


class RuntimeContext:
    """Holds turn count, messages, and arbitrary state for the v1 agent loop."""

    def __init__(self, max_turns: int = 5) -> None:
        self.turn: int = 0
        self.max_turns: int = max_turns
        self.messages: List[Dict[str, str]] = []
        self.state: Dict[str, Any] = {}
        self.done: bool = False

    def next_turn(self) -> None:
        self.turn += 1
