from fastapi import APIRouter
from app.schemas.query import QueryRequest, QueryResponse
from app.services.query_service import run_query

router = APIRouter()

@router.post('/query', response_model=QueryResponse)
def execute(body: QueryRequest):
    return run_query(body.query)
