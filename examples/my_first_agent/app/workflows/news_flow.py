from sentinel_core.workflows.engine import Workflow
from app.agents.researcher import ResearcherAgent
from app.agents.writer import ContentWriterAgent

async def run_news_pipeline(topic: str):
    # CRITICAL: Pass 'user_id' here so the memory system knows who to look up
    researcher = ResearcherAgent(name="Sherlock", user_id="workflow_user_1")
    writer = ContentWriterAgent(name="Shakespeare", user_id="workflow_user_1")

    flow = Workflow(name="News Generator")
    flow.add_step(researcher)
    flow.add_step(writer)

    final_result = await flow.run(topic)
    return final_result