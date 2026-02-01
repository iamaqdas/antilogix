from fastapi import APIRouter
from sentinel_core.http.controllers import BaseController
from app.agents.writer import ContentWriterAgent
from pydantic import BaseModel

router = APIRouter()
controller = BaseController()

# Define the input format
class BlogRequest(BaseModel):
    topic: str

@router.post("/write")
async def write_blog(request: BlogRequest):
    # 1. Instantiate the agent
    agent = ContentWriterAgent(name="Blogger")
    
    # 2. Ask it to think
    result = await agent.think(f"Write a short intro paragraph about: {request.topic}")
    
    # 3. Return response
    return controller.success(data={"content": result})

@router.post("/chat")
async def chat_with_memory(request: BlogRequest): # Reusing BlogRequest for simplicity (has 'topic')
    # We use a static user_id so memory persists across requests
    agent = ContentWriterAgent(name="MemoryBot", user_id="user_123")
    
    result = await agent.think(request.topic)
    
    return controller.success(data={"response": result})