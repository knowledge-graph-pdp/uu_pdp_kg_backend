from typing import Literal

from pydantic import BaseModel, Field

ProvisionKind = Literal["pasal", "ayat", "huruf"]


class ProvisionRef(BaseModel):
    id: str
    label: str
    kind: ProvisionKind
    summary: str = ""
    via: str | None = None


class Crumb(BaseModel):
    id: str
    label: str
    kind: Literal["dokumen", "bab", "pasal", "ayat", "huruf"]


class NormDetail(BaseModel):
    id: str
    kind: str
    summary: str
    source_id: str
    source_label: str
    actors: list[str] = Field(default_factory=list)
    deadline: str | None = None
    data_categories: list[str] = Field(default_factory=list)
    sanction_type: str | None = None
    max_prison_years: float | None = None
    max_fine_rupiah: float | None = None
    max_fine_percent_revenue: float | None = None


class ConceptRef(BaseModel):
    id: str
    label: str
    occurrences: int = 0
    defined_here: bool = False
    broader: list[str] = Field(default_factory=list)
    wikidata: list[str] = Field(default_factory=list)


class ExploreNode(BaseModel):
    id: str
    label: str
    type: Literal["focus", "pasal", "ayat", "huruf", "bab", "norm", "sanksi", "actor", "concept"]
    provision_id: str | None = None


class ExploreEdge(BaseModel):
    source: str
    target: str
    relation: str


class ExploreGraph(BaseModel):
    nodes: list[ExploreNode]
    edges: list[ExploreEdge]


class ProvisionDetail(BaseModel):
    id: str
    label: str
    kind: ProvisionKind
    number: int
    summary: str
    verified: bool
    breadcrumb: list[Crumb]
    children: list[ProvisionRef]
    refers_to: list[ProvisionRef]
    referred_by: list[ProvisionRef]
    norms: list[NormDetail]
    sanctions: list[ProvisionRef]
    exceptions: list[ProvisionRef]
    exception_for: list[ProvisionRef]
    concepts: list[ConceptRef]
    graph: ExploreGraph
    prev_id: str | None = None
    next_id: str | None = None


class PasalEntry(BaseModel):
    id: str
    label: str
    number: int
    preview: str


class BabEntry(BaseModel):
    id: str
    label: str
    pasal: list[PasalEntry]


class ProvisionIndex(BaseModel):
    document: str
    babs: list[BabEntry]
