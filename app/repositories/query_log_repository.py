"""PostgreSQL query log persistence and metrics."""

import asyncio
import logging
from typing import Any, Optional

from sqlalchemy import text

from app.core.database import AsyncSessionLocal
from app.models.query_log import QueryLog

logger = logging.getLogger(__name__)
logger.setLevel(logging.ERROR)
_handler = logging.StreamHandler()
_handler.setFormatter(
    logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
)
logger.addHandler(_handler)


class QueryLogRepository:
    async def log_query(
        self,
        query: str,
        mode: str,
        result_count: int,
        latency_ms: float,
        intent: Optional[str] = None,
        reason_type: Optional[str] = None,
        cache_hit: bool = False,
    ) -> None:
        try:
            async with AsyncSessionLocal() as session:
                new_log = QueryLog(
                    query=query,
                    mode=mode,
                    intent=intent,
                    result_count=result_count,
                    latency_ms=latency_ms,
                    reason_type=reason_type,
                    cache_hit=cache_hit,
                )
                session.add(new_log)
                await session.commit()
        except Exception as exc:
            logger.error("Failed to log query: %s", exc)

    def log_query_fire_and_forget(
        self,
        query: str,
        mode: str,
        result_count: int,
        latency_ms: float,
        intent: Optional[str] = None,
        reason_type: Optional[str] = None,
        cache_hit: bool = False,
    ) -> None:
        asyncio.create_task(
            self.log_query(
                query,
                mode,
                result_count,
                latency_ms,
                intent,
                reason_type,
                cache_hit,
            )
        )

    async def get_metrics(self) -> dict[str, Any]:
        try:
            async with AsyncSessionLocal() as session:
                cache_hit_res = await session.execute(
                    text("""
                SELECT COALESCE(SUM(CASE WHEN cache_hit THEN 1 ELSE 0 END)::float / NULLIF(COUNT(*), 0), 0)
                FROM query_logs
                WHERE created_at > NOW() - INTERVAL '1 hour'
            """)
                )
                cache_hit_rate = cache_hit_res.scalar()

                zero_res = await session.execute(
                    text("""
                SELECT COALESCE(SUM(CASE WHEN result_count = 0 THEN 1 ELSE 0 END)::float / NULLIF(COUNT(*), 0), 0)
                FROM query_logs
                WHERE created_at > NOW() - INTERVAL '24 hours'
            """)
                )
                zero_result_rate = zero_res.scalar()

                percentiles_res = await session.execute(
                    text("""
                SELECT
                    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY latency_ms) as p50,
                    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY latency_ms) as p95,
                    PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY latency_ms) as p99
                FROM query_logs
            """)
                )
                percentiles = percentiles_res.fetchone()
                p50 = percentiles[0] if percentiles and percentiles[0] is not None else 0.0
                p95 = percentiles[1] if percentiles and percentiles[1] is not None else 0.0
                p99 = percentiles[2] if percentiles and percentiles[2] is not None else 0.0

                total_today_res = await session.execute(
                    text("""
                SELECT COUNT(*)
                FROM query_logs
                WHERE created_at >= CURRENT_DATE
            """)
                )
                total_queries_today = total_today_res.scalar()

                top_queries_res = await session.execute(
                    text("""
                SELECT query, COUNT(*) as count
                FROM query_logs
                WHERE created_at > NOW() - INTERVAL '7 days'
                GROUP BY query
                ORDER BY count DESC
                LIMIT 10
            """)
                )
                top_queries = [
                    {"query": row[0], "count": row[1]}
                    for row in top_queries_res.fetchall()
                ]

                return {
                    "cache_hit_rate_1h": cache_hit_rate,
                    "zero_result_rate_24h": zero_result_rate,
                    "p50_latency_ms": p50,
                    "p95_latency_ms": p95,
                    "p99_latency_ms": p99,
                    "total_queries_today": total_queries_today,
                    "top_queries_7d": top_queries,
                }
        except Exception as exc:
            logger.error("Failed to fetch metrics: %s", exc)
            return {
                "cache_hit_rate_1h": 0.0,
                "zero_result_rate_24h": 0.0,
                "p50_latency_ms": 0.0,
                "p95_latency_ms": 0.0,
                "p99_latency_ms": 0.0,
                "total_queries_today": 0,
                "top_queries_7d": [],
            }