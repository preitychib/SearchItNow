from typing import Literal, Optional

from fastapi import APIRouter, Depends

from app.dependencies import get_search_service
from app.schemas.search import SearchResponse
from app.services.search_service import SearchService

router = APIRouter(tags=["search"])


@router.get("/search", response_model=SearchResponse)
async def search(
    q: str,
    page: int = 1,
    size: int = 10,
    mode: Literal["auto", "keyword", "vector"] = "auto",
    genre: Optional[str] = None,
    year_from: Optional[int] = None,
    year_to: Optional[int] = None,
    debug: bool = False,
    search_service: SearchService = Depends(get_search_service),
) -> SearchResponse:
    return await search_service.search(
        q=q,
        page=page,
        size=size,
        mode=mode,
        genre=genre,
        year_from=year_from,
        year_to=year_to,
        debug=debug,
    )