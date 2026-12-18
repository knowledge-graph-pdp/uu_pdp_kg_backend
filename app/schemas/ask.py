from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class AskRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    question: str = Field(min_length=3, max_length=500)


class AnswerText(BaseModel):
    lead: str
    highlights: list[str] = Field(default_factory=list)
    detail: str


class LegalBasis(BaseModel):
    label: str
    kind: Literal["pasal", "sanksi"]


class NormRow(BaseModel):
    label: str
    value: str
    tone: Literal["accent", "neutral"] = "neutral"


class GraphNode(BaseModel):
    id: str
    label: str
    level: int = Field(ge=0)


class GraphEdge(BaseModel):
    source: str
    target: str


class GraphView(BaseModel):
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class GraphLink(BaseModel):
    title: str
    detail: str
    degrees: int


class QuickAction(BaseModel):
    title: str
    text: str


class SourceEvidence(BaseModel):
    id: str
    label: str
    source_text: str | None = None
    source_url: str | None = None
    source_document_sha256: str | None = None
    source_page: int | None = None
    source_pages: list[int] = Field(default_factory=list)
    page_scope: str | None = None
    page_evidence_url: str | None = None
    page_evidence_sha256: str | None = None
    # Independent legal verification is separate from source provenance.
    verified: bool = False
    provenance_status: str = "unverified"


class AskResponse(BaseModel):
    generation_mode: Literal["llm", "extractive", "fallback"] = "extractive"
    fallback_reason: Literal["http", "timeout", "network", "parse", "validation", "unavailable"] | None = None
    context_ids: list[str] = Field(default_factory=list)
    cited_ids: list[str] = Field(default_factory=list)
    verification_status: Literal["source_grounded", "graph_only", "unverified"] = "graph_only"
    source_evidence: list[SourceEvidence] = Field(default_factory=list)
    status: Literal["answered", "refused"]
    question: str
    message: str | None = None
    answer: AnswerText | None = None
    legal_basis: list[LegalBasis] = Field(default_factory=list)
    norm_summary: list[NormRow] = Field(default_factory=list)
    graph: GraphView | None = None
    graph_link: GraphLink | None = None
    adjustment_note: str | None = None
    quick_action: QuickAction | None = None
