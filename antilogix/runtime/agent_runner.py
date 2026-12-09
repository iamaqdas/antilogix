from antilogix.core.interfaces.agent import Agent
from antilogix.runtime.context import RuntimeContext


class AgentRunner:
    """Owns the v1 execution loop; agent performs one step per turn."""

    def __init__(self, agent: Agent, context: RuntimeContext) -> None:
        self.agent = agent
        self.context = context

    def run(self) -> RuntimeContext:
        while not self.context.done and self.context.turn < self.context.max_turns:
            self.agent.step(self.context)
            self.context.next_turn()
        return self.context
