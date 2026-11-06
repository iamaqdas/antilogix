# my_first_agent/app/http/demo.py
from fastapi import APIRouter
from antilogix.http.controllers import BaseController

# Antilogix looks for this variable named 'router'
router = APIRouter()
controller = BaseController()

@router.get("/hello")
async def say_hello():
    return controller.success(data={"greeting": "Hello from Antilogix!"})