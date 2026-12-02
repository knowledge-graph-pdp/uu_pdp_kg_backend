from fastapi import APIRouter

from app.schemas.validation import ValidationReport
from app.services.shacl import get_validation_report

router = APIRouter()


@router.get("/validate", response_model=ValidationReport)
def validate() -> ValidationReport:
    return get_validation_report()
