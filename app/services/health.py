"""Health check service for monitoring system status."""

from typing import Any, Dict, List
from sqlalchemy import text
from app.services.circuit_breaker import CircuitBreaker, CircuitState
from app.models.database import get_db_manager


class HealthService:
    """Service for checking system health."""

    def __init__(self, circuit_breaker: CircuitBreaker):
        """Initialize health service.

        Args:
            circuit_breaker: Circuit breaker instance for provider status
        """
        self.circuit_breaker = circuit_breaker

    async def check_health(self, provider_names: List[str]) -> Dict[str, Any]:
        """Check overall system health.

        Args:
            provider_names: List of configured provider names

        Returns:
            Dictionary with health status information
        """
        # Check provider health via circuit breaker
        providers_status: Dict[str, Dict[str, Any]] = {}
        healthy_providers = 0

        for provider_name in provider_names:
            circuit_state = self.circuit_breaker.get_state(provider_name)

            if circuit_state == CircuitState.CLOSED:
                status = "healthy"
                healthy_providers += 1
            elif circuit_state == CircuitState.HALF_OPEN:
                status = "degraded"
            else:  # OPEN
                status = "unhealthy"

            providers_status[provider_name] = {
                "status": status,
                "circuit_state": circuit_state.value,
                "last_error": None,
            }

        # Check database connection
        session = None
        try:
            db_manager = get_db_manager()
            session = next(db_manager.get_session())
            session.execute(text("SELECT 1"))
            database_status = "connected"
        except Exception:
            database_status = "disconnected"
        finally:
            if session is not None:
                session.close()

        # Determine overall status
        if healthy_providers == len(provider_names) and database_status == "connected":
            overall_status = "healthy"
        elif healthy_providers > 0 or database_status == "connected":
            overall_status = "degraded"
        else:
            overall_status = "unhealthy"

        return {
            "status": overall_status,
            "providers": providers_status,
            "database": database_status,
        }
