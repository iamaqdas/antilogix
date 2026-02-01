from fastapi import APIRouter
from sentinel_core.http.controllers import BaseController
from sentinel_core.services.queue import QueueService
from pydantic import BaseModel

router = APIRouter()
controller = BaseController()
queue = QueueService.get_instance()

class JobRequest(BaseModel):
    topic: str

@router.post("/research/async")
async def start_research(request: JobRequest):
    # 1. Push to queue
    job_id = await queue.push({"topic": request.topic})
    
    # 2. Return ID instantly
    return controller.success(
        message="Job started successfully", 
        data={"job_id": job_id, "status_url": f"/async_routes/status/{job_id}"}
    )

@router.get("/status/{job_id}")
async def check_status(job_id: str):
    # 3. Check DB
    job = await queue.get_status(job_id)
    if not job:
        return controller.error("Job not found", 404)
        
    return controller.success(data=dict(job))