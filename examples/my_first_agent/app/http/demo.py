# my_first_agent/app/http/demo.py
from fastapi import APIRouter
from sentinel_core.http.controllers import BaseController

# Sentinel looks for this variable named 'router'
router = APIRouter()
controller = BaseController()

@router.get("/hello")
async def say_hello():
    return controller.success(data={"greeting": "Hello from Sentinel!"})