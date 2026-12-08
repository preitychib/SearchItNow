from fastapi import APIRouter, Depends, HTTPException, status

from app.dependencies import get_similar_movies_service
from app.schemas.search import SearchResult
from app.services.similar_service import SimilarMoviesService

router = APIRouter(tags=["similar"])


@router.get("/similar/{movie_id}", response_model=list[SearchResult])
async def similar_movies(
    movie_id: str,
    size: int = 10,
    similar_service: SimilarMoviesService = Depends(get_similar_movies_service),
) -> list[SearchResult]:
    similar = await similar_service.get_similar(movie_id=movie_id, size=size)
    if not similar:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Movie with ID {movie_id} not found or has no similar movies.",
        )
    return similar