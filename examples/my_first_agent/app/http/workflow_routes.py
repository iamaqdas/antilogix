from fastapi import APIRouter
from sentinel_core.http.controllers import BaseController
from app.workflows.news_flow import run_news_pipeline
from pydantic import BaseModel

router = APIRouter()
controller = BaseController()

class NewsRequest(BaseModel):
    topic: str

@router.post("/workflows/news")
async def create_news(request: NewsRequest):
    # Run the workflow
    result = await run_news_pipeline(request.topic)
    
    return controller.success(data={"article": result})