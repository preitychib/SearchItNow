import asyncio
import logging
from datetime import datetime
from typing import Optional

import sqlalchemy
from sqlalchemy import Column, DateTime, Integer, String, Boolean, Float, text
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker, declarative_base

from app.config import settings

# Set up logging for this module
logger = logging.getLogger(__name__)
logger.setLevel(logging.ERROR)
handler = logging.StreamHandler()
handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
logger.addHandler(handler)


DATABASE_URL = settings.database_url
Base = declarative_base()


class QueryLog(Base):
    __tablename__ = "query_logs"

    id = Column(Integer, primary_key=True, index=True)
    query = Column(String, nullable=False)
    mode = Column(String, nullable=False)
    intent = Column(String, nullable=True)
    result_count = Column(Integer, nullable=False)
    latency_ms = Column(Float, nullable=False)
    reason_type = Column(String, nullable=True)
    cache_hit = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)


engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db():
    """Initializes the database, creating tables if they don't exist."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def log_query(
    query: str,
    mode: str,
    result_count: int,
    latency_ms: float,
    intent: Optional[str] = None,
    reason_type: Optional[str] = None,
    cache_hit: bool = False,
) -> None:
    """Logs a search query to the database in a fire-and-forget manner."""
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
    except Exception as e:
        logger.error(f"Failed to log query: {e}")


def fire_and_forget_log_query(
    query: str,
    mode: str,
    result_count: int,
    latency_ms: float,
    intent: Optional[str] = None,
    reason_type: Optional[str] = None,
    cache_hit: bool = False,
) -> None:
    """Spawns a task to log the query without awaiting its completion."""
    asyncio.create_task(
        log_query(query, mode, result_count, latency_ms, intent, reason_type, cache_hit)
    )


async def get_metrics() -> dict:
    """Fetches search metrics from the database using raw SQL."""
    try:
        async with AsyncSessionLocal() as session:
            # 1. Cache hit rate (1h)
            cache_hit_res = await session.execute(text("""
                SELECT COALESCE(SUM(CASE WHEN cache_hit THEN 1 ELSE 0 END)::float / NULLIF(COUNT(*), 0), 0)
                FROM query_logs
                WHERE created_at > NOW() - INTERVAL '1 hour'
            """))
            cache_hit_rate = cache_hit_res.scalar()

            # 2. Zero result rate (24h)
            zero_res = await session.execute(text("""
                SELECT COALESCE(SUM(CASE WHEN result_count = 0 THEN 1 ELSE 0 END)::float / NULLIF(COUNT(*), 0), 0)
                FROM query_logs
                WHERE created_at > NOW() - INTERVAL '24 hours'
            """))
            zero_result_rate = zero_res.scalar()

            # 3. Latency percentiles
            percentiles_res = await session.execute(text("""
                SELECT 
                    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY latency_ms) as p50,
                    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY latency_ms) as p95,
                    PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY latency_ms) as p99
                FROM query_logs
            """))
            percentiles = percentiles_res.fetchone()
            p50 = percentiles[0] if percentiles and percentiles[0] is not None else 0.0
            p95 = percentiles[1] if percentiles and percentiles[1] is not None else 0.0
            p99 = percentiles[2] if percentiles and percentiles[2] is not None else 0.0

            # 4. Total queries today
            total_today_res = await session.execute(text("""
                SELECT COUNT(*)
                FROM query_logs
                WHERE created_at >= CURRENT_DATE
            """))
            total_queries_today = total_today_res.scalar()

            # 5. Top queries (7d)
            top_queries_res = await session.execute(text("""
                SELECT query, COUNT(*) as count
                FROM query_logs
                WHERE created_at > NOW() - INTERVAL '7 days'
                GROUP BY query
                ORDER BY count DESC
                LIMIT 10
            """))
            top_queries = [{"query": row[0], "count": row[1]} for row in top_queries_res.fetchall()]

            return {
                "cache_hit_rate_1h": cache_hit_rate,
                "zero_result_rate_24h": zero_result_rate,
                "p50_latency_ms": p50,
                "p95_latency_ms": p95,
                "p99_latency_ms": p99,
                "total_queries_today": total_queries_today,
                "top_queries_7d": top_queries
            }
    except Exception as e:
        logger.error(f"Failed to fetch metrics: {e}")
        return {
            "cache_hit_rate_1h": 0.0,
            "zero_result_rate_24h": 0.0,
            "p50_latency_ms": 0.0,
            "p95_latency_ms": 0.0,
            "p99_latency_ms": 0.0,
            "total_queries_today": 0,
            "top_queries_7d": []
        }
