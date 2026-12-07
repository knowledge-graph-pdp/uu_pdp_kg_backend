from fastapi import APIRouter
from app.schemas.query import QueryRequest, QueryResponse
from app.services.query_service import run_query

router = APIRouter()

@router.post('/query', response_model=QueryResponse)
def execute(body: QueryRequest):
    return run_query(body.query)

@router.get('/query/examples')
def examples():
    from app.services.query_examples import EXAMPLES
    return {'examples': EXAMPLES}
