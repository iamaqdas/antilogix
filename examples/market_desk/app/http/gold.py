from fastapi import APIRouter

from antilogix.http.controllers import BaseController
from app.agents.gold_agent import GoldAgent

router = APIRouter()
controller = BaseController()
agent = GoldAgent()


@router.get("/latest")
async def latest_gold():
    return controller.success(
        data=agent.latest(),
        message="Latest hourly gold sample.",
    )


@router.get("/history")
async def gold_samples():
    samples = agent.samples()
    return controller.success(
        data={"interval": "1h", "count": len(samples), "samples": samples},
        message="Hourly gold price samples.",
    )
