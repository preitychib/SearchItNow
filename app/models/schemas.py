"""Backward-compatible re-exports; prefer app.schemas.search."""

from app.schemas.search import Intent, SearchResponse, SearchResult

__all__ = ["Intent", "SearchResponse", "SearchResult"]