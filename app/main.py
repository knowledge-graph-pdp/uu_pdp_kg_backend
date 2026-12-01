from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import settings
from app.services.ask_service import get_engine
from app.services.explore_service import get_explore_service


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_engine()
    get_explore_service()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    debug=settings.DEBUG,
    lifespan=lifespan,
)

app.include_router(
    api_router,
    prefix=settings.API_V1_PREFIX,
)
