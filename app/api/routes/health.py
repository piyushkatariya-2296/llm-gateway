"""Health check endpoint."""

from fastapi import APIRouter
from typing import List, Optional

from app.models.schemas import HealthResponse, ProviderHealth
from app.services.health import HealthService

router = APIRouter()

# Global health service (initialized in main.py)
health_service: Optional[HealthService] = None
provider_names: List[str] = []


def set_health_service(service: HealthService, providers: List[str]) -> None:
    """Set the global health service instance.

    Args:
        service: HealthService instance
        providers: List of provider names
    """
    global health_service, provider_names
    health_service = service
    provider_names = providers


@router.get("/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """Health check endpoint (no authentication required).

    Returns:
        HealthResponse: System health status

    Raises:
        HTTPException: If health service not initialized
    """
    if health_service is None:
        # Fallback if service not initialized
        return HealthResponse(
            status="unhealthy",
            providers={},
            database="unknown",
        )

    try:
        health_data = await health_service.check_health(provider_names)

        # Convert provider status to ProviderHealth objects
        providers = {}
        for provider_name, provider_data in health_data["providers"].items():
            providers[provider_name] = ProviderHealth(**provider_data)

        return HealthResponse(
            status=health_data["status"],
            providers=providers,
            database=health_data["database"],
        )

    except Exception:
        # Don't let health endpoint crash
        return HealthResponse(
            status="unhealthy",
            providers={},
            database="error",
        )
