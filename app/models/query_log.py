"""Query log ORM model."""

from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String

from app.core.database import Base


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