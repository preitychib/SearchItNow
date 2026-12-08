from fastapi import APIRouter, Depends

from app.dependencies import get_autocomplete_service
from app.services.autocomplete_service import AutocompleteService

router = APIRouter(tags=["autocomplete"])


@router.get("/autocomplete", response_model=list[str])
async def autocomplete(
    q: str,
    size: int = 5,
    autocomplete_service: AutocompleteService = Depends(get_autocomplete_service),
) -> list[str]:
    return await autocomplete_service.suggest(q=q, size=size)