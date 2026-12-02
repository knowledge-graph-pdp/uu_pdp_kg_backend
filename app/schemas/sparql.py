from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SparqlRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    query: str = Field(min_length=1, max_length=20000)


class SparqlTerm(BaseModel):
    type: Literal["uri", "literal", "bnode"]
    value: str
    datatype: str | None = None
    lang: str | None = None
    # Nama lokal bila IRI menunjuk ke ketentuan pada graf, agar bisa dibuka di Explore.
    provision_id: str | None = None


class SparqlResponse(BaseModel):
    kind: Literal["select", "ask", "construct", "describe"]
    columns: list[str] = Field(default_factory=list)
    rows: list[list[SparqlTerm | None]] = Field(default_factory=list)
    boolean: bool | None = None
    row_count: int = 0
    truncated: bool = False
    elapsed_ms: int = 0


class SparqlExample(BaseModel):
    id: str
    title: str
    description: str
    query: str
