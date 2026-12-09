from antilogix.core.interfaces.agent import Agent
from antilogix.core.interfaces.llm import LLM
from antilogix.core.registry import PluginRegistry
from antilogix.runtime.context import RuntimeContext


class ReferenceAgent(Agent):
    """Calls the LLM once, writes to context, and ends execution."""

    def __init__(self, llm: LLM) -> None:
        self.llm = llm

    def step(self, context: RuntimeContext) -> None:
        if context.messages:
            prompt = context.messages[-1].get("content", "Hello")
        else:
            prompt = "Hello"
            context.messages.append({"role": "user", "content": prompt})

        response = self.llm.generate(prompt)
        context.messages.append({"role": "assistant", "content": response})
        context.done = True


def register(registry: PluginRegistry) -> None:
    registry.register_agent("reference", ReferenceAgent)
