from fastapi import APIRouter

from app.api.v1.endpoints import ask, explore, health, search

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(ask.router, tags=["ask"])
api_router.include_router(search.router, tags=["search"])
api_router.include_router(explore.router, tags=["explore"])

from app.api.v1.endpoints import query
api_router.include_router(query.router, tags=['query'])
