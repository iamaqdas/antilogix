from antilogix.agents.base import BaseAgent

from app.services.feeds import fetch_gold_quote, gold_history, record_gold_price


class GoldAgent(BaseAgent):
    """Tracks the USD spot price of gold and keeps an hourly sample."""

    def __init__(self):
        super().__init__(name="GoldAgent")
        self.register_tool(fetch_gold_quote)
        self.register_tool(record_gold_price)

    def samples(self) -> list:
        return gold_history()

    def latest(self) -> dict:
        samples = self.samples()
        if samples:
            return samples[-1]
        return self.tools["record_gold_price"].execute(force=True)
