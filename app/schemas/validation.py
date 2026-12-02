from pydantic import BaseModel, Field


class Violation(BaseModel):
    focus: str
    path: str | None = None
    value: str | None = None
    shape: str | None = None
    message: str


class ValidationReport(BaseModel):
    conforms: bool
    shapes: int
    violations: list[Violation] = Field(default_factory=list)
