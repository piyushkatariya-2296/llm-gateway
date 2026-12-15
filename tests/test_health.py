"""Unit tests for HealthService."""

from datetime import timedelta
from freezegun import freeze_time
import pytest

from app.services.circuit_breaker import CircuitBreaker
from app.services.health import HealthService
import app.models.database as db_module


class TestHealthService:
    """Test cases for system health computation."""

    @pytest.mark.asyncio
    async def test_healthy_when_all_providers_closed_and_db_connected(self, in_memory_db):
        cb = CircuitBreaker(failure_threshold=2, cooldown_seconds=30, success_threshold=1)
        service = HealthService(cb)

        result = await service.check_health(["gemini", "groq"])

        assert result["status"] == "healthy"
        assert result["database"] == "connected"
        assert result["providers"]["gemini"]["status"] == "healthy"
        assert result["providers"]["gemini"]["circuit_state"] == "closed"
        assert result["providers"]["groq"]["status"] == "healthy"

    @pytest.mark.asyncio
    async def test_degraded_when_one_provider_open(self, in_memory_db):
        cb = CircuitBreaker(failure_threshold=2, cooldown_seconds=30, success_threshold=1)
        cb.record_failure("gemini")
        cb.record_failure("gemini")
        service = HealthService(cb)

        result = await service.check_health(["gemini", "groq"])

        assert result["status"] == "degraded"
        assert result["providers"]["gemini"]["status"] == "unhealthy"
        assert result["providers"]["gemini"]["circuit_state"] == "open"
        assert result["providers"]["groq"]["status"] == "healthy"

    @pytest.mark.asyncio
    async def test_half_open_provider_marked_degraded(self, in_memory_db):
        with freeze_time("2026-01-01 12:00:00") as frozen:
            cb = CircuitBreaker(failure_threshold=1, cooldown_seconds=10, success_threshold=2)
            cb.record_failure("gemini")
            frozen.tick(delta=timedelta(seconds=11))
            cb.can_execute("gemini")  # Moves to HALF_OPEN

            service = HealthService(cb)
            result = await service.check_health(["gemini"])

            assert result["status"] == "degraded"
            assert result["providers"]["gemini"]["status"] == "degraded"
            assert result["providers"]["gemini"]["circuit_state"] == "half_open"

    @pytest.mark.asyncio
    async def test_unhealthy_when_all_providers_open_and_db_disconnected(self):
        previous = db_module.db_manager
        db_module.db_manager = None
        try:
            cb = CircuitBreaker(failure_threshold=1, cooldown_seconds=60, success_threshold=1)
            cb.record_failure("gemini")
            service = HealthService(cb)

            result = await service.check_health(["gemini"])
            assert result["database"] == "disconnected"
            assert result["status"] == "unhealthy"
        finally:
            db_module.db_manager = previous
