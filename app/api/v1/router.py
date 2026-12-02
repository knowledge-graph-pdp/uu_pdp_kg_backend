from fastapi import APIRouter

from app.api.v1.endpoints import ask, health, provisions, search, sparql, validation

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(ask.router, tags=["ask"])
api_router.include_router(search.router, tags=["search"])
api_router.include_router(provisions.router, tags=["explore"])
api_router.include_router(sparql.router, tags=["query"])
api_router.include_router(validation.router, tags=["shacl"])
