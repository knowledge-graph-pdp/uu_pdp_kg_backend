from fastapi import APIRouter, HTTPException, Query

from app.schemas.explore import ExploreEntityDetail, ExploreGraph, ExploreSearchResponse
from app.services.explore_service import get_explore_service

router = APIRouter()


@router.get("/explore/search", response_model=ExploreSearchResponse)
def search(
    q: str = Query(min_length=1, max_length=120),
    limit: int = Query(default=10, ge=1, le=25),
) -> ExploreSearchResponse:
    service = get_explore_service()
    return ExploreSearchResponse(query=q, results=service.search(q, limit))


@router.get("/explore/entities/{entity_id}", response_model=ExploreEntityDetail)
def entity(entity_id: str) -> ExploreEntityDetail:
    service = get_explore_service()
    detail = service.detail(entity_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Entitas tidak ditemukan pada graf UU PDP.")
    return detail


@router.get("/explore/entities/{entity_id}/graph", response_model=ExploreGraph)
def graph(
    entity_id: str,
    depth: int = Query(default=1, ge=1, le=3),
) -> ExploreGraph:
    service = get_explore_service()
    view = service.graph_view(entity_id, depth)
    if view is None:
        raise HTTPException(status_code=404, detail="Entitas tidak ditemukan pada graf UU PDP.")
    return view
