"""Statistics endpoint for analytics and metrics."""

from fastapi import APIRouter, Depends, HTTPException, Query
from app.models.schemas import StatsResponse, ModelStats, OverallStats
from app.services.analytics import AnalyticsService
from app.api.middleware.auth import verify_api_key
from app.api.middleware.rate_limit import check_rate_limit

router = APIRouter()
analytics_service = AnalyticsService()


@router.get("/v1/stats", response_model=StatsResponse)
async def get_stats(
    hours: int = Query(24, description="Time window in hours", ge=1, le=168),
    api_key: str = Depends(verify_api_key),
) -> StatsResponse:
    """Get analytics statistics for the specified time window.

    Requires authentication via X-API-Key header.
    Subject to rate limiting per API key.

    Args:
        hours: Time window in hours (1-168, default 24)
        api_key: Validated API key (from dependency)

    Returns:
        StatsResponse: Statistics grouped by model and overall

    Raises:
        HTTPException: On rate limit or database errors
    """
    await check_rate_limit(api_key)

    try:
        stats_data = await analytics_service.get_stats(hours=hours)

        # Convert per_model dict to ModelStats objects
        per_model = {}
        for model_key, model_data in stats_data["per_model"].items():
            per_model[model_key] = ModelStats(**model_data)

        # Create OverallStats object
        overall = OverallStats(**stats_data["overall"])

        return StatsResponse(per_model=per_model, overall=overall)

    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Failed to retrieve statistics: {str(e)}")
