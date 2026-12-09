from antilogix.agents.base import BaseAgent

from app.services.feeds import collect_recent_news


class NewsAgent(BaseAgent):
    """Collects general web news from the past 30 minutes, limited to 10 items."""

    def __init__(self):
        super().__init__(name="NewsAgent")
        self.register_tool(collect_recent_news)

    def latest(self, limit: int = 10) -> list:
        return self.tools["collect_recent_news"].execute(limit=limit)
