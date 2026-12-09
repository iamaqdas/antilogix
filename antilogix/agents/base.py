from typing import List, Dict, Any, Optional, Callable
from antilogix.container import ServiceContainer
from antilogix.tools import Tool
from antilogix.adapters.utils import parse_tool_arguments, serialize_tool_call


class BaseAgent:
    def __init__(
        self,
        name: str = "Agent",
        model: Optional[str] = None,
        user_id: str = "default",
        max_turns: int = 10,
    ):
        self.name = name
        self.user_id = user_id
        self.model = model
        self.max_turns = max_turns

        container = ServiceContainer.get_instance()
        self.llm = container.get_llm()
        self.memory = container.get_memory()

        self.history: List[Dict[str, Any]] = []
        self.tools: Dict[str, Tool] = {}  # Registry of available tools
        self._set_system_prompt()

    def register_tool(self, func: Callable):
        """
        Give this agent a new ability.
        """
        tool = Tool(func)
        self.tools[tool.name] = tool
        print(f"🛠️ Agent '{self.name}' equipped with tool: {tool.name}")

    def _set_system_prompt(self, context_notes: List[str] = None):
        base_prompt = f"You are {self.name}. Use your tools when needed."
        if context_notes:
            memory_block = "\n".join([f"- {note}" for note in context_notes])
            base_prompt += f"\n\nContext from Memory:\n{memory_block}"
        self.history = [{"role": "system", "content": base_prompt}]

    async def think(self, user_input: str) -> str:
        if self.llm is None:
            raise RuntimeError("No LLM provider registered in ServiceContainer.")

        # 1. Recall & Setup
        if self.memory:
            mems = await self.memory.retrieve(user_input, user_id=self.user_id)
            if mems:
                self._set_system_prompt(context_notes=mems)

        self.history.append({"role": "user", "content": user_input})

        # 2. Get Tools List for the LLM
        tool_schemas = [t.schema for t in self.tools.values()]

        # 3. Multi-turn LLM + Tool Execution Loop
        for _ in range(self.max_turns):
            response = await self.llm.generate(
                self.history,
                model=self.model,
                tools=tool_schemas or None,
            )

            if isinstance(response, str):
                self.history.append({"role": "assistant", "content": response})
                return response

            tool_calls = list(response or [])
            if not tool_calls:
                self.history.append({"role": "assistant", "content": ""})
                return ""

            serialized_calls = [
                serialize_tool_call(tc, include_extra=True) for tc in tool_calls
            ]
            self.history.append(
                {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": serialized_calls,
                }
            )

            for raw_tc, serialized_tc in zip(tool_calls, serialized_calls):
                fn_info = serialized_tc["function"]
                function_name = fn_info["name"]
                tc_id = serialized_tc["id"]
                arguments = (
                    dict(raw_tc.arguments)
                    if hasattr(raw_tc, "arguments") and isinstance(raw_tc.arguments, dict)
                    else parse_tool_arguments(fn_info.get("arguments"))
                )

                print(f"🤖 Agent is using tool: {function_name}({arguments})")

                if function_name in self.tools:
                    try:
                        result = await self.tools[function_name].aexecute(**arguments)
                    except Exception as exc:
                        result = f"Error executing tool '{function_name}': {exc}"
                else:
                    print(f"❌ Error: Tool {function_name} not found.")
                    result = f"Error: Tool '{function_name}' not found."

                self.history.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc_id,
                        "name": function_name,
                        "content": str(result),
                    }
                )

        # 4. Final answer if tool rounds reached max_turns
        final_response = await self.llm.generate(self.history, model=self.model)
        final_text = final_response if isinstance(final_response, str) else str(final_response)
        self.history.append({"role": "assistant", "content": final_text})
        return final_text