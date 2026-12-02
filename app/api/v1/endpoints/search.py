from fastapi import APIRouter, HTTPException, Query

from app.schemas.search import NormType, SearchFacets, SearchFilters, SearchResponse
from app.services.search_service import InvalidFilter, get_search_service

router = APIRouter()


@router.get("/search", response_model=SearchResponse)
def search(
    q: str = Query("", max_length=200, description="Kata kunci pada ringkasan pasal"),
    actor: str | None = Query(None, max_length=80, description="ID aktor, misalnya PengendaliDataPribadi"),
    norm_type: NormType | None = Query(None, description="Jenis norma"),
    bab: str | None = Query(None, max_length=20, description="ID bab, misalnya Bab_VI"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> SearchResponse:
    filters = SearchFilters(actor=actor or None, norm_type=norm_type, bab=bab or None)
    try:
        return get_search_service().search(q, filters, limit=limit, offset=offset)
    except InvalidFilter as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.get("/search/facets", response_model=SearchFacets)
def facets() -> SearchFacets:
    return get_search_service().facets()
