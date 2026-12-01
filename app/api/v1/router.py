from fastapi import APIRouter

from app.api.v1.endpoints import ask, explore, health

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(ask.router, tags=["ask"])
api_router.include_router(explore.router, tags=["explore"])
