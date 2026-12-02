from typing import Literal

from pydantic import BaseModel, Field

NormType = Literal["Kewajiban", "Hak", "Larangan", "Sanksi"]


class SearchHit(BaseModel):
    id: str
    label: str
    kind: Literal["pasal", "ayat", "huruf"]
    number: int
    bab: str | None = None
    summary: str
    norm_types: list[str] = Field(default_factory=list)
    actors: list[str] = Field(default_factory=list)
    deadline: str | None = None
    score: float | None = None


class SearchFilters(BaseModel):
    actor: str | None = None
    norm_type: NormType | None = None
    bab: str | None = None


class SearchResponse(BaseModel):
    query: str
    filters: SearchFilters
    sparql: str
    total: int
    results: list[SearchHit]


class FacetOption(BaseModel):
    id: str
    label: str
    count: int


class SearchFacets(BaseModel):
    actors: list[FacetOption]
    norm_types: list[FacetOption]
    babs: list[FacetOption]
