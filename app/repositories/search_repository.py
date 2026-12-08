"""Delegates retrieval to existing search modules."""

from typing import Any, List, Optional, Tuple

from app.schemas.search import Intent, SearchResult
from app.search.autocomplete import get_autocomplete_suggestions
from app.search.bm25 import keyword_search
from app.search.hybrid import hybrid_search
from app.search.vector import get_similar_movies, vector_search


class SearchRepository:
    async def hybrid_search(
        self,
        query: str,
        size: int,
        page: int,
        debug: bool = False,
    ) -> Tuple[List[SearchResult], Intent, Optional[str]]:
        return await hybrid_search(query=query, size=size, page=page, debug=debug)

    async def keyword_search(
        self,
        query: str,
        page: int,
        size: int,
        filters: dict[str, Any],
        debug: bool = False,
    ) -> dict[str, Any]:
        return await keyword_search(
            query=query, page=page, size=size, filters=filters, debug=debug
        )

    async def vector_search(
        self,
        query: str,
        page: int,
        size: int,
    ) -> dict[str, Any]:
        return await vector_search(query=query, page=page, size=size)

    async def autocomplete(self, prefix: str, size: int) -> List[str]:
        return await get_autocomplete_suggestions(prefix=prefix, size=size)

    async def similar_movies(self, movie_id: str, size: int) -> List[SearchResult]:
        return await get_similar_movies(movie_id, size=size)