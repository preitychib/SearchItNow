"""Similar-movies recommendations."""

from app.repositories.interfaces import ISearchRepository
from app.schemas.search import SearchResult


class SimilarMoviesService:
    def __init__(self, search_repo: ISearchRepository) -> None:
        self._search_repo = search_repo

    async def get_similar(self, movie_id: str, size: int) -> list[SearchResult]:
        return await self._search_repo.similar_movies(movie_id, size=size)