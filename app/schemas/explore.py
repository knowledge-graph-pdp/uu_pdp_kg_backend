from typing import Literal

from pydantic import BaseModel, Field


class ExploreEntity(BaseModel):
    id: str
    label: str
    type: str
    type_label: str
    summary: str | None = None
    verified: bool | None = None


class ExploreSearchResponse(BaseModel):
    query: str
    results: list[ExploreEntity] = Field(default_factory=list)


class ExploreLink(BaseModel):
    entity: ExploreEntity
    predicate: str
    predicate_label: str
    direction: Literal["in", "out"]


class ExploreTriple(BaseModel):
    subject: str
    predicate: str
    object: str
    subject_label: str
    predicate_label: str
    object_label: str


class ExploreMention(BaseModel):
    id: str
    concept: ExploreEntity
    provision: ExploreEntity
    occurrences: int = Field(ge=1)


class ExternalReference(BaseModel):
    uri: str
    label: str
    description: str | None = None
    aliases: list[str] = Field(default_factory=list)
    mapping_relation: str
    mapping_reason: str
    retrieved_at: str
    source_url: str


class ExploreEntityDetail(BaseModel):
    entity: ExploreEntity
    external_references: list[ExternalReference] = Field(default_factory=list)
    outgoing: list[ExploreLink] = Field(default_factory=list)
    incoming: list[ExploreLink] = Field(default_factory=list)
    mentions: list[ExploreMention] = Field(default_factory=list)
    triples: list[ExploreTriple] = Field(default_factory=list)


class ExploreGraphNode(BaseModel):
    id: str
    label: str
    type: str
    type_label: str
    category: Literal["Kewajiban", "Sanksi", "Hak", "Larangan", "Netral"]
    level: int = Field(ge=0)
    hidden: int = Field(default=0, ge=0, description="Entitas terkait langsung yang tidak ditampilkan")


class ExploreGraphEdge(BaseModel):
    source: str
    target: str
    predicate: str
    label: str


class ExploreGraphTriple(BaseModel):
    subject: str
    predicate: str
    object: str


class ExploreGraph(BaseModel):
    center: str
    depth: int = Field(ge=1, le=3)
    truncated: int = Field(default=0, ge=0, description="Entitas yang dipotong karena batas ukuran graf")
    nodes: list[ExploreGraphNode] = Field(default_factory=list)
    edges: list[ExploreGraphEdge] = Field(default_factory=list)
    triples: list[ExploreGraphTriple] = Field(default_factory=list)
