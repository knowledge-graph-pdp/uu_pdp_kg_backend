from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.services.ask_service import get_engine
from app.services.explore_service import get_explore_service
from app.services.search_service import get_search_service
from app.services.sparql_console import get_console


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Muat graf dan indeks sekali saat start agar permintaan pertama tidak lambat.
    get_engine()
    get_search_service()
    get_explore_service()
    get_console()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.DEBUG,
    lifespan=lifespan,
)

if settings.CORS_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

app.include_router(
    api_router,
    prefix=settings.API_V1_PREFIX,
)
