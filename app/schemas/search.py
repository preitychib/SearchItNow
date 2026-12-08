"""Search API request/response DTOs."""

from typing import List, Optional

from pydantic import BaseModel


class SearchResult(BaseModel):
    id: str
    title: str
    score: float
    overview: str
    genres: List[str]
    year: int
    explain_data: Optional[dict] = None


class SearchResponse(BaseModel):
    results: List[SearchResult]
    total_hits: int
    query_time_ms: float
    mode_used: str
    page: int
    size: int
    intent_detected: Optional[str] = None
    matched_rule: Optional[str] = None
    reason_type: Optional[str] = None
    cache_hit: Optional[bool] = None


class Intent(BaseModel):
    type: str
    bm25_weight: float
    vector_weight: float
    matched_rule: str