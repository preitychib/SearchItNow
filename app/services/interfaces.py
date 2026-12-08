"""Service layer protocols."""

from typing import Any, List, Literal, Optional, Protocol

from app.eval.corpus_profile import CorpusProfile
from app.schemas.search import SearchResponse, SearchResult


class ISearchService(Protocol):
    async def search(
        self,
        q: str,
        page: int,
        size: int,
        mode: Literal["auto", "keyword", "vector"],
        genre: Optional[str],
        year_from: Optional[int],
        year_to: Optional[int],
        debug: bool,
    ) -> SearchResponse: ...


class IAutocompleteService(Protocol):
    async def suggest(self, q: str, size: int) -> List[str]: ...


class IMetricsService(Protocol):
    async def get_metrics(self) -> dict[str, Any]: ...


class IEvalService(Protocol):
    async def run_evaluation(
        self,
        mode: Literal["auto", "keyword", "vector"],
        corpus: Optional[CorpusProfile] = None,
    ) -> Any: ...


class ISimilarMoviesService(Protocol):
    async def get_similar(self, movie_id: str, size: int) -> List[SearchResult]: ...