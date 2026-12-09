from fastapi import APIRouter

from antilogix.http.controllers import BaseController
from app.agents.news_agent import NewsAgent

router = APIRouter()
controller = BaseController()
agent = NewsAgent()


@router.get("/latest")
async def latest_news():
    items = agent.latest(limit=10)
    return controller.success(
        data={"limit": 10, "window_minutes": 30, "count": len(items), "items": items},
        message="General news from the past 30 minutes.",
    )
