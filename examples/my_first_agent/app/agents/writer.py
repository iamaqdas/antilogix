from sentinel_core.agents.base import BaseAgent

# 1. Define a dummy tool
def get_current_weather(location: str):
    """
    Get the current weather for a given location.
    """
    # In a real app, you'd hit an API here.
    return f"The weather in {location} is 25°C and Sunny."

class ContentWriterAgent(BaseAgent):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        
        # 2. Register the tool
        self.register_tool(get_current_weather)

    def _set_system_prompt(self, context_notes=None):
        self.system_prompt = "You are a writer. If asked about weather, use your tool."
        self.history.append({"role": "system", "content": self.system_prompt})