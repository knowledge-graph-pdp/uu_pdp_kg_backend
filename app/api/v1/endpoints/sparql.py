from fastapi import APIRouter, HTTPException

from app.schemas.sparql import SparqlExample, SparqlRequest, SparqlResponse
from app.services.sparql_console import SparqlError, get_console, get_examples

router = APIRouter()

STATUS = {"syntax": 400, "forbidden": 400, "busy": 429, "timeout": 504, "execution": 422}


@router.post("/sparql", response_model=SparqlResponse)
def run_sparql(payload: SparqlRequest) -> SparqlResponse:
    try:
        return get_console().run(payload.query)
    except SparqlError as error:
        raise HTTPException(
            status_code=STATUS.get(error.kind, 400),
            detail={"kind": error.kind, "message": error.message},
        ) from error


@router.get("/sparql/examples", response_model=list[SparqlExample])
def examples() -> list[SparqlExample]:
    return get_examples()
