from typing import Literal
from pydantic import BaseModel, Field, field_validator

class QueryRequest(BaseModel):
    query: str = Field(min_length=1,max_length=20000)
    @field_validator('query')
    @classmethod
    def not_blank(cls, value):
        if not value.strip():
            raise ValueError('Query tidak boleh kosong.')
        return value

class Binding(BaseModel):
    type: Literal['uri','literal','bnode']
    value: str
    datatype: str | None = None
    language: str | None = None
    label: str | None = None
    explore_id: str | None = None

class QueryResponse(BaseModel):
    query_type: Literal['SELECT','ASK']
    variables: list[str]
    rows: list[dict[str,Binding | None]]
    boolean: bool | None
    returned_rows: int | None
    truncated: bool
    elapsed_ms: float
