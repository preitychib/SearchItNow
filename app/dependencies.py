"""Dependency injection wiring for FastAPI."""

from functools import lru_cache

from app.repositories.cache_repository import RedisCacheRepository
from app.repositories.query_log_repository import QueryLogRepository
from app.repositories.search_repository import SearchRepository
from app.services.autocomplete_service import AutocompleteService
from app.services.eval_service import EvalService
from app.services.metrics_service import MetricsService
from app.services.search_service import SearchService
from app.services.similar_service import SimilarMoviesService


@lru_cache
def get_search_repository() -> SearchRepository:
    return SearchRepository()


@lru_cache
def get_cache_repository() -> RedisCacheRepository:
    return RedisCacheRepository()


@lru_cache
def get_query_log_repository() -> QueryLogRepository:
    return QueryLogRepository()


def get_search_service() -> SearchService:
    return SearchService(
        search_repo=get_search_repository(),
        cache_repo=get_cache_repository(),
        query_log_repo=get_query_log_repository(),
    )


def get_autocomplete_service() -> AutocompleteService:
    return AutocompleteService(search_repo=get_search_repository())


def get_metrics_service() -> MetricsService:
    return MetricsService(query_log_repo=get_query_log_repository())


def get_eval_service() -> EvalService:
    return EvalService(search_repo=get_search_repository())


def get_similar_movies_service() -> SimilarMoviesService:
    return SimilarMoviesService(search_repo=get_search_repository())