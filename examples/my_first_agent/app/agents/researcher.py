from sentinel_core.agents.base import BaseAgent

class ResearcherAgent(BaseAgent):
    def _set_system_prompt(self, context_notes=None):
        self.system_prompt = """
        You are a Fact Finder. 
        Given a topic, provide 3 key bullet points of factual information about it.
        Do not write an essay, just facts.
        """
        self.history = [{"role": "system", "content": self.system_prompt}]