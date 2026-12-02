from fastapi import APIRouter, HTTPException, Path

from app.schemas.provision import ProvisionDetail, ProvisionIndex
from app.services.explore_service import get_explore_service

router = APIRouter()


@router.get("/provisions", response_model=ProvisionIndex)
def provision_index() -> ProvisionIndex:
    return get_explore_service().index()


@router.get("/provisions/{provision_id}", response_model=ProvisionDetail)
def provision_detail(provision_id: str = Path(max_length=60)) -> ProvisionDetail:
    service = get_explore_service()
    provision = service.resolve(provision_id)
    if provision is None:
        raise HTTPException(status_code=404, detail=f"Ketentuan {provision_id} tidak ditemukan pada graf UU PDP.")
    return service.detail(provision)
