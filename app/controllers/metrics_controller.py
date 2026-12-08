from typing import Any

from fastapi import APIRouter, Depends

from app.dependencies import get_metrics_service
from app.services.metrics_service import MetricsService

router = APIRouter(tags=["metrics"])


@router.get("/metrics")
async def metrics(
    metrics_service: MetricsService = Depends(get_metrics_service),
) -> dict[str, Any]:
    return await metrics_service.get_metrics()